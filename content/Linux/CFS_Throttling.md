---
title: CFS throttling
date: 2026-12-26
---

Your service has a CPU limit, the dashboard shows average CPU usage well below it, and yet some requests are mysteriously slow. One common cause is CFS throttling.

A CPU limit is a budget of CPU time per short period, usually 100 ms. When a group of processes spends its budget early, the kernel stops it until the next period starts, even if other CPUs are idle.

CFS stands for Completely Fair Scheduler. Kernel 6.6 replaced its task-picking logic with EEVDF, but the quota mechanism described here still applies and is still usually called CFS throttling.

## The pieces involved

```mermaid
flowchart LR
    L[CPU limit in Kubernetes or Docker] --> C[cgroup quota and period]
    C --> S[Kernel scheduler]
    T[Threads in the cgroup] -->|consume CPU time| S
    S -->|budget left| R[Threads run]
    S -->|budget gone| W[Threads wait for next period]
    S --> M[cpu.stat counters]
```

## Step 1: Understand quota and period

On cgroup v2, both values are in one file, in microseconds:

```bash
cat /sys/fs/cgroup/<group>/cpu.max
# example: 20000 100000
```

That means 20 ms of CPU time in every 100 ms, or 0.2 CPU. `max 100000` means no limit. On cgroup v1 the same settings are `cpu.cfs_quota_us` and `cpu.cfs_period_us`.

In Kubernetes, `limits.cpu: 200m` becomes this quota. `requests.cpu` does not: it sets a relative weight used when CPUs are contended, and does not throttle.

## Step 2: See how one request gets slower

Take a request that needs 50 ms of CPU, under a 20 ms quota.

```mermaid
sequenceDiagram
    participant R as Request
    participant K as Kernel
    R->>K: run
    Note over R,K: 0 to 20 ms, running
    K-->>R: budget used up, throttled
    Note over R,K: 20 to 100 ms, waiting
    K->>R: new period
    Note over R,K: 100 to 120 ms, running
    K-->>R: throttled
    Note over R,K: 120 to 200 ms, waiting
    K->>R: new period
    Note over R,K: 200 to 210 ms, finishes
```

The work takes 50 ms of CPU but about 210 ms of real time.

## Step 3: Remember that threads share the budget

The quota belongs to the whole cgroup. With a limit of 1 CPU and 8 threads all busy on 8 cores, the 100 ms budget is gone in 12.5 ms, and all of them wait for the remaining 87.5 ms.

Average usage can also look low. A service that is idle most of the time and bursts now and then can be throttled during each burst while a one minute average shows only a fraction of the limit.

## Step 4: Check whether you are being throttled

```bash
cat /sys/fs/cgroup/<group>/cpu.stat
```

On cgroup v2, look for:

- `nr_periods`: periods in which the limit was being tracked
- `nr_throttled`: periods in which the group was throttled
- `throttled_usec`: total time throttled, in microseconds (v1 has `throttled_time` in nanoseconds)

`nr_throttled / nr_periods` is the share of periods that hit the limit. These are running totals, so compare two readings taken some time apart.

With Prometheus and cAdvisor metrics:

```promql
sum by (namespace, pod, container) (rate(container_cpu_cfs_throttled_periods_total[5m]))
  /
sum by (namespace, pod, container) (rate(container_cpu_cfs_periods_total[5m]))
```

## Try it yourself

Save this as `throttle_demo.py`. Each "request" burns 50 ms of CPU time and reports how long it really took.

```python
import time

def handle_request(cpu_seconds=0.05):
    end = time.process_time() + cpu_seconds
    while time.process_time() < end:
        pass

for i in range(1, 11):
    start = time.monotonic()
    handle_request()
    print(f"request {i:2d}: {(time.monotonic() - start) * 1000:6.1f} ms")
    time.sleep(0.2)
```

On a test machine with cgroup v2 and systemd, run it without and then with a limit:

```bash
python3 throttle_demo.py
sudo systemd-run --scope -p CPUQuota=20% python3 throttle_demo.py
```

On a cgroup v1 machine, you can create the group by hand as root:

```bash
G=/sys/fs/cgroup/cpu/throttle-demo
mkdir $G
echo 100000 > $G/cpu.cfs_period_us
echo 20000  > $G/cpu.cfs_quota_us
sh -c "echo \$\$ > $G/cgroup.procs; exec python3 throttle_demo.py"
cat $G/cpu.stat
rmdir $G
```

The v1 version produced this (the first few requests of each run are shown):

```text
unlimited
request  1:   50.0 ms
request  2:   50.0 ms
request  3:   50.2 ms

limited to 20 ms per 100 ms
request  1:  208.0 ms
request  2:  190.8 ms
request  3:  199.9 ms

nr_periods 41
nr_throttled 20
throttled_time 1494958881
```

The same code became about four times slower. Across 10 requests it spent about 1.5 seconds throttled. Raising the quota to 200 ms per period brought requests back to 50 ms.

## What to do about it

```mermaid
flowchart TD
    A[Latency spikes] --> B{nr_throttled rising?}
    B -->|No| C[Look elsewhere: I/O, locks, GC, network]
    B -->|Yes| D{Do thread counts match the limit?}
    D -->|No| E[Size thread pools and runtime settings to the limit]
    D -->|Yes| F{Is the work CPU heavy?}
    F -->|Yes| G[Optimise it or raise the limit]
    F -->|Short bursts| H[Consider CPU burst or removing the limit]
```

- Thread counts: runtimes may size pools from the host's CPU count. Check the settings for your runtime version, such as `GOMAXPROCS` for Go or `-XX:ActiveProcessorCount` for Java.
- Burst: kernel 5.14 added `cpu.max.burst`, which lets a group save unused quota for later spikes. Your orchestrator may not expose it.
- Removing limits: keeping requests but dropping CPU limits avoids throttling, but one workload can then use all idle CPU, so performance is less predictable. Decide this with whoever runs the cluster.

## Troubleshooting

| What you see | Likely cause | What to check |
|---|---|---|
| High latency, low average CPU | Short bursts hitting the quota | `cpu.stat` over a short interval |
| Throttling after moving to bigger nodes | More threads sharing the same quota | Thread pool and runtime settings |
| `cpu.stat` shows no `nr_throttled` growth | No quota, or wrong cgroup | `cpu.max`, `/proc/<pid>/cgroup` |
| `cpu.max` does not exist | cgroup v1, or CPU controller not enabled | `mount \| grep cgroup` |
| `systemd-run` sets no limit | CPU controller unavailable to the unit | `cgroup.controllers` |

## Wrapping up

A CPU limit controls how much CPU time you get in each period, not just on average. When latency and CPU graphs disagree, read `cpu.stat` before looking anywhere more exotic.