---
title: "Linux performance analysis: the USE method, perf, flame graphs and eBPF"
date: 2026-12-29
tags: linux, performance, perf, flame graphs, ebpf, profiling, interview
---

A service has become slow. CPU looks fine on the dashboard, memory looks fine, and someone suggests adding more servers. How do you find out what is actually slow?

The short answer is to stop guessing and measure in order. First check each resource for how busy it is, whether work is queueing for it and whether it is reporting errors. Then, for the part that looks suspicious, profile or trace it to see which code or which wait is taking the time. A flame graph or a single trace often ends an argument that hours of dashboard reading did not.

## Why it matters

Performance work decides latency, reliability and the size of the bill. Interviews for infrastructure roles often give you "the system is slow" and watch whether you have a method or jump between tools.

This article starts with load average and pressure, and builds on [scheduling](Scheduling.md), [memory](Virtual_Memory.md) and [filesystems and I/O](Filesystems-Inodes-and-the-Page-Cache.md).

## The pieces involved

```mermaid
flowchart TD
    A["Application code"] --> L["Libraries"]
    L --> S["System calls"]
    S --> K["Kernel: scheduler, memory, filesystem, network"]
    K --> H["Hardware: CPU, memory, disk, network card"]
    P["perf: sample stacks on the CPU"] -.-> A
    P -.-> K
    T["strace: watch system calls"] -.-> S
    E["eBPF tools: trace events in the kernel"] -.-> K
    C["vmstat, mpstat, iostat: counters"] -.-> H
```

The solid column is where time is spent. The dotted arrows show which tool looks at which layer. Counters are cheap and tell you which resource to suspect. Profilers and tracers cost more and tell you why.

## Load average and pressure

`uptime` shows three **load averages**, over roughly 1, 5 and 15 minutes. On Linux each counts tasks that are running, waiting for a CPU, or in uninterruptible sleep (`D` state, usually waiting for disk or network storage).

Compare it with the number of CPUs from `nproc`. A load of 8 is comfortable on 16 CPUs and means queueing on 2. But because `D` state tasks count, high load with idle CPUs points to I/O, not to a lack of CPU. In `vmstat 1`, column `r` is runnable tasks and `b` is blocked ones.

**Pressure stall information (PSI)** says how much time was lost waiting:

```bash
cat /proc/pressure/cpu /proc/pressure/memory /proc/pressure/io
```

- `some`: share of time at least one task was stalled.
- `full`: share of time all non-idle tasks were stalled together.
- `avg10`, `avg60`, `avg300`: that share over 10, 60 and 300 seconds.

Load tells you how many tasks want to run; pressure tells you how much it hurts.

## A method: USE and latency

Start with the question, not the tool. What is slow, for whom, since when, and compared with what? "The checkout request takes 2 seconds instead of 200 ms since the 14:00 release" is something you can work on.

The USE method, described by Brendan Gregg, checks every resource for three things:

- Utilization: how busy it is.
- Saturation: work waiting because it cannot be served yet.
- Errors: failures, drops and retries.

Saturation is the one people miss. A disk or CPU can cause delay through queueing even when its average use looks moderate.

For services, people also use RED: request rate, errors and duration. RED tells you that users are hurting. USE helps you find which resource is responsible.

### Latency has a shape

An average hides the slow requests. If 99 requests take 10 ms and one takes 2 seconds, the average is about 30 ms, which describes nobody. Look at percentiles such as p50, p95 and p99. A p99 that is far from p50 points to queueing, lock waits, garbage collection or a slow dependency.

```mermaid
flowchart TD
    Q["Define the problem in numbers"] --> U["Check USE for CPU, memory, disk, network"]
    U --> D{"Is a resource busy or queueing?"}
    D -->|Yes| P["Profile or trace that resource"]
    D -->|No| W["Look at waiting: locks, dependencies, limits"]
    P --> H["State a hypothesis and test it"]
    W --> H
    H --> F["Change one thing and measure again"]
```

Notice the "no" branch. Slow does not mean busy. A program can spend nearly all its time waiting.

## First look at each resource

