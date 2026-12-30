---
title: "Linux troubleshooting playbook: from the first minute to the core dump"
date: 2026-12-29
tags: linux, troubleshooting, strace, lsof, dmesg, core dumps, sre, interview
---

It is 3 a.m. and a page says a service is failing. The logs show one unhelpful line, or nothing at all. You have a shell on the machine. What do you type first?

The short answer is that you follow an order. Find out what is broken and for whom, protect users, keep the evidence, take a quick look at the whole machine, and only then look inside the process that is misbehaving. A playbook is that order written down, so that you do not have to invent it while tired and under pressure.

## Why it matters

Reliability and infrastructure interviews often include a live debugging round: something is broken, you say what you would check, and the interviewer tells you what you see. They are judging your method as much as your knowledge. The same method shortens real incidents.

This article ties the Linux track together. It leans on [performance analysis](Linux-Performance-Analysis-USE-perf-and-Flame-Graphs.md) for slow systems, [filesystems](Filesystems-Inodes-and-the-Page-Cache.md) for full disks, [systemd](Systemd-Services-Restarts-Timers-and-Resource-Limits.md) for services and [the networking stack](Linux-Networking-Stack-Routing-Netfilter-and-Sockets.md) for connection problems.

## The playbook at a glance

```mermaid
flowchart TD
    D["1. Define: what is broken, for whom, since when"] --> M["2. Mitigate if a safe action exists"]
    M --> C["3. What changed around that time?"]
    C --> H["4. Check the host: errors, saturation, disk space"]
    H --> P["5. Inspect the process: state, logs, files, system calls"]
    P --> T["6. State a hypothesis and test it"]
    T -->|Wrong| C
    T -->|Right| F["7. Fix, verify with users, record"]
```

The order matters. Restoring service comes before understanding it, provided you do not destroy the evidence. If rolling back, restarting or moving traffic will help, do it, but first spend a few seconds saving what a restart would erase: recent logs, the process list and, for a hang, the thread states.

Keep a running note with times: what you saw, what you changed and what happened. It helps your colleagues and writes most of the incident review for you.

## The first minute

Netflix's performance team published a well-known list of ten commands for the first 60 seconds on a host:

```bash
uptime
dmesg | tail
vmstat 1
mpstat -P ALL 1
pidstat 1
iostat -xz 1
free -m
sar -n DEV 1
sar -n TCP,ETCP 1
top
```

Commands that take `1` repeat every second until you press Ctrl-C, so watch a few lines and move on. `mpstat`, `pidstat`, `iostat` and `sar` need the sysstat package, so it is worth having it installed before you need it.

| Look at | Asking |
|---|---|
| Load averages | Rising or falling? |
| Kernel messages | OOM kills, disk errors, dropped packets? |
| `vmstat` | Run queue, blocked tasks, swapping? |
| Per CPU | One core full? |
| Disk | High latency or queues? |
| Memory | Is `available` very low? |
| Network and TCP | Traffic drop, retransmissions? |

Add two that the list does not include and that catch many outages:

```bash
df -h; df -i                # out of space or inodes
systemctl --failed          # services that have failed
```

Your aim is not to diagnose everything. It is to decide which area to look at next.

## Logs and the kernel

Logs are the program's own account. The kernel log is the operating system's.

```bash
journalctl -u <service> --since "30 min ago"
journalctl -p err -b
dmesg -T | tail -50
tail -f /var/log/<app>.log
```

- Find the first error, not the loudest. Later errors are often consequences of the first.
- Line up timestamps across services, and check the time zone and clock of each.
- Compare with a healthy host or an earlier day. A frightening message that appears every day is probably not your cause.

The kernel log is where you find out-of-memory kills, disk and filesystem errors, segfaults and full connection tables. Reading it often needs root. Inside an ordinary container, `dmesg` fails with `read kernel buffer failed: Operation not permitted`, so look on the host.

No log at all is also a clue. The program may have died before setting up logging, may be writing somewhere else or may be buffering its output.

## Looking inside a process

The `/proc` directory shows what the kernel knows about every process, without installing anything.

```bash
ps -eo pid,ppid,stat,wchan:32,etime,cmd      # state and what it is waiting in
cat /proc/<pid>/status                       # state, memory, threads, identity
cat /proc/<pid>/limits                       # open files and other limits
ls -l /proc/<pid>/fd                         # open files and sockets
tr '\0' ' ' < /proc/<pid>/cmdline            # exact command line
ls -l /proc/<pid>/cwd /proc/<pid>/exe        # working directory and binary
```

