---
title: Linux memory under pressure: page cache, cgroup v2 and the OOM killer
date: 2026-11-10
---

## 1. Why interviewers ask this

"My pod keeps getting OOMKilled but the dashboard shows only 60% memory" is a very good senior question. It tests whether you know what "used memory" means, who does the killing and why, and whether you debug from evidence or just raise the limit.

A junior answer is "add memory". A senior answer separates anonymous memory from cache, cgroup limits from node exhaustion, and the kernel OOM killer from kubelet eviction.

## 2. Mental model

Think of RAM as a desk. Some papers on it are **photocopies** of files in the cabinet (page cache). You can bin them and copy again later. Others are **your only handwritten notes** (anonymous memory: heap and stack). You can't bin them. At best you move them to a slow drawer (swap).

When the desk fills, the kernel bins copies first. If only notes remain and there is no drawer, something has to be killed.

```mermaid
flowchart TD
    A[Process touches a new page] --> B{Cgroup within memory.high?}
    B -- No --> T[Throttle the task and reclaim]
    B -- Yes --> C{Within memory.max?}
    T --> C
    C -- Yes --> D{Free pages on node?}
    C -- No --> E[Reclaim inside the cgroup]
    E -- freed enough --> D
    E -- failed --> K[Cgroup OOM kill]
    D -- Yes --> OK[Page granted]
    D -- No --> R[Global reclaim]
    R -- freed enough --> OK
    R -- failed --> G[Global OOM kill]
```

## 3. How it works

1. **Virtual memory is a promise.** `malloc` or `mmap` reserves address space. Physical pages arrive on first touch, through a **page fault**. So VSZ (virtual size) can be huge while RSS (Resident Set Size, pages in RAM) is small.
2. **Two kinds of page.** *Anonymous* pages have no backing file. *File-backed* pages live in the page cache. A clean file page can be dropped at once. A **dirty** one must be written to disk first.
3. **Reclaim.** Pages sit on LRU (Least Recently Used) lists, roughly "active" and "inactive". Newer kernels may use MGLRU (Multi-Generational LRU). `kswapd` reclaims in the background when free memory crosses the low watermark. If it can't keep up, the allocating task does **direct reclaim** itself, which shows up as latency.
4. **Accounting.** cgroup v2 charges anonymous memory, page cache, kernel memory (slab, page tables, stacks) and socket buffers to a cgroup. A shared file page is charged to whichever cgroup touched it first.
5. **Four knobs.**

| File | Meaning | When crossed |
|---|---|---|
| `memory.min` | Hard protection | Below it, memory is not reclaimed |
| `memory.low` | Soft protection | Reclaimed only if nothing else is available |
| `memory.high` | Throttle line | Tasks slow down and reclaim. Never OOM kills |
| `memory.max` | Hard limit | Reclaim, then OOM kill |

6. **Victim choice.** The kernel scores each candidate on memory footprint, then shifts the score by `oom_score_adj` (-1000 to 1000). -1000 means never kill. For a cgroup OOM, only tasks in that cgroup are candidates. With `memory.oom.group=1`, the whole group dies together.
7. **PSI (Pressure Stall Information)** reports the share of time tasks stalled waiting for memory. `some` means at least one task stalled. `full` means all non-idle tasks stalled at once. Usage tells you how full the desk is. PSI tells you whether that hurts.

## 4. Practical examples

Outputs are labelled "Example output": treat the numbers as illustrations.

### Fundamentals

### Example 1: read `free` correctly

**Situation:** an alert says a host has "only 1 GiB free".

**Do this:**
```bash
free -h
grep -E 'MemTotal|MemFree|MemAvailable|^Cached|Shmem:|SReclaimable' /proc/meminfo
```

**What you see (Example output):**
```
       total   used   free  shared  buff/cache  available
Mem:    31Gi  9.0Gi  1.0Gi   0.5Gi        21Gi       21Gi
```

**Why:** Linux uses idle RAM as cache. `available` estimates what can be allocated without swapping. `shared` (tmpfs and shared memory) looks like cache but can't simply be dropped.

**Say this in the interview:** "Low free is normal. I alert on low MemAvailable and on memory pressure."

### Example 2: reserved is not resident

**Situation:** a process shows 1 GiB of virtual memory and someone calls it a leak.

