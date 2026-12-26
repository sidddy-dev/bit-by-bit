---
title: Understanding Linux load average
date: 2026-12-26
---


Your alert says the load average on a server is 12. Is that bad?

It depends on how many CPUs the machine has and what those 12 tasks are doing. On Linux, load average is the average number of tasks that are either running, waiting for a CPU, or stuck in uninterruptible sleep (usually waiting on I/O). It is not a CPU usage percentage.

## The pieces involved

```mermaid
flowchart LR
    subgraph Tasks
        R[R: running or waiting for CPU]
        D[D: uninterruptible sleep]
        S[S and I: sleeping or idle]
    end
    R -->|counted| K[Kernel load calculation]
    D -->|counted| K
    S -.->|not counted| K
    K --> P["/proc/loadavg"]
    P --> U[uptime, top, monitoring agents]
```

A "task" here means a thread, so one process with 50 busy threads can add 50 to the load.

## Step 1: Read the numbers

```console
$ uptime
 12:22:07 up 0 min,  0 user,  load average: 0.07, 0.02, 0.00

$ cat /proc/loadavg
0.07 0.02 0.00 1/143 18930
```

The first three numbers are the 1, 5 and 15 minute averages. In `/proc/loadavg`, `1/143` means 1 task is runnable right now out of 143 in total, and `18930` is the most recently created process ID.

Read the three together. If the 1 minute value is well above the 15 minute value, load is rising. If it is well below, the spike is passing.

## Step 2: Compare with the CPU count

```console
$ nproc
2
```

Divide the load by the number of CPUs. A load of 2 on this machine means there is roughly one task per CPU. A load of 12 means about six tasks competing for each CPU, if they are all in the R state. On a 64 CPU machine, 12 is unremarkable.

Treat 1.0 per CPU as a point to start looking, not as a failure threshold. A batch server can sit above it all day without anyone minding, while a latency-sensitive API may suffer below it because of short bursts that the average smooths out.

## Step 3: Know how the average moves

The kernel samples the number of R and D tasks about every 5 seconds and folds each sample into three exponentially damped averages.

```mermaid
sequenceDiagram
    participant T as Scheduler
    participant L as Load calculation
    participant Y as You
    loop about every 5 seconds
        L->>T: How many tasks are in R or D?
        T-->>L: n
        L->>L: blend n into the 1, 5 and 15 minute averages
    end
    Y->>L: cat /proc/loadavg
    L-->>Y: three averages
```

This has a practical consequence. "1 minute average" does not mean a plain average of the last 60 seconds. If an idle machine suddenly gets 4 busy tasks, after one minute the 1 minute value is only about 2.5 (63% of the way there). It also takes a while to fall after the work stops.

## Step 4: Find out what is being counted

```console
$ ps -eLo state= | sort | uniq -c
     40 I
      1 R
    104 S
```

To list only the tasks that contribute to load:

```bash
ps -eLo state,pid,tid,wchan:32,comm | awk '$1 == "R" || $1 == "D"'
```

`R` points to CPU demand. `D` points to something the task is waiting on inside the kernel, often a slow disk or an unresponsive NFS server. The `wchan` column gives a hint about where it is waiting. One snapshot can miss short-lived tasks, so run it a few times.

## Step 5: Check pressure stall information

Kernels 4.20 and later, built with PSI support, tell you how much time tasks spent stalled.

```console
$ cat /proc/pressure/cpu
some avg10=0.27 avg60=0.14 avg300=0.03 total=180149
full avg10=0.00 avg60=0.00 avg300=0.00 total=0
```

`some avg10=0.27` means that over the last 10 seconds, at least one task was waiting for a CPU 0.27% of the time. There are matching files for `io` and `memory` in the same directory. Load tells you how many tasks are queued or blocked; pressure tells you how much of the time work was held up.

## Deciding what to do

```mermaid
flowchart TD
    A[Load is high] --> B{Higher than CPU count?}
    B -->|No| C[Probably fine. Check latency if users complain]
    B -->|Yes| D{Which state dominates?}
    D -->|R| E[CPU demand: find the busy processes]
    D -->|D| F[Blocked tasks: check disk, NFS, memory pressure]
    E --> G[Fix the code, limit concurrency, or add CPU]
    F --> H[Fix the slow dependency. More CPU will not help]
```

## Try it yourself

This starts two busy loops per CPU and watches the load climb. Use a test machine, not production. Each loop stops by itself after 90 seconds.

```bash
N=$(nproc)
for i in $(seq $((N*2))); do
  timeout 90 sh -c 'while :; do :; done' &
done

for t in 15 30 45 60 75; do
  sleep 15
  echo "t=$t $(cat /proc/loadavg)"
done

cat /proc/pressure/cpu
wait

for t in 30 60; do
  sleep 30
  echo "after=$t $(cat /proc/loadavg)"
done
```

On a 2 CPU machine with kernel 6.18, running 4 loops, this is what came out:

```text
t=15 0.94 0.21 0.07 5/151 18951
t=30 1.62 0.40 0.13 5/150 18953
t=45 2.15 0.58 0.20 5/150 18955
t=60 2.56 0.74 0.26 5/150 18957
t=75 2.88 0.90 0.32 5/150 18959

some avg10=99.12 avg60=70.11 avg300=22.18 total=75164021
full avg10=0.00 avg60=0.00 avg300=0.00 total=0

after=30 1.89 0.95 0.36 1/142 18964
after=60 1.15 0.86 0.35 1/142 18966
```

Things to notice:

- Four tasks were runnable the whole time, yet the 1 minute value had only reached 2.88 after 75 seconds.
- Each loop got about 50% of a CPU, because four of them shared two.
- CPU pressure reached 99%, meaning some task was almost always waiting.
- After the loops ended, the 1 minute value fell quickly while the 5 and 15 minute values lagged behind.

Your numbers will differ with your CPU count and whatever else is running. The loops show up as `R`; this exercise does not produce `D` state tasks.

## Containers

Inside a container, `/proc/loadavg` usually reports the whole host, not your container, unless something such as LXCFS virtualizes it. `nproc` may also not reflect your CPU quota. A container can be slow because it is being throttled while the load looks modest, so check `nr_throttled` and `throttled_usec` in the cgroup's `cpu.stat` (cgroup v2).

## Alerting

If you use Prometheus with node_exporter, normalise by CPU count so one rule works across machine sizes:

```promql
node_load5
  / on (instance) count by (instance) (node_cpu_seconds_total{mode="idle"})
  > 1.5
```

The 1.5 is a starting value to tune. Pair it with a symptom your users feel, such as request latency, before paging anyone.

## Troubleshooting

| What you see | Likely cause | What to check |
|---|---|---|
| High load, high CPU usage | More runnable work than CPUs | `top`, or `pidstat -u 1` |
| High load, low CPU usage | Tasks in D state | The `ps` command in step 4, `iostat -xz 1`, NFS mounts |
| Low load, slow application | CPU quota throttling, or waiting on the network | cgroup `cpu.stat`, application latency metrics |
| Load stays high after a fix | Averages have not decayed yet | The `R/total` field and the 1 minute trend |
| `pidstat` or `iostat` not found | sysstat is not installed | Install the `sysstat` package |
| `/proc/pressure` missing or unreadable | PSI not built in or not enabled | Kernel version and the `psi=1` boot parameter |

## Wrapping up

When you next see a load of 12, ask two questions: how many CPUs are there, and are those tasks running or blocked? The answers tell you whether to look at your code, your storage, or nothing at all.