`/proc/<pid>/environ` holds the environment variables. It often contains passwords and tokens, so avoid printing it into tickets or chat.

The state letter narrows things quickly:

```mermaid
flowchart LR
    S["State in ps"] --> R["R: running or ready, so look at CPU"]
    S --> SL["S: sleeping, so find what it waits for"]
    S --> D["D: waiting in the kernel, often disk or NFS"]
    S --> Z["Z: zombie, so look at its parent"]
    S --> T["T: stopped or being traced"]
```

`wchan` names the kernel function where a sleeping process waits. In a test, `cat` reading a named pipe that nobody was writing to showed:

```console
  PID STAT WCHAN                            CMD
 3221 S    wait_for_partner                 cat /tmp/queue
```

It is not broken. It is waiting for the other end.

## strace and lsof

### strace: what is the program asking the kernel?

`strace` prints a program's system calls and their results. It works on programs you have no source code for.

```bash
strace -f -e trace=openat,connect ./app      # follow children, filter calls
strace -p <pid>                              # attach to a running process
strace -f -tt -T -o trace.txt -p <pid>       # timestamps and time per call
```

A script failed with no message at all. The trace names the reason:

```console
openat(AT_FDCWD, "/etc/report/settings", O_RDONLY) = -1 ENOENT (No such file or directory)
+++ exited with 1 +++
```

Attached to the waiting `cat` above, it shows the call that never returns:

```console
openat(AT_FDCWD, "/tmp/queue", O_RDONLY
```

| Result | Meaning |
|---|---|
| `ENOENT` | No such file or directory |
| `EACCES`, `EPERM` | Permission or privilege problem |
| `ECONNREFUSED` | Nothing accepted the connection |
| `ETIMEDOUT` | No answer in time |
| `EADDRINUSE` | The port is already taken |
| `EMFILE` | This process has too many open files |
| `EAGAIN` | Try again. Normal for non-blocking calls |

Many failed calls are normal, because programs search several paths. Look at the last failures before the problem.

`strace` slows the program it traces, sometimes drastically, and its output can contain sensitive data. On a busy production service, attach briefly or use eBPF tools instead. Attaching needs permission: root or the `SYS_PTRACE` capability.

### lsof: who has what open?

```bash
lsof -p <pid>                  # everything one process has open
lsof -nP -i :8080              # who is using a port
lsof +L1                       # deleted files that are still open
lsof /var/log/app.log          # who has this file open
```

A process that opened files and never closed them hit its limit of 64:

```console
[Errno 24] Too many open files: '/etc/hostname'
$ lsof -p <pid> | awk '$4 ~ /^[0-9]/ {print $NF}' | sort | uniq -c | sort -rn
     61 /etc/hostname
      2 pipe
      1 /dev/null
```

The count by name points straight at the leak. Raising the limit would only delay the failure.

## Crashes and core dumps

When a program dies from a signal such as `SIGSEGV` (an invalid memory access), the shell reports 128 plus the signal number, so 139 for a segfault.

A core dump is a copy of the process's memory at the moment it died. A debugger can open it later and show where it was.

```mermaid
sequenceDiagram
    participant P as Program
    participant K as Kernel
    participant F as Core file or collector
    participant G as Debugger
    P->>K: invalid memory access
    K->>F: write memory image, if limits and settings allow
    K-->>P: terminate with SIGSEGV
    G->>F: open with the matching binary
    F-->>G: stack and variables
```

Two settings decide whether you get one:

```bash
ulimit -c                             # maximum core size, 0 means none
cat /proc/sys/kernel/core_pattern     # where it goes
```

`core_pattern` may be a file name, or start with `|` to pipe the dump to a collector such as `systemd-coredump`. In that case use `coredumpctl list` and `coredumpctl gdb`. The setting applies to the whole machine, including its containers.

In a test, a small C program passed a null pointer to `strlen`:

```console
$ gdb -batch -ex bt ./crash core
Program terminated with signal SIGSEGV, Segmentation fault.
#0  __strlen_asimd () at ../sysdeps/aarch64/multiarch/strlen_asimd.S:96
#1  0x0000aaaab14d08b0 in greet (u=0xffffcb724820) at crash.c:7
#2  0x0000aaaab14d08f8 in main () at crash.c:12
```

Read down the stack until you reach your own code. The crash is inside the C library, but the mistake is at `crash.c:7`, where printing the variable showed `{name = 0x0}`.