**Do this:**
```python
import mmap

def rss_mib():
    with open("/proc/self/status") as f:
        for line in f:
            if line.startswith("VmRSS"):
                return int(line.split()[1]) // 1024

print("start   ", rss_mib())
m = mmap.mmap(-1, 1 << 30, flags=mmap.MAP_PRIVATE | mmap.MAP_ANONYMOUS)
print("mapped  ", rss_mib())
for off in range(0, 200 << 20, 4096):
    m[off] = 1
print("touched ", rss_mib())
```

**What you see (Example output):**
```
start    10
mapped   10
touched  210
```

**Why:** mapping creates only address space. Each first write faults in a page. With transparent huge pages, the fault may bring in 2 MiB at once.

**Say this in the interview:** "VSZ is a reservation. RSS and the cgroup charge are what cost memory."

### Example 3: find who holds the memory

**Do this:**
```bash
ps -eo pid,comm,rss,vsz --sort=-rss | head -5
sudo grep -E '^(Rss|Pss|Private_Dirty):' /proc/<PID>/smaps_rollup
sudo slabtop -o -s c | head -15
```

**What you see (Example output):**
```
Rss:            812340 kB
Pss:            640112 kB
Private_Dirty:  598004 kB
```

**Why:** RSS counts shared pages in full for every process, so summing it double counts. PSS (Proportional Set Size) splits shared pages among their users. `slabtop` catches kernel memory that no process owns, such as dentry and inode caches.

**Say this in the interview:** "For pre-forked servers I compare PSS, because summed RSS overstates usage."

### Example 4: overcommit

**Situation:** `fork` fails with "Cannot allocate memory" although RAM looks free.

**Do this:**
```bash
sysctl vm.overcommit_memory vm.overcommit_ratio
grep -E 'CommitLimit|Committed_AS' /proc/meminfo
```

**What you see (Example output):**
```
vm.overcommit_memory = 2
CommitLimit:    18000000 kB
Committed_AS:   17950000 kB
```

**Why:** mode 0 is heuristic (the usual default), 1 always allows, 2 enforces a commit limit. In mode 2 the allocation fails up front. In modes 0 and 1 it tends to succeed and trouble arrives later as an OOM kill. Redis, which forks to save snapshots, recommends mode 1.

**Say this in the interview:** "Overcommit decides whether you fail at allocation time or at page-touch time."

### Applied

### Example 5: cause a contained OOM kill

**Do this** (throwaway VM, systemd):
```bash
sudo systemd-run --scope -p MemoryMax=100M -p MemorySwapMax=0 \
  python3 -c 'x = bytearray(300 * 1024 * 1024); print("survived")'
echo "exit=$?"
sudo dmesg | grep -iE 'oom|killed process' | tail -5
```

**What you see (Example output):**
```
exit=137
Memory cgroup out of memory: Killed process 4211 (python3) total-vm:..., anon-rss:101000kB
```

**Why:** 137 is 128 + 9 (SIGKILL). The words "Memory cgroup" show that a limit was hit, not that the node ran out. SIGKILL can't be caught, so there are no shutdown hooks and often no application log.

**Say this in the interview:** "Exit 137 only means SIGKILL. I confirm OOM from the kernel log or `memory.events`."

### Example 6: read a container's memory properly

**Situation:** usage is 95% of the limit. Is that dangerous?

**Do this:**
```python
def parse(text):
    return {k: int(v) for k, v in (l.split() for l in text.strip().splitlines())}

def report(current, limit, stat):
    s = parse(stat)
    working = current - s["inactive_file"]
    return {
        "usage_pct": round(100 * current / limit, 1),
        "working_set_pct": round(100 * working / limit, 1),
        "anon_pct": round(100 * s["anon"] / limit, 1),
    }

MiB = 1024 * 1024
sample = f"""anon {400*MiB}
file {550*MiB}
inactive_file {450*MiB}"""
print(report(950 * MiB, 1000 * MiB, sample))
```

**What you see:**
```
{'usage_pct': 95.0, 'working_set_pct': 50.0, 'anon_pct': 40.0}
```

**Why:** on a real system, feed it `memory.current`, `memory.max` and `memory.stat`. Much of that 95% is cold cache. Working set, which Kubernetes uses, subtracts inactive file pages. It still includes active cache, so it can overstate what is truly unreclaimable.

**Say this in the interview:** "I split usage into anon, active file and inactive file before judging risk."

### Example 7: `memory.events` as the black box recorder