| Resource | Utilization | Saturation | Errors |
|---|---|---|---|
| CPU | `mpstat -P ALL 1` | `vmstat 1` column `r`, `/proc/pressure/cpu`, throttling counters | Kernel log |
| Memory | `free -h` | `vmstat 1` columns `si` and `so`, `/proc/pressure/memory` | OOM kills in the kernel log |
| Disk | `iostat -xz 1` | `aqu-sz`, `await`, `/proc/pressure/io` | Kernel log |
| Network | `sar -n DEV 1` | Drops, queue overflows with `nstat` | `ip -s link` |

`mpstat`, `iostat`, `sar` and `pidstat` come from the sysstat package.

### CPU: look per core

The lab machine had 10 CPUs and two single-threaded busy programs. The total looked relaxed:

```console
CPU    %usr    %sys   %idle
all   20.03    0.00   79.97
  1  100.00    0.00    0.00
  4  100.00    0.00    0.00
```

Two CPUs were completely full. A single-threaded service in this state cannot go faster however idle the average is. `pidstat 1` then shows which processes are using the time:

```console
UID     PID    %usr  %system   %CPU  Command
  0    3855   99.50     0.00  99.50  slow
  0    3856   99.50     0.00  99.50  slow
```

### vmstat: one line, many clues

`vmstat 1` prints a line a second. Ignore the first line, which averages since boot. Then watch `r` (runnable tasks), `b` (tasks blocked, usually on I/O), `si` and `so` (swapping), `cs` (context switches) and the CPU columns `us`, `sy`, `id` and `wa`.

### Disk

While a loop wrote small synchronous blocks, the lab showed this, trimmed to the useful columns:

```console
Device      w/s     wkB/s   w_await  aqu-sz  %util
vda     9236.63  86213.86      0.09    1.14  83.76
```

About 9,000 writes a second, each taking under 0.1 ms, with roughly one request in flight. `%util` of 84% does not mean the device is nearly at its limit, because it can serve requests in parallel. `/proc/pressure/io` reported tasks stalled about 15% of the time over the last 10 seconds.

## Profiling with perf and flame graphs

A profiler answers "where is the CPU time going?". `perf` does this by sampling: many times a second it records which function is running and how it was called. Code that uses more CPU appears in more samples.

The program in the lab has a hidden mistake. It calls `strlen` on every turn of a loop, so it walks the whole string again for every character:

```c
for (size_t i = 0; i < strlen(text); i++)
    if (text[i] == ' ') n++;
```

Record 5 seconds of one process, then read the result:

```bash
perf record -F 99 -g -p <pid> -- sleep 5
perf report --stdio --no-children
```

```console
    86.06%  slow  libc.so.6  [.] 0x00000000000a2f30
            ---0xffffb60e2f30
               count_spaces
               main
     7.07%  slow  slow       [.] add_numbers
     5.05%  slow  libc.so.6  [.] 0x00000000000a2f38
```

Some lines are trimmed. About 91% of the samples are inside the C library, called from `count_spaces`. The library function shows as a bare address because its symbols are not installed. The call chain above it still tells you where to look.

- `-F 99` samples 99 times a second, a low rate that limits overhead.
- `-g` records call stacks. Without it you see functions but not who called them.
- `-a` in place of `-p` samples the whole machine.

### Flame graphs

A flame graph draws all the sampled stacks as one picture.

```bash
git clone --depth 1 https://github.com/brendangregg/FlameGraph
perf script | ./FlameGraph/stackcollapse-perf.pl > folded.txt
./FlameGraph/flamegraph.pl folded.txt > flame.svg
```

Open `flame.svg` in a browser. Read it like this:

- Each box is a function, and the box below called the box above.
- Width is the share of samples. Wide boxes are where the time goes.
- The left to right order is alphabetical, not time.
- A wide box at the top of a stack is code that is itself running. Start there.

For the program above the shape is roughly:

```mermaid
flowchart BT
    M["main: all samples"] --> C["count_spaces: about 93 percent"]
    M --> A["add_numbers: about 7 percent"]
    C --> S["strlen in the C library: about 92 percent"]
```

This diagram is a sketch of the flame graph, not its real output. The fix is to compute the length once before the loop.

### When stacks look wrong

