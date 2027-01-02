---
title: "The host hangs but nothing was OOM killed: memory starvation on a shared host"
date: 2026-12-31
tags: linux, memory, oom, load-balancer, troubleshooting, interview
---

You run a fleet of Linux load balancer hosts, each with a caching proxy and a web server proxy. Several have started to become unresponsive with high memory usage, and only a reboot brings them back. There is no clear OOM kill, and traffic does not seem to explain it. What do you do first, and what do you check?

The short answer: move traffic away from one bad host, save evidence before you reboot it, then add up the memory of **everything** on the box, not only the proxies. A small helper such as a log shipper can use up the last free memory. After that the kernel may kill the biggest process, which is often innocent, or kill nothing while the host becomes too slow to answer.

## Why it matters

Hosts often run one main service plus a handful of agents nobody budgeted for. When memory runs out, the process you see die is often not the one that caused it, and the absence of an OOM message does not clear memory of blame. Interviewers like this question because it tests whether you reason from evidence.

It builds on [Linux memory under pressure](Linux_memory_under_pressure.md), which explains reclaim, cgroups and the OOM killer, and on [systemd resource limits](Systemd-Services-Restarts-Timers-and-Resource-Limits.md).

## The pieces involved

```mermaid
flowchart LR
    U["Users"] --> V
    subgraph H["One load balancer host, one pool of RAM"]
        V["Caching proxy"] --> N["Web server proxy"]
        N -->|writes| L["Log files"]
        L --> S["Log shipper"]
        M["Monitoring agents"]
    end
    N --> B["Application"]
    S --> P["Logging platform"]
```

Everything inside the box shares the same memory. The caching proxy is given a large, fixed amount. The shipper reads logs and sends them to a remote platform, holding what it has not sent yet in a **buffer**. If that platform slows down, the buffer grows on your load balancer.

## How it works

### How a logging outage reaches the load balancer

1. The logging platform starts returning errors such as 504.
2. The shipper keeps the unsent logs and retries. Several flush threads with long timeouts hold even more data in flight.
3. New logs keep arriving, so the buffer grows.
4. The cache already owns most of the RAM, so there is little room for this.

