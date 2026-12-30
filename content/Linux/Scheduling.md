---
title: "Low CPU, slow requests: Linux scheduling and Kubernetes throttling"
date: 2026-12-29
---

# Low CPU, slow requests: Linux scheduling and Kubernetes throttling

Your API's p99 latency has jumped, but average CPU looks modest and the node has room to spare. It is easy to rule CPU out at this point, and that can be a mistake.

The short answer is that a CPU limit is a time budget per short period, not an average. A container can use up its budget in a burst, sit paused until the next period, and still look quiet on a graph.

## The pieces involved

```mermaid
flowchart TB
    R["CPU request"] -- "placement and weight" --> CG["Container's cgroup"]
    L["CPU limit"] -- "quota per period" --> CG
    CG --> T["Runnable threads"]
    S["Kernel scheduler"] --> Q1["CPU 0 run queue"]
    S --> Q2["CPU 1 run queue"]
    T --> S
```

## Who gets the CPU

The scheduler shares a few CPUs among many runnable tasks. Think of one queue per checkout counter: each CPU has its own run queue, and tasks can be moved to balance them.

- Normal tasks share CPU time by weight. Older kernels use CFS, and kernel 6.6 introduced EEVDF for choosing the next task.
- Nice values run from -20 to 19. A higher number means a smaller share when CPUs are contested.
- Real-time policies run ahead of normal tasks.
- A context switch is a CPU moving to another task. It is voluntary when the task waits and involuntary when the task is preempted.

If a backup job shares a server with your API, you can lower its priority:

```bash
# Risky: competes with the API on equal terms
./backup.sh

# Better: lower CPU priority
nice -n 10 ./backup.sh
```

`nice` doesn't limit CPU when the machine is idle, it may do little across separate cgroups, and it is not a disk I/O limit.

To see what the scheduler is dealing with:

```bash
nproc                                    # CPUs available
uptime                                   # load average
vmstat 1 5                               # r = runnable, cs = context switches
grep ctxt_switches /proc/$$/status       # voluntary vs involuntary
ps -eo pid,ni,cls,psr,comm | head        # nice, policy, current CPU
```

A long run queue and many involuntary switches suggest tasks are fighting for CPU. Read load average against the CPU count: 8 on 4 CPUs means work is waiting, while 8 on 32 usually doesn't. Linux also counts tasks in uninterruptible sleep (`D` state), so high load isn't always a CPU problem.

Adding threads can make things worse. They add switching, lock contention and memory use, and under a limit they spend the same budget faster.

## Requests, limits and throttling

A request is your reserved share. It guides where the pod is placed and sets its weight when CPUs are contested. A limit is a hard cap, enforced through cgroups.

The cap is a time budget per period, usually 100 ms. A limit of `500m` gives 50 ms of CPU time in each period. With four busy threads on four free CPUs, that is gone in about 12.5 ms, and they all wait for about 87.5 ms.

```mermaid
sequenceDiagram
    participant T as Four busy threads
    participant C as cgroup quota (50 ms)
    participant K as Kernel
    T->>C: use 50 ms of CPU time in 12.5 ms
    C->>K: quota spent
    K-->>T: throttled for 87.5 ms
    K->>C: new period, refill
    K-->>T: run again
```

This is how a node that is 30% busy can still have a throttled pod.

```yaml
# Risky for a multithreaded, latency-sensitive API
resources:
  requests: { cpu: 100m }
  limits:   { cpu: 500m }
```

```yaml
# Often better: request what it needs under load, with no CPU limit
resources:
  requests: { cpu: 500m, memory: 512Mi }
  limits:   { memory: 512Mi }
```

The numbers are illustrative, so size yours from your own metrics. Removing the limit allows bursting, but some teams keep limits for predictability, cost control or policy. A very low request has its own risk: the pod can be placed on a crowded node and get only a small share when it matters.

To check for throttling from inside a container on cgroup v2:

```bash
cat /sys/fs/cgroup/cpu.max     # quota and period in microseconds
cat /sys/fs/cgroup/cpu.stat    # watch nr_throttled and throttled_usec
```

In production, graph `container_cpu_cfs_throttled_periods_total` divided by `container_cpu_cfs_periods_total` next to p99 latency. Check too that your runtime sizes its thread pools to the container's limit and not the node's CPU count.

## Lab: cause throttling and measure it

Use a disposable Linux VM or Docker Desktop. The commands below assume at least 4 CPUs.

Save this as `latency.py`. Each worker runs 200 small requests that burn 5 ms of CPU and then sleep for 20 ms. It takes the number of workers, and optionally the word `threads`.