- Missing symbols show as addresses. Install debug symbols, or keep them in your builds.
- Broken or very short stacks often mean frame pointers were left out by the compiler. Build with `-fno-omit-frame-pointer`, or try `perf record --call-graph dwarf`.
- Interpreted and just-in-time languages need help to show their own function names. Java, Node.js and Python each have their own options or profilers.

### Hardware counters

`perf stat` can report cycles, instructions and cache misses. In the lab's virtual machine these were unavailable:

```console
   2005.92 msec task-clock      #    1.000 CPUs utilized
   <not supported>      cycles
   <not supported>      instructions
```

Many virtual machines hide the hardware counters. Sampling with the software clock still works. Where counters are available, few instructions per cycle suggests the CPU is waiting for memory.

## When the program is waiting, not running

An ordinary CPU profile only samples code that is running. A request stuck for a second on a lock, a disk or a database call barely appears in it. Looking at time spent waiting is called off-CPU analysis.

`strace` can summarise where a program spends time in system calls, including time blocked when you add `-w`:

```console
$ strace -f -c -w bash wait.sh
% time     seconds  usecs/call     calls    errors syscall
 50.06    1.540112      154011        10         5 wait4
 49.41    1.520312      304062         5           clock_nanosleep
```

Here the script runs `sleep 0.3` five times. The parent waits for its child (`wait4`) while the child sleeps (`clock_nanosleep`). The CPU does almost nothing, yet the program takes 1.5 seconds.

`strace` stops the process at every system call, which can slow a busy service badly. Use it briefly, and prefer eBPF tools in production.

Other quick views of a waiting process:

```bash
ps -eo pid,state,wchan:32,comm      # state D or S, and where in the kernel it waits
cat /proc/<pid>/stack               # kernel stack, needs root
```

Language runtimes often give the clearest picture of lock and pool waits: thread dumps for Java, or `pprof` block and mutex profiles for Go.

## Tracing with eBPF

eBPF lets you run small, checked programs inside the kernel when events happen: a system call, a disk request, a new process. They can count and summarise inside the kernel and send you only the result, which costs far less than copying every event out.

```mermaid
sequenceDiagram
    participant U as bpftrace
    participant V as Kernel verifier
    participant K as Kernel event
    participant M as In-kernel map
    U->>V: load small program
    V-->>U: accepted if safe
    K->>M: on each event, update a count or histogram
    U->>M: read the summary
```

`bpftrace` is a short language for this. Which files does `cat` open?

```bash
bpftrace -e 'tracepoint:syscalls:sys_enter_openat /comm == "cat"/ { printf("%s %s\n", comm, str(args.filename)); }'
```

```console
cat /etc/ld.so.cache
cat /lib/aarch64-linux-gnu/libc.so.6
cat /etc/hostname
```

How long do `read` calls take? This builds a histogram in microseconds:

```bash
bpftrace -e '
  tracepoint:syscalls:sys_enter_read { @start[tid] = nsecs; }
  tracepoint:syscalls:sys_exit_read /@start[tid]/ {
    @usecs = hist((nsecs - @start[tid]) / 1000);
    delete(@start[tid]);
  }
  END { clear(@start); }'
```

```console
@usecs:
[0]        394 |@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@|
[1]         94 |@@@@@@@@@@@@                                        |
[2, 4)      47 |@@@@@@                                              |
[4, 8)     247 |@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@                    |
[8, 16)     40 |@@@@@                                               |
```

Press Ctrl-C to stop and print. A histogram shows things an average cannot, such as two separate groups of fast and slow operations.

The BCC and bpftrace projects ship ready-made tools, including `execsnoop` (new processes), `biolatency` (disk latency), `tcpretrans` (retransmissions) and `offcputime` (where threads wait). Package and command names differ between distributions. eBPF tools need root or specific capabilities.

## Common mistakes

### Changing things before measuring

Wrong: raising limits and adding replicas until the graph improves. Right: record a baseline, form one hypothesis, change one thing and compare.

### The streetlight problem

Using only the tool you know, on the layer you know. The USE list exists so that you check every resource.

### Trusting averages

Wrong: "average CPU is 20% and average latency is fine". Right: look per CPU, per instance and at percentiles.