To debug you need the exact binary that crashed, with symbols. Keep symbols for every release. A core dump can contain passwords, keys and customer data, so restrict access and delete it when you are done.

For a process that is hung rather than dead, `gcore <pid>` takes a dump while it keeps running, after a short pause. Runtimes have their own tools too: thread dumps for Java, and goroutine dumps for Go.

## Common mistakes

### Restarting before looking

Wrong: restart, the alert clears, and nobody knows why. Right: capture state first if it takes seconds, then restart.

```bash
ps -eo pid,stat,wchan:32,etime,cmd > ps.txt
journalctl -u <service> --since "1 hour ago" > service.log
```

### Changing several things at once

If three changes fix it, you do not know which one did, or what the other two broke.

### Fixating on the first theory

Ask what you would expect to see if the theory were wrong, and check that.

### Looking only at your own service

Check dependencies, the network, certificates, disk space and scheduled jobs.

### Treating a symptom as the cause

Wrong: raise the open file limit for a leak. Right: find what is not being closed.

### Debugging alone for too long

If you are not making progress after a while, or users are badly affected, escalate. Asking early is a strength in an incident.

## Hands-on lab

Goal: diagnose a silent failure, a hang, a leak and a crash, using a different tool for each.

You need Docker. The container gets one extra permission, `SYS_PTRACE`, so that the tracing tools can attach. It is not privileged.

```bash
docker run --rm -it --cap-add SYS_PTRACE ubuntu:24.04 bash
```

Inside the container:

```bash
apt-get update && apt-get install -y strace lsof procps gdb gcc libc6-dev python3 iproute2
mkdir /lab && cd /lab
```

### Part 1: a silent failure

```bash
cat > report.sh <<'EOF'
#!/bin/sh
cat /etc/report/settings >/dev/null 2>&1 || exit 1
echo "report written"
EOF
chmod +x report.sh
./report.sh; echo "exit=$?"
strace -f -e trace=openat ./report.sh
```

Expected: exit 1 with no message, and a trace ending in `ENOENT` for the settings file.

### Part 2: a hang

```bash
mkfifo /tmp/queue
cat /tmp/queue &
CATPID=$!
sleep 1
ps -o pid,stat,wchan:32,cmd -p $CATPID
timeout 3 strace -p $CATPID
echo hello > /tmp/queue
```

Expected: state `S`, a trace stopped in `openat`, and then `hello` once something writes to the pipe.

### Part 3: a leak

```bash
cat > leak.py <<'EOF'
import time

handles = []
try:
    while True:
        handles.append(open("/etc/hostname"))
        time.sleep(0.01)
except OSError as error:
    print(error, flush=True)
    time.sleep(300)
EOF
bash -c 'ulimit -n 64; exec python3 leak.py' &
LEAKPID=$!
sleep 3
grep 'open files' /proc/$LEAKPID/limits
lsof -p $LEAKPID | awk '$4 ~ /^[0-9]/ {print $NF}' | sort | uniq -c | sort -rn | head -3
kill $LEAKPID
```

Expected: `Too many open files`, and about 61 open handles on one file.

### Part 4: a crash

```bash
cat > crash.c <<'EOF'
#include <stdio.h>
#include <string.h>

struct user { const char *name; };

static void greet(const struct user *u) {
    printf("name is %zu bytes\n", strlen(u->name));
}

int main(void) {
    struct user u = {0};
    greet(&u);
    return 0;
}
EOF
gcc -g -O0 -o crash crash.c
./crash; echo "exit=$?"
gdb -batch -ex run -ex bt -ex 'frame 1' -ex 'print *u' ./crash
```

Expected: exit 139, then a stack pointing to `greet` and a `name` that is `0x0`. `gdb` may warn that it cannot disable address randomisation, which does not matter here.

If `cat /proc/sys/kernel/core_pattern` shows a plain file name, try a core dump as well: `ulimit -c unlimited`, run `./crash`, then `gdb -batch -ex bt ./crash core`. Do not change `core_pattern`, because it affects the whole Docker host.

### Break it

Set this up without thinking about what it does:

```bash
python3 -c 'import socket,time; s=socket.socket(); s.bind(("0.0.0.0",8080)); s.listen(); time.sleep(600)' &
cat > service.py <<'EOF'
import socket
import sys

try:
    server = socket.socket()
    server.bind(("0.0.0.0", 8080))
except OSError:
    sys.exit(1)
print("listening")
EOF
python3 service.py; echo "exit=$?"
```