**Do this** (inside a cgroup v2 container):
```bash
cat /sys/fs/cgroup/memory.events
cat /sys/fs/cgroup/memory.peak
```

**What you see (Example output):**
```
low 0
high 18231
max 412
oom 3
oom_kill 3
oom_group_kill 3
1073741824
```

**Why:** `high` counts throttle events, `max` counts hits on the hard limit, `oom_kill` counts processes killed. A rising `max` with no kills means reclaim is still saving you, at a latency cost. Counters vanish with the cgroup, so export them.

**Say this in the interview:** "`memory.events` tells me if we were near the edge even when nothing died."

### Example 8: measure pain with PSI

**Do this:**
```python
def parse_psi(text):
    out = {}
    for line in text.strip().splitlines():
        kind, *pairs = line.split()
        out[kind] = {k: float(v) for k, v in (p.split("=") for p in pairs)}
    return out

def verdict(psi):
    if psi["full"]["avg10"] > 10:
        return "page: work is stalling"
    if psi["some"]["avg60"] > 10:
        return "ticket: sustained pressure"
    return "ok"

sample = """some avg10=34.10 avg60=18.22 avg300=6.01 total=91823311
full avg10=21.70 avg60=11.40 avg300=3.80 total=55120087"""
print(verdict(parse_psi(sample)))
```

**What you see:**
```
page: work is stalling
```

**Why:** real data is in `/proc/pressure/memory` or a cgroup's `memory.pressure`. `avg10=21.70` on `full` means that for about 22% of the last 10 seconds nothing productive ran. The thresholds are rough starting points. Tune them per service.

**Say this in the interview:** "Utilisation is a capacity signal. PSI is a user-pain signal."

### Example 9: page cache from logs and files

**Situation:** a log shipper reads large files and the container's usage climbs to the limit.

**Do this:**
```bash
dd if=/dev/zero of=big.bin bs=1M count=500 status=none; sync
grep -E '^(file|inactive_file|file_dirty) ' /sys/fs/cgroup/memory.stat
python3 -c 'import os; fd=os.open("big.bin", os.O_RDONLY); os.posix_fadvise(fd,0,0,os.POSIX_FADV_DONTNEED)'
grep -E '^(file|inactive_file|file_dirty) ' /sys/fs/cgroup/memory.stat
```

**What you see (Example output):** `file` falls by roughly 500 MiB after the advice call.

**Why:** writes and reads populate the cache and are charged to you. `sync` first matters because dirty pages can't be dropped. This applies on a disk-backed filesystem. On tmpfs the data *is* memory and stays.

**Say this in the interview:** "Cache is reclaimable, but dirty pages and tmpfs are the exceptions."

### Production-grade

### Example 10: Kubernetes QoS and who dies first

**Situation:** a node runs out of memory and an important pod dies before a batch job.

**Do this:**
```yaml
apiVersion: v1
kind: Pod
metadata: { name: api }
spec:
  containers:
  - name: api
    image: nginx:1.29
    resources:
      requests: { memory: 1Gi, cpu: 500m }
      limits:   { memory: 1Gi, cpu: 500m }   # requests == limits: Guaranteed
```
```bash
kubectl get pod api -o jsonpath='{.status.qosClass}{"\n"}'
kubectl exec api -- cat /proc/1/oom_score_adj
```

**What you see (Example output):**
```
Guaranteed
-997
```

**Why:** the kubelet sets `oom_score_adj` by QoS (Quality of Service) class.

| Class | Rule | oom_score_adj |
|---|---|---|
| Guaranteed | every container has CPU and memory requests equal to limits | -997 |
| Burstable | some requests or limits | about 1000 - 1000 × request / node memory |
| BestEffort | none | 1000 |

On a 64 GiB node, a Burstable container requesting 8 GiB gets about 875. One requesting 256 MiB gets about 997, so it is a far likelier victim for the same usage.

**Say this in the interview:** "Requests are not only for scheduling. They change who the kernel kills."

### Example 11: OOMKilled versus Evicted

**Do this:**
```bash
kubectl get pod <pod> -o jsonpath='{.status.containerStatuses[0].lastState.terminated}'
kubectl get events --field-selector reason=Evicted -A
kubectl describe node <node> | grep -A8 'Conditions:'
```

**What you see (Example output):**
```
{"exitCode":137,"reason":"OOMKilled", ...}
```