### Reading a flame graph from left to right as time

It is not a timeline. Width is what matters.

### Running heavy tools on a struggling service

Wrong:

```bash
strace -f -p <pid>      # every system call, printed, with no time limit
```

Right: a short, bounded sample.

```bash
perf record -F 99 -g -p <pid> -- sleep 30
```

Even then, know what your tools cost, try them outside production first and treat captured data as sensitive.

### Benchmarking the cache

A second run is often faster because data is already in memory. Decide whether you want warm or cold numbers, and repeat the measurement several times.

## Hands-on lab

Goal: find a CPU hot spot with `perf`, then track down activity that is easy to miss.

Profiling needs privilege. This lab uses a privileged container, which has broad access to the Docker host or its virtual machine, so run it only on your own machine or a disposable VM. `perf` and `bpftrace` depend on the host kernel, and worked in Docker Desktop on an Apple M4. Other setups may differ.

```bash
docker run --rm -it --privileged ubuntu:24.04 bash
```

Inside the container:

```bash
apt-get update && apt-get install -y gcc libc6-dev sysstat procps git ca-certificates perl linux-tools-generic bpftrace
mount -t tracefs tracefs /sys/kernel/tracing
mkdir /lab && cd /lab
PERF=$(ls /usr/lib/linux-tools*/*/perf | head -1)
```

The `perf` wrapper command looks for a build matching the running kernel, which a container usually does not have, so the lab calls the binary directly as `$PERF`. The `mount` line lets `bpftrace` find kernel tracepoints. If it says the filesystem is already mounted, carry on.

### Part 1: a hot spot

```bash
cat > slow.c <<'EOF'
#include <string.h>

static char text[20001];

long count_spaces(void) {
    long n = 0;
    for (size_t i = 0; i < strlen(text); i++)
        if (text[i] == ' ') n++;
    return n;
}

long add_numbers(void) {
    long sum = 0;
    for (long i = 0; i < 200000; i++) sum += i;
    return sum;
}

int main(void) {
    for (int i = 0; i < 20000; i++) text[i] = (i % 8) ? 'a' : ' ';
    volatile long total = 0;
    for (;;) total += count_spaces() + add_numbers();
}
EOF
gcc -O0 -g -fno-omit-frame-pointer -o slow slow.c
./slow &
SLOW=$!
mpstat -P ALL 1 1
$PERF record -F 99 -g -p $SLOW -o perf.data -- sleep 5
$PERF report -i perf.data --stdio --no-children | head -30
```

Expected: one CPU near 100%, and most samples inside the C library below `count_spaces`.

`-O0` turns optimisation off. With optimisation, the compiler may move the `strlen` call out of the loop by itself and hide the mistake.

Stop the program:

```bash
kill $SLOW
```

As an exercise, move `strlen(text)` into a variable before the loop in `slow.c`, then repeat the compile, start, record and report steps. Predict the new split first. Stop the program again when you finish.

### Part 2: a flame graph

```bash
git clone --depth 1 https://github.com/brendangregg/FlameGraph
$PERF script -i perf.data | ./FlameGraph/stackcollapse-perf.pl > folded.txt
./FlameGraph/flamegraph.pl folded.txt > flame.svg
ls -l flame.svg
```

Copy `flame.svg` out with `docker cp` from another terminal and open it in a browser. The graph shows your most recent profile.

If `git clone` fails with a certificate verification error, your network probably inspects TLS traffic and the container does not trust its certificate. Do not turn certificate checking off. Clone on your own machine instead and copy the folder in, using `docker ps` to find the container ID:

```text
git clone --depth 1 https://github.com/brendangregg/FlameGraph
docker cp FlameGraph <container-id>:/lab/
```

### Break it

Start this, then pretend you did not write it:

```bash
while :; do date >/dev/null; done &
```

The machine is busy, but no long-running program accounts for it. Find the name of the program that is being started over and over. Use `vmstat 1` for the first clue, then write a `bpftrace` one-liner on the `tracepoint:sched:sched_process_exec` event that counts new programs by name. Explain why `top` is a poor tool here. Stop the loop with `kill %1`.

### Cleanup