The service exits with no message. Find which system call fails and why, and then which process is responsible, without using your memory of the setup. Say what you would change in `service.py` so that the next person does not need `strace`.

### Cleanup

Type `exit`. The container and everything in it is removed.

## A real incident: a crash that led to the Go compiler

This comes from Cloudflare's published account of a bug they found in the Go compiler for arm64 processors.

Symptom: monitoring showed very occasional crashes in a service on arm64 machines, with errors while the Go runtime was walking the program's stack.

First theory: rare memory corruption, then a link to some error handling that used Go's `panic` and `recover`. They removed that code and the crashes stopped. A month later they were back, at up to 30 a day, with no recovered panics at all.

Narrowing down: every segmentation fault had happened while one function in a networking library was being interrupted by the runtime. Reading the code did not explain it.

Breakthrough: they captured a core dump from production and examined it in a debugger. The interrupted function had been paused between two instructions that each adjusted part of the stack pointer. At that instant the pointer was wrong, so anything that walked the stack went astray.

Root cause: a compiler bug. For functions with large stack frames, a single adjustment was turned into two instructions, and the runtime could interrupt between them.

Proof and fix: they wrote a small program using only the standard library that reproduced the crash, reported it, and the bug was fixed in Go 1.23.12, 1.24.6 and 1.25.0.

```mermaid
flowchart LR
    A["Rare crashes"] --> B["Theory: error handling"]
    B --> C["Workaround seems to work"]
    C --> D["Crashes return"]
    D --> E["Core dump: paused between two instructions"]
    E --> F["Small reproducer"]
    F --> G["Compiler fixed"]
```

Lessons:

- A workaround that stops a symptom does not prove your theory.
- A core dump can answer what logs and code reading cannot.
- Turn a suspicion into a small reproducer. It proves the cause and gets it fixed.
- At large scale, very rare bugs happen every day.