| | Container OOMKilled | Node-pressure eviction |
|---|---|---|
| Actor | Kernel | Kubelet |
| Trigger | cgroup limit (or node OOM) | `memory.available` under threshold (hard default 100Mi) |
| Result | Container restarts in the same pod | Pod fails and a controller replaces it |
| Grace | None | None for hard thresholds; soft thresholds allow some |
| Fix | Limit or application memory use | Requests, node reservations, placement |

**Why:** the kubelet computes `memory.available` as node capacity minus working set. Eviction ranking looks first at whether usage exceeds requests, then pod priority, then by how much. If memory spikes faster than the kubelet observes it, the kernel OOM killer gets there first.

**Say this in the interview:** "First I establish who killed it, because the fixes differ."

### Example 12: broken then fixed, the JVM and Go runtimes

**Situation:** a Java service with a 2 GiB limit is OOMKilled although heap graphs look fine.

**Broken:**
```yaml
env:
- { name: JAVA_TOOL_OPTIONS, value: "-Xmx2g" }
resources: { limits: { memory: 2Gi } }
```

**Fixed:**
```yaml
env:
- { name: JAVA_TOOL_OPTIONS, value: "-XX:MaxRAMPercentage=70 -XX:+ExitOnOutOfMemoryError" }
resources:
  requests: { memory: 2Gi }
  limits:   { memory: 2Gi }
```

For Go:
```yaml
env:
- { name: GOMEMLIMIT, value: "1800MiB" }
```

**What you see:** no kills under the same load, assuming non-heap usage fits in the headroom.

**Why:** the heap is only part of the process. Metaspace, thread stacks, direct buffers, garbage collector structures and native libraries also count. `GOMEMLIMIT` is a soft target: the collector works harder near it, but live objects can still exceed it. The 70% is a starting estimate, so measure with Native Memory Tracking.

**Say this in the interview:** "I size the limit for the whole process, not the heap."

### Example 13: throttle before you kill with MemoryQoS

**Situation:** you want early back-pressure in place of sudden kills.

**Do this** (KubeletConfiguration, v1.37):
```yaml
apiVersion: kubelet.config.k8s.io/v1beta1
kind: KubeletConfiguration
memoryThrottlingFactor: 0.9
memoryReservationPolicy: TieredReservation
```

In v1.37 the MemoryQoS gate is Beta and on by default, but `memory.high` is not written unless you set the factor, and protection needs `TieredReservation`.

**Back-of-envelope:** request 256 MiB, limit 1 GiB, factor 0.9:

`memory.high = 256 + 0.9 × (1024 - 256) = 947.2 MiB` (then rounded down to a 4 KiB page)

**Why:** above `memory.high` the kernel slows the allocating tasks and reclaims hard. With a real leak of anonymous memory and no swap, this gives a long, slow stall instead of a quick restart. Health checks then matter.

**Say this in the interview:** "`memory.high` trades a crash for latency. I decide which failure the service can better tolerate."

### Example 14: AI serving and model weights

**Situation:** an LLM (Large Language Model) server pod is OOMKilled during start-up while loading a 30 GiB model into a GPU (Graphics Processing Unit).

**Do this:**
```bash
watch -n1 'grep -E "^(anon|file|shmem) " /sys/fs/cgroup/memory.stat'
df -h /dev/shm
```
```yaml
volumes:
- name: dshm
  emptyDir: { medium: Memory, sizeLimit: 8Gi }
```

**What you see:** high `anon` suggests weights are being copied into private host memory. High `file` suggests memory-mapped loading. High `shmem` points to shared memory used between worker processes.

**Why:** memory-mapped weights (for example safetensors) sit in page cache and can be reclaimed, although doing so hurts load time. Private copies can't be. A memory-backed `emptyDir` counts against memory and survives a container restart. GPU memory is separate: a CUDA "out of memory" error is not the Linux OOM killer.

**Say this in the interview:** "I separate host RAM from GPU memory first, then anon from file from shmem."

### Example 15: a leak detector with a time-to-OOM estimate

**Do this:**
```python
def slope(samples):
    n = len(samples)
    mx = sum(t for t, _ in samples) / n
    my = sum(v for _, v in samples) / n
    num = sum((t - mx) * (v - my) for t, v in samples)
    return num / sum((t - mx) ** 2 for t, _ in samples)

def minutes_to_oom(samples, limit_mib):
    rate = slope(samples)          # MiB per minute
    if rate <= 0.1:
        return None
    return round((limit_mib - samples[-1][1]) / rate)

anon = [(0, 400), (10, 452), (20, 498), (30, 551), (40, 600)]
print(minutes_to_oom(anon, 1024), "minutes")
```