Type `exit`. The container and everything in it is removed.

## A real incident: Roblox's 73 hour outage

This comes from the return to service report published by Roblox, written with HashiCorp.

Symptom: starting on 28 October 2021, Roblox was out for 73 hours. It began with degraded secret storage and high CPU load on one server of Consul, the system its services used to find each other. Write latency in Consul rose from typically under 300 ms to about 2 seconds.

What they tried: replacing a node, suspecting bad hardware. Replacing the cluster with machines with twice as many cores. Restoring from a snapshot. Cutting load. None of these fixed it.

What worked: looking inside the process. Analysis of `perf` reports and flame graphs from the Consul servers showed that the code paths of a recently enabled "streaming" feature were causing the contention and high CPU use. After they disabled streaming, the median write latency returned to 300 ms.

Root cause: two separate problems. Under very heavy read and write load, streaming caused heavy contention on a single Go channel. The report says the larger machines, with two processor sockets, made this worse. Separately, the database library Consul used for its log had a pathological slowness in tracking free pages, which was identified in the days after the incident.

```mermaid
flowchart TD
    S["Slow writes and high CPU"] --> H["Suspect hardware: replace"]
    H --> L["Suspect load: bigger machines, less traffic"]
    L --> P["Profile with perf and flame graphs"]
    P --> F["Streaming code path causes contention"]
    F --> D["Disable streaming: latency recovers"]
```

Other factors in the report: one Consul cluster served many workloads, and important monitoring depended on the affected systems.

Lessons:

- More hardware does not fix contention, and can make it worse.
- Profile the slow process early instead of only theorising from outside it.
- Your observability must not depend on the thing it observes.