Source: [Cloudflare: how we found a bug in Go's arm64 compiler](https://blog.cloudflare.com/how-we-found-a-bug-in-gos-arm64-compiler/).

## Live scenarios and troubleshooting table

These are the kind of prompts used in debugging interviews. Say your first three checks before reading the table.

### "The website is down"

Scope it: everyone or some, all pages or one? Then follow the request: name resolution, network, load balancer, process listening, application errors, database. Ask what changed.

### "The server is slow"

Slow at what, measured how? Then the first minute commands, then the busy or waiting resource.

### "The service restarts every few minutes"

Exit status and signal, kernel log for OOM kills, restart policy and health check settings, and what runs on that schedule.

| Symptom | First checks |
|---|---|
| Exits with no message | `strace -f`, exit status, run in the foreground |
| Exit 137 | Kernel log for OOM, who sent `SIGKILL`, memory limit |
| Exit 139 | Core dump, recent release, library versions |
| Hangs | `ps` state and `wchan`, `strace -p`, thread dump |
| `Too many open files` | `/proc/<pid>/limits`, `lsof -p` counted by type |
| `Address already in use` | `ss -lntp` |
| `No space left on device` | `df -h`, `df -i`, `lsof +L1` |
| `Permission denied` | `namei -l`, process identity, security modules |
| `Cannot allocate memory` or fork failures | Memory, `pids.max`, thread count |
| Works by hand, fails as a service | User, environment, working directory, sandboxing |
| Works on one host, not another | Compare versions, configuration, kernel and data |

## At scale

With thousands of hosts you rarely start by logging in to one. Start with metrics, logs and traces gathered centrally, find which hosts or requests differ, then log in to one bad and one good example.

- Write runbooks for known alerts: what it means, how to check, how to mitigate and when to escalate. Update them after each incident.
- Keep tools available. Minimal images often lack them. In Kubernetes, `kubectl debug` can attach a temporary container with tools to a running pod.
- Collect evidence automatically: core dumps to a protected store, and a snapshot of process state before an automatic restart.
- Keep access auditable. Production shells, traces and dumps touch sensitive data.
- Make incidents visible early, with clear roles: one person leads, one communicates and others investigate.

| Approach | You gain | You pay |
|---|---|---|
| Restart automatically | Fast recovery | The cause can hide for months |
| Keep a bad instance aside for study | Live evidence | Less capacity, and it may hold sensitive data |
| Rich tooling in images | Quick debugging | Larger images and more to exploit |
| Debug containers on demand | Small images | Needs permission and a working control plane |

## Interview questions

Answer each out loud before reading the outlines.

### Basic

1. A service will not start and logs nothing. What do you do?
   - Follow-up: it starts by hand but not under systemd.
2. How do you find which process is using a port?
   - Follow-up: nothing shows as listening, yet the bind fails.

### Intermediate

3. A process is hung. How do you find out what it is waiting for?
   - Follow-up: it is in state `D` and `kill -9` does nothing.
4. An application reports `Too many open files`. What now?
   - Follow-up: how do you tell a leak from a limit that is too low?
5. A program segfaults in production. How do you debug it?
   - Follow-up: no core file was produced. Why?

### Senior and staff

6. When would you not use `strace`?
   - Follow-up: what would you use instead?
7. A problem happens once a day for a few seconds. How do you catch it?
   - Follow-up: how do you avoid drowning in data?
8. How would you improve a team's ability to debug incidents?
   - Follow-up: how would you know it worked?

### Live troubleshooting

9. "Users report intermittent errors. All dashboards are green." Walk through your approach.

## Answer outlines

### 1. Silent start failure

Check the exit status, run it in the foreground with more logging, then `strace -f`. Under systemd compare user, working directory, environment, `PATH`, sandboxing and limits.

### 2. Port in use

`ss -lntp` or `lsof -nP -i`, with root to see other users. Also check other network namespaces, and whether the address or port is reserved or the program lacks the privilege, which gives a different error.

### 3. Hung process

State and `wchan`, `strace -p`, thread or goroutine dumps, then what the other end is doing. `D` state means an uninterruptible wait, so signals are not delivered until it ends. Find the stuck I/O, often storage or NFS.

### 4. Too many open files

Read the process's limit and count descriptors by type over time. Growth without extra load indicates a leak, often unclosed connections or files. A stable count close to the limit under peak load suggests raising it.

### 5. Segfault

Get the core dump and the matching binary and symbols, read the stack, inspect variables and correlate with releases and input. No core can mean a zero size limit, a collector elsewhere, no permission or space, or a program that changed privileges.

### 6. Avoiding strace

On latency-sensitive or very busy processes, or where data is sensitive. Use short, filtered eBPF tracing or `perf trace`, plus the application's own metrics and traces.

### 7. Once a day

Line up the time with scheduled jobs and metrics. Record continuously at low cost, and trigger a detailed capture when the condition appears, keeping a small rolling buffer.

### 8. Better debugging

Shared runbooks, consistent logs and traces with request IDs, tools available on hosts, practice exercises and blameless reviews. Measure time to detect, mitigate and resolve, and how often the same cause returns.

### 9. Green dashboards

Believe the users and question the dashboards. Get examples with times and request IDs. Look at percentiles and error rates by endpoint, region and instance, since averages hide a small bad share. Check what monitoring does not cover, such as the client network, the load balancer and retries. Then add the missing signal.

## Quick recall

- Define, mitigate, ask what changed, then investigate.
- Save evidence before restarting.
- Check errors, saturation and space in the first minute.
- `ps` state tells you where to look next.
- `strace` shows the calls, `lsof` shows what is open.
- A core dump needs a size limit, a destination and matching symbols.
- One change at a time.

Review these after 1, 3, 7, 21 and 60 days:

1. Name six of the first minute commands.
2. What does exit status 139 mean?
3. What is different about state `D`?
4. Which `strace` option follows child processes?
5. How do you find deleted files that are still open?
6. What decides whether a core dump is written?
7. What permission does attaching to a process need?
8. What did the core dump reveal in the Go compiler case?

## Wrapping up and further reading

Good troubleshooting looks calm because it has an order. Say what you are checking and why, let each result narrow the search, and be willing to drop a theory when the evidence does not fit. That is what interviewers want to hear and what colleagues want beside them at 3 a.m.

Further reading:

- [Netflix: Linux performance analysis in 60,000 milliseconds](https://netflixtechblog.com/linux-performance-analysis-in-60-000-milliseconds-accc10403c55)
- [strace(1) manual page](https://man7.org/linux/man-pages/man1/strace.1.html)
- [lsof(8) manual page](https://man7.org/linux/man-pages/man8/lsof.8.html)
- [proc(5) manual page](https://man7.org/linux/man-pages/man5/proc.5.html)
- [core(5) manual page](https://man7.org/linux/man-pages/man5/core.5.html)
- [Google SRE book: effective troubleshooting](https://sre.google/sre-book/effective-troubleshooting/)
- [Cloudflare: the Go arm64 compiler bug](https://blog.cloudflare.com/how-we-found-a-bug-in-gos-arm64-compiler/)