**What you see:**
```
85 minutes
```

**Why:** fit the trend on **anon**, not total usage, or cache growth gives false alarms. A straight line is a crude model: warm-up also rises and then levels off.

**Say this in the interview:** "I alert on the trend of anonymous memory, after excluding warm-up."

## 5. "Production is down"

**Symptom:** at peak, the checkout API's p99 latency goes from 200 ms to 6 s. Some pods restart. Average memory on the dashboard reads 70%.

**Checks, in order:**
1. Scope it: one pod, one node, or everywhere? What changed (deploy, traffic, config)?
2. `kubectl describe pod`: last state, reason, exit code.
3. Node events and `dmesg`: "Memory cgroup out of memory" or "Out of memory"?
4. `memory.events` and `memory.pressure` on a surviving pod.
5. `memory.stat`: anon against file.
6. Per-pod peaks, because an average over pods and over one minute hides spikes.

**Root cause (in this scenario):** a release added an unbounded in-process cache. Anon grew, so there was less and less room for file cache. The service kept re-reading its own code and data pages from disk (**thrashing**), which raised latency before any kill. Restarted pods shifted load onto the rest, which then grew faster.

**Evidence that proves it:** anon rising since the deploy, `full` PSI high, `workingset_refault_file` climbing, `oom_kill` above zero.

**Fix now:** roll back. If you can't, raise the limit (in-place pod resize can avoid a restart) and add replicas to spread load.

**Prevent:** bound every cache by size, load test to steady state, alert on PSI and anon trend, review requests from real peaks.

## 6. Trade-offs and scale

| Choice | Gain | Cost |
|---|---|---|
| Limit equal to request | Predictable, Guaranteed class if CPU matches too | Less bin packing |
| Limit above request | Better density | Node-level OOM and eviction risk |
| No memory limit | No cgroup OOM from your own limit | One leak can hurt the whole node |
| Swap (Kubernetes `LimitedSwap`, Burstable pods only) | Absorbs cold anon memory | Latency variance; secrets may reach disk unless protected |
| `memory.high` throttling | Early back-pressure | Stalls that look like a slow app |
| `memory.oom.group` | No half-dead containers | One worker's mistake restarts all |

**At 10x:** one-off restarts become constant. Replica restarts cluster at peak, caches start cold, and dependencies get hit harder. You need admission control and load shedding.

**At 100x:** memory is a fleet cost. Right-sizing from percentiles, separate node pools for memory-heavy work, and automated recommendations (for example the Vertical Pod Autoscaler) matter more than any single pod.

| What fails | What happens |
|---|---|
| Disk slows down | Writeback and refaults stall, so memory pressure rises |
| `kswapd` can't keep up | Direct reclaim adds latency to allocations |
| Kubelet too slow | Kernel global OOM acts before eviction |
| Critical daemon unprotected | Node can go NotReady; reserve memory for system and kubelet |

## 7. Interview questions

**1. Why can a host with almost no free memory be healthy?**
Model answer: idle RAM holds page cache, which can be reclaimed. I look at MemAvailable and PSI.
*Follow-up: when is that cache not reclaimable?* When it is dirty and not yet written, locked with `mlock`, or is tmpfs or shared memory with no swap.

**2. What happens when a container exceeds its memory limit?**
The kernel tries to reclaim within the cgroup. If it can't, it OOM kills a task there, or the whole group if `oom.group` is set.
*Follow-up: does the pod get rescheduled?* No. The container restarts on the same node according to restart policy.

**3. Exit code 137: what do you conclude?**
The process got SIGKILL. OOM is likely, but a failed liveness probe that overran its grace period or a manual kill gives the same code.
*Follow-up: how do you confirm?* Kernel log, `memory.events`, and the terminated reason.

**4. A child process was OOM killed but the container stayed up. How?**
Without group kill, only the chosen task dies. If PID 1 survives, the container may look healthy.
*Follow-up: how do you catch it?* Watch the `oom_kill` counter, not only restarts. Check whether the kubelet runs with `singleProcessOOMKill`.