Source: [Roblox: return to service](https://about.roblox.com/newsroom/2022/01/roblox-return-to-service-10-28-10-31-2021).

## Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| Slow, average CPU low | One busy core, throttling or waiting | `mpstat -P ALL`, `cpu.stat`, off-CPU analysis |
| High load, idle CPU | Tasks blocked on I/O | `vmstat` column `b`, `iostat`, `D` state |
| High `%sy` | Heavy system calls, context switching or networking | `perf top`, `vmstat` column `cs`, `pidstat -w` |
| Periodic latency spikes | Garbage collection, cron jobs, flushes, noisy neighbours | Line up spikes with timers and logs |
| Fast once, slow under concurrency | Lock or pool contention | Thread or mutex profiles |
| Busy host, no busy process | Many short-lived processes | `execsnoop` or an exec trace |
| `perf` shows only addresses | No symbols | Debug symbols |
| `perf` stacks look broken | No frame pointers | Rebuild, or `--call-graph dwarf` |
| Hardware events `<not supported>` | Virtual machine hides counters | Use `cpu-clock` sampling |

## At scale

### Continuous profiling

Profiling only after something breaks means you have nothing to compare with. A continuous profiler samples all services at a low rate all the time, so you can compare the flame graph before and after a release. Tools in this area include Grafana Pyroscope and Parca. It costs some overhead and storage, and stack data can reveal internal details, so control access.

### Fleet view

With thousands of machines, ask whether all are slow or only some. Comparing a slow instance with a healthy one is often the quickest route: different kernel, hardware, zone, neighbour or data.

### Capacity and queueing

As a resource gets close to full, waiting time grows much faster than use. This is why you keep headroom instead of planning for 100%. For many concurrent systems, Little's law is a handy check: average requests in progress equals arrival rate times average time in the system. At 200 requests a second and 0.5 seconds each, about 100 are in progress, so a pool of 50 will queue.

### Trade-offs

| Approach | You gain | You pay |
|---|---|---|
| Metrics | Cheap, always on | Little detail |
| Distributed tracing | Which service and call is slow | Instrumentation, sampled data |
| Sampling profiler | Which code uses CPU | Misses waiting unless you profile it |
| Event tracing | Exact behaviour | Overhead and large output |

## Interview questions

Answer each out loud before reading the outlines.

### Basic

1. What is the USE method?
   - Follow-up: give a saturation measure for each resource.
2. Why are percentiles better than averages for latency?
   - Follow-up: can you average the p99 of ten servers?

### Intermediate

3. CPU usage is 20% but a service is CPU bound. How is that possible?
   - Follow-up: what about a container with a CPU limit?
4. How does a sampling profiler work?
   - Follow-up: what does it not see?
5. How do you read a flame graph?
   - Follow-up: the stacks are only one frame deep. Why?

### Senior and staff

6. A request is slow but the process uses almost no CPU. What do you do?
   - Follow-up: how would you do it in production without hurting the service?
7. Why can adding cores make a service slower?
   - Follow-up: how would you confirm it?
8. Design a way to catch performance regressions before users do.
   - Follow-up: what do you compare against?

### Live troubleshooting

9. p99 latency of an API doubled at 14:00 with no deployment. Walk through your first fifteen minutes.

## Answer outlines

### 1. USE

For every resource: utilization, saturation, errors. CPU run queue and pressure, memory swapping and pressure, disk queue length and latency, network drops and overflows.

### 2. Percentiles

They show the experience of slow requests. You cannot average percentiles. Combine the underlying histograms and compute the percentile again.

### 3. Low average, CPU bound

One thread can fill only one core, so it may be saturated while others idle. A CPU limit can throttle a container while the host is idle. Check per core and `cpu.stat`.

### 4. Sampling profiler

It records the running stack at intervals, so frequency of appearance estimates share of CPU time. It misses waiting time and may miss very short events. Overhead is controlled by the sampling rate.

### 5. Flame graph

Stacks grow upwards, width is share of samples, order is not time, and wide tops are where code runs. Shallow stacks usually mean missing frame pointers or symbols.

### 6. Slow with no CPU

Off-CPU analysis: find what it waits for. Check traces for slow dependencies, thread dumps or mutex profiles for locks and pools, and short eBPF traces for disk and network waits. Prefer bounded, in-kernel summaries over `strace`.

### 7. More cores, slower

Lock or shared-structure contention grows with parallelism, cache lines move between cores, and memory on another socket is slower. Compare profiles at different core counts, look for time in locking functions, and test by limiting or pinning CPUs.

### 8. Catching regressions

Load tests with realistic data in the pipeline, canary releases comparing latency, errors and resource use with the current version under the same traffic, continuous profiles to compare, and budgets that stop a rollout automatically.

### 9. p99 doubled

Confirm and scope it: which endpoints, instances and zones, and did traffic change? Look for non-deployment changes: configuration, flags, data growth, scheduled jobs, dependency latency, certificate or infrastructure events. Use traces to find the slow span, then USE on the affected hosts. Mitigate as soon as you have a safe action, and keep evidence such as a profile before restarting.

## Quick recall

- Define the problem with numbers first.
- USE: utilization, saturation, errors.
- Look per CPU and at percentiles.
- `perf` shows running code. Waiting needs off-CPU tools.
- In a flame graph, width matters and order does not.
- eBPF summarises events inside the kernel.
- Change one thing, then measure again.

Review these after 1, 3, 7, 21 and 60 days:

1. What do `r` and `b` mean in `vmstat`?
2. Why is `%util` misleading for SSDs?
3. What do `-F 99` and `-g` do in `perf record`?
4. What causes broken stacks?
5. What is off-CPU time?
6. State Little's law.
7. Which command would you use to find short-lived processes?
8. What did profiling reveal in the Roblox outage?

## Wrapping up and further reading

Good performance work is mostly patience: state the problem in numbers, check every resource, look inside the one that stands out, and prove the fix with the same measurement. Say that sequence in an interview, and name what each tool cannot see, and you will sound like someone who has done it.

Further reading:

- [Brendan Gregg: the USE method](https://www.brendangregg.com/usemethod.html)
- [Brendan Gregg: flame graphs](https://www.brendangregg.com/flamegraphs.html)
- [perf-record(1) manual page](https://man7.org/linux/man-pages/man1/perf-record.1.html)
- [bpftrace project](https://github.com/bpftrace/bpftrace)
- [Linux kernel documentation: Pressure Stall Information](https://docs.kernel.org/accounting/psi.html)
- [Roblox: return to service, 2021](https://about.roblox.com/newsroom/2022/01/roblox-return-to-service-10-28-10-31-2021)