In Fluentd, a memory buffer may grow to [512 MB per output by default](https://docs.fluentd.org/configuration/buffer-section), and retries continue for 72 hours. On a small host, that can be all the free memory there is.

### Why the wrong process dies

When the kernel cannot free memory, the **OOM killer** ends a process. It does not look for the process that is growing. It [scores each one by how much memory it holds](https://github.com/torvalds/linux/blob/v6.12/mm/oom_kill.c), then adds an adjustment. On a cache host, the cache usually has the highest score.

So a log like "Killed process (varnishd)" tells you who was biggest, not who was guilty.

### Why sometimes nothing dies

The kernel only calls the OOM killer when it cannot reclaim memory. Program code and other file data in RAM can always be dropped and read again from disk, so the kernel does that first.

When memory is nearly full, it drops code that is still in use. The program needs it back a moment later, so it is read from disk, and something else is dropped. This is **thrashing**. The kernel is technically making progress, so no OOM kill happens, but the web server, SSH and the logging service all crawl.

```mermaid
flowchart TD
    A["Free memory runs out"] --> B{"Can the kernel reclaim enough?"}
    B -->|No| C["OOM kill: the biggest process dies"]
    B -->|"Yes, but only code still in use"| D["Drop it, read it back, repeat"]
    D --> E["Host looks hung, no OOM message"]
```

This also explains why similar hosts behave differently. Which side you land on depends on small differences in timing and memory use.

### What to do first

1. **Move traffic** from one bad host to a healthy peer. Check that the peer has room for it.
2. **Save evidence before rebooting**, if you can reach the host: the commands below, and the cloud provider's console log or screenshot.
3. **Do not reboot the whole fleet.** That clears the evidence and the symptoms, not the cause.
4. **Compare hosts**: size, uptime, recent configuration changes and memory use on a healthy one.

### What to check on a live host

These commands only read:

```bash
free -m
ps -eo pid,comm,rss,oom_score,oom_score_adj --sort=-rss | head -15
cat /proc/pressure/memory /proc/pressure/io
vmstat 1 5
systemctl show <shipper>.service -p MemoryCurrent -p MemoryPeak -p MemoryHigh -p MemoryMax
```

Look at `available` in `free`, not `free`. In `/proc/pressure`, `full` is the share of time in which every working task was stalled. Check **both** files: re-reading dropped pages can show up as IO pressure while memory pressure looks low, as it does in the lab below.

### What to check after a reboot

`journalctl -k` shows only the [current boot](https://www.freedesktop.org/software/systemd/man/latest/journalctl.html), so after a reboot it cannot show what happened before it. Ask for the previous one:

```bash
journalctl --list-boots
journalctl -k -b -1 | grep -iE 'out of memory|oom-kill|killed process|blocked for more than'
journalctl -b -1 -n 100
```

Three traps:

- The journal must be stored on disk, in `/var/log/journal`, or the previous boot is gone.
- The wording changed. Older kernels write `Kill process 123 ... or sacrifice child`; newer ones write `Killed process 123`. A script that searches for one misses the other.
- A starved host may fail to write its last messages at all. A gap where every log goes quiet is a clue. Metrics and console output sent off the host are what settle it.

Without memory history from that window, a stall is a likely explanation, not a proven one. Say so, and add the metrics that would prove it next time.

### Do the memory budget

Write down every consumer. This example is for a 4 GB host with about 3.8 GB usable. The numbers are illustrative:

| Consumer | Before | After |
|---|---|---|
| Kernel and base system | 400 MB | 400 MB |
| Monitoring agents | 300 MB | 300 MB |
| Web server proxy | 200 MB | 200 MB |
| Log shipper | No limit | 300 MB, enforced |
| Cache storage | 3,000 MB | 1,700 MB |
| Cache overhead | Forgotten | 400 MB |
| Reserve | None | 500 MB |

Before the shipper stores anything, the first plan already needs more than the host has.

The cache size setting is not the cache's whole memory use. Varnish has [about 1 KB of overhead per object](https://github.com/varnishcache/varnish-cache/blob/7.6/doc/sphinx/users-guide/sizing-your-cache.rst) outside its storage, so a million small objects add roughly 1 GB. Its storage for short-lived objects is also [unlimited by default](https://github.com/varnishcache/varnish-cache/blob/7.6/doc/sphinx/users-guide/storage-backends.rst).

### Fixing it

**Bound the shipper.** Give the service a limit so it can only hurt itself:

```ini
# /etc/systemd/system/<shipper>.service.d/memory.conf
[Service]
MemoryHigh=250M
MemoryMax=300M
Restart=on-failure
RestartSec=30
```

Above `MemoryHigh` the service is slowed and its memory reclaimed. At `MemoryMax` the OOM killer runs [inside that unit only](https://www.freedesktop.org/software/systemd/man/latest/systemd.resource-control.html). On older systems with cgroup v1, the setting is `MemoryLimit`.

**Fix why it grows.** A limit alone turns a host outage into a shipper that restarts repeatedly and loses whatever it held in memory. Buffer to disk with a size limit, back off, and choose what to lose:

```
<match **>
  @type http
  endpoint http://logs.example.com/ingest
  open_timeout 5
  read_timeout 10
  retryable_response_codes 429,502,503,504
  <buffer>
    @type file
    path /var/log/fluent/buffer
    total_limit_size 1GB
    flush_thread_count 2
    retry_type exponential_backoff
    retry_max_interval 60s
    retry_timeout 6h
    overflow_action drop_oldest_chunk
  </buffer>
</match>
```

`drop_oldest_chunk` loses old logs; `block` makes the input wait instead. Either is better than losing the site. Keep the buffer on a disk that can fill without breaking the host.

**Shrink the cache or grow the host** so the budget adds up, with a reserve. A limit that is safe on a 32 GB host can be dangerous on a 4 GB one, so set it by host size.

**Adjust the kill order last.** `OOMScoreAdjust` in the unit file changes who dies, not how much memory there is. It is also weaker than it looks: each point is worth 0.1% of total memory, so `-500` hides an amount equal to half the RAM. A cache holding 80% still scores 30%, which can be higher than a small shipper. In the lab it is still the one killed. Raising the shipper's score, for example `OOMScoreAdjust=300`, often works better than protecting the cache.

## Common mistakes

| Wrong | Right | Why |
|---|---|---|
| Blame the process that was killed | Ask what was growing | The killer picks by size |
| "No OOM message, so not memory" | Check pressure, major faults and the previous boot | A host can stall without a kill |
| Raise the shipper's limit because it keeps hitting it | Find why it is not draining, then redo the budget | On a full host, a higher limit takes the last reserve |
| Give the cache all the free RAM | Leave room for overhead, agents and a reserve | Idle memory is not spare memory |
| Reboot everything | Drain one host and keep it as evidence | The problem returns and you know no more |

## Hands-on lab

Goal: watch the wrong process get killed, protect it, contain the real cause and then cause a stall with no kill at all.

You need Docker on a machine using cgroup v2 and about 500 MB of free memory. Each container acts as a small host with 400 MB of RAM and no swap.

```bash
LAB=$(mktemp -d) && cd "$LAB"

cat > hold.py <<'EOF'
import sys, time
start, step = int(sys.argv[2]), int(sys.argv[3])   # argv[1] is only a label
MB = 1024 * 1024
held = [bytearray(b"x" * MB) for _ in range(start)]
while True:
    if step:
        held.append(bytearray(b"x" * MB * step))
    time.sleep(0.2)
EOF

cat > host.sh <<'EOF'
# usage: host.sh <cache MB> <cache oom_score_adj>
python3 /lab/hold.py cache $1 0 & c=$!
echo $2 > /proc/$c/oom_score_adj
sleep 2
python3 /lab/hold.py shipper 20 5 & s=$!
wait -n
echo "cache=$1MB adj=$2"
kill -0 $c 2>/dev/null && echo "  cache alive" || echo "  cache killed"
kill -0 $s 2>/dev/null && echo "  shipper alive" || echo "  shipper killed"
kill $c $s 2>/dev/null
EOF

host() {
  docker run --rm --cap-add SYS_RESOURCE --memory=400m --memory-swap=400m \
    -v "$LAB:/lab:ro" python:3.13-slim bash /lab/host.sh "$1" "$2" 2>&1 | grep -v Killed
}
```

### Step 1: the shipper leaks, the cache dies

```bash
host 260 0
```

Expected: `cache killed`, `shipper alive`.

### Step 2: change the score

```bash
host 260 -500
host 320 -500
```

Expected: at 260 MB the adjustment saves the cache. At 320 MB, 80% of the host, the cache is killed anyway.

### Step 3: contain the shipper

This puts the shipper in its own group with a 60 MB limit. It needs a privileged container, so run it only on your own machine.

```bash
cat > capped.sh <<'EOF'
cd /sys/fs/cgroup
mkdir -p rest shipper
for p in $(cat cgroup.procs); do echo $p > rest/cgroup.procs 2>/dev/null; done
echo +memory > cgroup.subtree_control
echo 60M > shipper/memory.max
python3 /lab/hold.py cache 260 0 & c=$!
sleep 2
(echo $BASHPID > shipper/cgroup.procs; exec python3 /lab/hold.py shipper 20 5) & s=$!
wait -n
kill -0 $c 2>/dev/null && echo "cache alive" || echo "cache killed"
kill -0 $s 2>/dev/null && echo "shipper alive" || echo "shipper killed"
grep '^oom_kill ' shipper/memory.events
kill $c 2>/dev/null
EOF
docker run --rm --privileged --cgroupns=private --memory=400m --memory-swap=400m \
  -v "$LAB:/lab:ro" python:3.13-slim bash /lab/capped.sh 2>&1 | grep -v Killed
```

Expected: `cache alive`, `shipper killed` and `oom_kill 1` in the shipper's own group.

### Step 4: a stall with no kill

A program reads random parts of a 150 MB file, like a server using its code and data. Then something else takes most of the memory.

```bash
cat > serve.py <<'EOF'
import mmap, random, time
with open("/data.bin", "rb") as f:
    m = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
    m.madvise(mmap.MADV_RANDOM)
    for _ in range(3):
        end, n = time.time() + 5, 0
        while time.time() < end:
            for _ in range(200):
                m[random.randrange(len(m))]
            n += 1
        print("requests/s", n // 5, flush=True)
EOF

cat > stall.sh <<'EOF'
dd if=/dev/urandom of=/data.bin bs=1M count=150 status=none; sync
echo "enough memory"; python3 /lab/serve.py
python3 /lab/hold.py hog 350 0 & h=$!
sleep 4
echo "starved"; python3 /lab/serve.py
grep '^oom_kill ' /sys/fs/cgroup/memory.events
grep workingset_refault_file /sys/fs/cgroup/memory.stat
echo "memory: $(grep full /sys/fs/cgroup/memory.pressure)"
echo "io:     $(grep full /sys/fs/cgroup/io.pressure)"
kill $h
EOF
docker run --rm --memory=400m --memory-swap=400m -v "$LAB:/lab:ro" \
  python:3.13-slim bash /lab/stall.sh
```

Expected: throughput collapses while `oom_kill` stays at 0. `workingset_refault_file`, the count of dropped pages that had to be read back, is large. IO pressure is higher than memory pressure. The exact numbers depend on your disk; a slow cloud disk makes it far worse.

### Break it

- Raise the hog in step 4 by 5 MB at a time. When does the stall become a kill?
- In step 2, find the smallest adjustment that saves a 320 MB cache.
- In step 3, set the limit to 200 MB. Who dies now, and what does that say about raising limits?

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## A practice scenario

A log platform starts failing. On each load balancer the shipper keeps retrying and its memory grows. On some hosts the kernel kills the cache; on others the machine stops answering and shows no OOM message.

The team limits the shipper's memory. The cache stops being killed, but the shipper now hits its limit often, so the limit is doubled. On a small host that takes the last reserve. A traffic surge then needs memory for connections, system logging goes quiet, the proxy times out and the host has to be rebooted.

The clue is arithmetic: on a healthy host, the agents already use more than the cache leaves free. The fix is a budget: a smaller cache or a bigger host, a bounded shipper that buffers to disk and backs off, and memory history sent off the host. The lesson is that a limit moves the failure. It does not create memory.

## Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| Cache killed, small agent still growing | Killer chose the biggest process | Growth of every process over time |
| Host hung, no OOM message | Thrashing | IO and memory pressure, major faults, `-b -1` |
| `Memory cgroup out of memory` | A service hit its own limit | That unit's `MemoryMax` and why it grew |
| `Out of memory` without "cgroup" | The whole host ran out | The memory budget |
| Shipper restarts about once a day | Buffer never drains | Destination errors, retries, buffer size |
| Cache uses more than its setting | Object overhead or transient storage | Object count and cache statistics |
| Only small hosts fail | Fixed limits copied across sizes | Limits as a share of RAM |

Memory is not the only cause of a hang. Also rule out a full disk, slow storage and network loss.

## At scale

- **Alert before the cliff:** low `MemAvailable`, rising pressure, major page faults and OOM counts. In node_exporter these are `node_memory_MemAvailable_bytes`, `node_pressure_memory_stalled_seconds_total`, `node_vmstat_pgmajfault` and `node_vmstat_oom_kill`.
- **Limit every agent** in the base image, and review the total whenever one is added.
- **Set limits by host size** in configuration management, and roll changes out to a few hosts first.
- **Test a logging outage.** Block the destination in a test environment and confirm the site stays up.
- **Consider killing early.** [systemd-oomd](https://www.freedesktop.org/software/systemd/man/latest/systemd-oomd.service.html) acts on pressure before the kernel would. A clean restart can be better than a frozen host, but choose carefully what it may kill.
- **Make health checks notice slowness**, so a stalled host leaves the pool by itself.

## Interview questions

Answer each aloud before reading the outlines.

### Core

1. How does the kernel choose what to kill when memory runs out?
2. What is the difference between `free` and `available`?

### Deeper

3. Several load balancer hosts hang with high memory and need a reboot. There is no clear OOM kill and traffic does not explain it. What do you do first, and what do you check?
4. How can a host hang from low memory without an OOM kill?
5. The log shipper keeps hitting its limit. Do you raise it?

### Senior and staff

6. You set `OOMScoreAdjust=-500` on the cache. Is it safe now?
7. How would you prove a stall was caused by memory?
8. How do you stop this across hundreds of hosts of different sizes?

## Answer outlines

### 1. Choosing a victim

By memory held, plus an adjustment. It finds the biggest, not the cause. A cgroup limit restricts the choice to that group.

### 2. Free and available

`free` is unused memory. `available` estimates what programs could get without swapping, including reclaimable cache.

### 3. Hanging hosts

Drain one host and check its peer has room. Save evidence before rebooting. Read the previous boot's kernel log, list all processes by memory, compare with a healthy host and review recent changes. Add up the budget. Suspect agents whose memory depends on a remote system. Contain it, fix the cause, then add metrics.

- Follow-up: why not just reboot? It hides the cause, and the next host fails the same way.

### 4. A hang without a kill

Reclaim keeps succeeding by dropping code and file pages that are needed again at once. The host spends its time reading them back.

### 5. Raising the limit

Not first. Find out why the buffer does not drain. If the limit really is too low, raise it only when the total still fits with a reserve.

### 6. Score adjustment

Not necessarily. It subtracts half of total memory from the cache's score, so a dominant cache can still be the highest. It adds no memory, and it moves the risk to other processes.

### 7. Proof

Off-host history of available memory, pressure, major faults and disk reads across the window, plus a reproduction. With only a log gap, call it a hypothesis.

### 8. Across the fleet

Limits by host size, a budget checked in configuration management, staged rollout, alerts on pressure, bounded buffers everywhere and a regular test with the logging platform down.

## Quick recall

- The killed process is the biggest, not always the guilty one.
- No OOM message does not mean memory was fine.
- After a reboot, use `journalctl -k -b -1`.
- A limit moves the failure; a budget prevents it.
- Agents that buffer for a remote system need a bound.

Review these after 1, 3, 7, 21 and 60 days:

1. Why did the cache die when the shipper leaked?
2. What is thrashing, and which counters show it?
3. What does `-500` mean on a 4 GB host?
4. Why can a cache use more than its configured size?
5. What do you save before rebooting a hung host?

## Wrapping up and further reading

When a shared host misbehaves, list everything on it and do the sum. Run steps 1 and 4 of the lab; they show the two faces of the same problem, one with a misleading message and one with none.

Further reading:

- [Linux kernel: pressure stall information](https://docs.kernel.org/accounting/psi.html)
- [systemd: resource control](https://www.freedesktop.org/software/systemd/man/latest/systemd.resource-control.html)
- [Fluentd: buffer configuration](https://docs.fluentd.org/configuration/buffer-section)
- [Varnish: sizing your cache](https://github.com/varnishcache/varnish-cache/blob/7.6/doc/sphinx/users-guide/sizing-your-cache.rst)
- [Linux source: how the OOM killer scores processes](https://github.com/torvalds/linux/blob/v6.12/mm/oom_kill.c)