**5. `memory.high` versus `memory.max`?**
`high` throttles and reclaims. `max` is the hard wall that can end in a kill.
*Follow-up: what does a leak look like under `high` with no swap?* Growing stalls and latency, with rising `high` events.

**6. Latency is bad, CPU is low, no OOM. Could memory be the cause?**
Yes: direct reclaim or refault thrashing. Tasks sit waiting, so CPU looks idle.
*Follow-up: what proves it?* Memory and IO PSI, refault counters, major page faults.

**7. Why might adding memory limits to a logging sidecar slow it sharply?**
Its page cache is charged to it, so a tight limit forces constant reclaim and re-reading.
*Follow-up: what would you change?* Raise the limit based on measurement, and drop cache after sequential reads with `posix_fadvise`.

**8. How would you protect one critical process from the OOM killer?**
Lower `oom_score_adj` and give it protected memory with `memory.min`. In Kubernetes, use Guaranteed class and a suitable priority.
*Follow-up: why not set everything to -1000?* The kernel loses safe candidates and the node can panic or hang.

**9. Should you disable swap?**
It depends. No swap gives sharp, predictable failure. Limited swap can ride out spikes of cold memory at the price of jitter.
*Follow-up: what would you watch after enabling it?* Swap-in rate, PSI and tail latency.

## 8. Weak answer vs strong answer

**Question:** "A pod keeps getting OOMKilled. What do you do?"

**Weak:** "I'd increase the memory limit and, if that doesn't work, add more nodes."

Why it is weak: no diagnosis, and a leak just takes longer to fail.

**Strong:** "First I confirm who killed it: cgroup limit, node OOM or eviction. Then I look at the shape. A steady climb in anon suggests a leak, a jump with traffic suggests per-request cost, and a kill at start-up suggests load-time spikes. I check runtime settings against the limit, since heap is only part of it. I mitigate with a rollback or a temporary limit increase, then fix the cause and add alerts on PSI and anon trend."

## 9. Hands-on lab (45 minutes)

**Needs:** a free Linux VM (for example Multipass or VirtualBox) with systemd, cgroup v2 and Python 3. Don't use a machine you care about.

| Step | Do | Expected result |
|---|---|---|
| 1 | `stat -fc %T /sys/fs/cgroup` | `cgroup2fs` |
| 2 | `free -h`, `cat /proc/pressure/memory` | PSI near zero |
| 3 | Start the capped shell below | A shell in its own scope |
| 4 | `CG=/sys/fs/cgroup$(cut -d: -f3 /proc/self/cgroup); cat $CG/memory.max` | `209715200` |
| 5 | Run Example 9 with `count=150` in a disk-backed directory | `file` rises, then falls |
| 6 | `python3 -c 'x=bytearray(400*1024*1024)'; echo $?` | `137` |
| 7 | `cat $CG/memory.events` | `oom_kill` at least 1 |
| 8 | `echo 100M \| sudo tee $CG/memory.high`, then allocate 150 MiB | It completes slowly or stalls; `high` count rises. Ctrl-C if stuck |
| 9 | While step 8 runs, from a second terminal read `memory.pressure` | `some` and `full` rise |

Step 3:
```bash
sudo systemd-run --scope -p MemoryMax=200M -p MemorySwapMax=0 bash
```

The new shell runs as root. If the whole scope is killed at step 6, start it again; some systemd settings stop the unit after an OOM kill.

## 10. One-page cheat sheet

**Ideas**
- Free is not available. Cache is mostly reclaimable.
- VSZ is promised, RSS is resident, PSS shares fairly.
- Working set = usage - inactive_file.
- 137 = SIGKILL, not proof of OOM.
- `high` throttles, `max` kills, `min` and `low` protect.
- Kernel OOM kills tasks. Kubelet eviction removes pods.

**Commands**
```bash
free -h
cat /proc/pressure/memory
dmesg -T | grep -iE 'oom|killed process'
ps -eo pid,comm,rss --sort=-rss | head
cat /sys/fs/cgroup/memory.{current,max,peak,events,pressure}
cat /sys/fs/cgroup/memory.stat
cat /proc/<PID>/smaps_rollup
kubectl describe pod <pod>
kubectl top pod --containers
```

**Triage order:** who killed it → which memory type → since when → mitigate → prevent.

Studied: [LNX] Linux memory under pressure: page cache, cgroup v2 and the OOM killer
Paste that line into a new chat to avoid repeats. Say "next topic" when ready.