```python
import sys, time, threading, multiprocessing as mp

def worker(q):
    times = []
    for _ in range(200):
        start = time.perf_counter()
        cpu = time.thread_time()
        while time.thread_time() - cpu < 0.005:
            pass
        times.append((time.perf_counter() - start) * 1000)
        time.sleep(0.020)
    q.put(times)

if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 4
    threads = "threads" in sys.argv
    if threads:
        import queue
        q, Runner = queue.Queue(), threading.Thread
    else:
        q, Runner = mp.Queue(), mp.Process
    runners = [Runner(target=worker, args=(q,)) for _ in range(n)]
    for r in runners: r.start()
    t = sorted(x for _ in runners for x in q.get())
    for r in runners: r.join()
    print(f"p50={t[len(t)//2]:.1f} ms  p99={t[int(len(t)*0.99)]:.1f} ms  max={t[-1]:.1f} ms")
```

Run it without a limit, then with half a CPU:

```bash
docker run --rm -v "$PWD":/app python:3.12-slim python /app/latency.py

docker run --rm --cpus=0.5 -v "$PWD":/app python:3.12-slim \
  sh -c 'python /app/latency.py; cat /sys/fs/cgroup/cpu.stat'
```

You should see a much higher p99 in the limited run, and on cgroup v2, `nr_throttled` and `throttled_usec` above zero.

### What I measured

These runs used a 2-CPU Linux sandbox with Python 3.13, with the quota set directly on a cgroup v1 group and not through Docker. Your numbers will differ.

| CPU limit | Workers | p50 (ms) | p99 (ms) | Throttled periods |
|---|---|---|---|---|
| none | 4 processes | 5.0 | 8.6 to 9.0 | 0 |
| 0.5 | 4 processes | 8.6 to 9.1 | 51.3 to 52.7 | 80 to 81 of 81 to 82 |
| 1 | 4 processes | 5.0 | 7.8 | 0 of 51 |
| 2 | 4 processes | 5.0 | 6.1 | 0 of 52 |
| 0.5 | 1 process | 5.0 | 5.0 | 0 of 51 |
| 0.5 | 16 processes | 102.2 | 183.0 | 322 of 324 |
| none | 4 threads | 5.0 | 5.0 | 0 |
| 0.5 | 4 threads | 5.0 | 55.4 | 80 of 83 |

The first two rows are ranges over three runs. The others are single runs.

Four workers each want about 5 ms in every 25 ms, or roughly 0.8 CPU between them, so a limit of 1 is enough and a limit of 0.5 is not. One worker wants only about 0.2. Sixteen want far more than the limit, so requests queue behind each other.

The thread run is worth a look: p50 stayed at 5 ms while p99 rose to 55 ms. A dashboard showing only the median would have missed it.

## When deploys ran for 90 minutes and failed

In a load test, every code deploy failed at the image-build step. The step ran three times, hit a 30-minute limit each time, and the task errored after about 90 minutes. Retries turned one slow step into a very long failure.

Logs showed the repeated timeouts, and the resource optimiser showed CPU throttling and out-of-memory kills on the worker. The optimiser had applied CPU limits that throttled it. A rerun without the limit succeeded, which tested the suspicion by changing one thing. Peak use went above 6 cores, but the spikes lasted only 15 to 20 minutes, which the engineers said the optimiser didn't pick up well.

They kept a limit so that a worker couldn't starve its node, and fixed it in stages:

| Change | Result |
|---|---|
| Minimum request of 1 core (limit 2), autoscaler target of 90% utilisation | Deploys passed, averaging 113 s, still about 26% throttling |
| Minimum limit raised to 4 cores | All 62 deploys within target, slowest 98 s, brief throttling at the start |

Check automated sizing against your peaks and not just typical use. Scaling out may not help if each pod is still capped too low for its job.

## Troubleshooting slow p99

"p99 went from 80 ms to 900 ms after a deployment. Average CPU is 30% of the limit and the node has spare capacity." Start with what changed and whether to roll back.

```mermaid
flowchart TD
    A["p99 jumped after a deploy"] --> B{"Hurting users now?"}
    B -- Yes --> C["Roll back, keep the evidence"]
    B -- No --> D{"Throttling rising with latency?"}
    C --> D
    D -- Yes --> E["Test a higher limit under the same load"]
    D -- No --> F["Check locks, downstream calls and memory"]
```

| Symptom | Likely cause | What to check |
|---|---|---|
| High p99, low average CPU | Bursts hitting the quota | `nr_throttled`, throttled period ratio |
| No throttling, still slow | Locks, slow downstream calls or memory pressure | Thread dumps, traces, GC and memory metrics |
| Long run queue, many involuntary switches | CPU contention | `vmstat`, requests on that node |
| High load, low CPU | Tasks in `D` state | Storage and network filesystems |
| Autoscaler adds no pods | Average stays under target, or maximum replicas reached | Autoscaler status, target and limits |

If removing the limit fixes latency, remember what you have accepted: that pod can now take much more of the node. To stop a repeat, load test with production limits and alert on the throttling ratio.

## Closing

When latency and average CPU disagree, look at the throttling counters before you rule CPU out. It takes one command.