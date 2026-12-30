---
title: "Processes, threads and signals: debugging a service that hangs or won't die"
date: 2026-12-29
---

# Processes, threads and signals: debugging a service that hangs or won't die

Your service stops responding but the CPU is nearly idle. Or every deployment drops a few requests and the old pods take 30 seconds to go away. "What is the difference between a process and a thread?" is also a common interview opener, and it sits underneath both problems.

The short answer: a process is a running program with its own memory, and a thread is a path of execution inside it. Once you know what is shared, what state a task is in and which signals it receives, you can narrow these problems down from the outside.

## The pieces involved

```mermaid
flowchart TB
    P["Parent process"] -- "fork" --> C["Child process<br/>own memory, copy-on-write"]
    subgraph C2["One process"]
        M["Shared memory and open files"]
        T1["Thread 1<br/>own stack and registers"] --- M
        T2["Thread 2<br/>own stack and registers"] --- M
    end
    K["Kernel"] -- "signals" --> C2
```

## What is shared and what isn't

If a process is a kitchen, its threads are cooks sharing the ingredients.

| | Processes | Threads in one process |
|---|---|---|
| Memory | Separate | Shared |
| Open files | Own descriptor table | Shared table |
| Stack and registers | Own | Own for each thread |
| A segfault | Ends that process | Ends the whole process |
| Communication | Pipes, sockets, shared memory | Shared variables, with locks |

Linux treats both as tasks created with `clone()`. The difference is how much they share. After `fork()`, parent and child share memory pages copy-on-write, so a page is copied only when one of them writes to it. The child gets its own descriptor table, but the entries still point to the same open files, including the file offset.

```bash
ps -eLf | head                                  # one line per thread
grep -E 'Threads|PPid' /proc/$$/status
```

Use thread pools for waiting on I/O and separate worker processes for isolation. In the standard CPython build, the GIL stops threads running Python code in parallel, so CPU-heavy work often uses processes.

## Zombies

A zombie has exited, but its parent hasn't collected its exit status. It uses almost no memory, but it holds a PID. You can't kill it, because it is already dead.

A long-lived service that runs helper commands should wait for them:

```python
# Risky: nothing waits for the child, so it can linger as a zombie
subprocess.Popen(["/usr/local/bin/export-report"])

# Better: wait, limit the runtime and check the result
subprocess.run(["/usr/local/bin/export-report"], check=True, timeout=300)
```

To find zombies:

```bash
ps -eo pid,ppid,stat,comm | awk '$3 ~ /^Z/'
```

## Process states and signals

| State | Meaning |
|---|---|
| `R` | Running or ready to run |
| `S` | Sleeping, can be interrupted |
| `D` | Uninterruptible sleep, usually waiting on I/O |
| `T` | Stopped |
| `Z` | Zombie |

A signal is a short message sent to a process. `SIGTERM` asks it to stop, so it can clean up. `SIGKILL` ends it and can't be caught. A process in `D` state may not act even on `SIGKILL` until the I/O wait ends.

```bash
ps -eo pid,stat,wchan:30,comm | awk '$2 ~ /^D/'   # tasks in D state
kill -l                                           # list signals
```

On Linux, tasks in `D` state count towards load average. That is how load can be high while CPU usage is low.

## Shutting down cleanly in a container

Your application is often PID 1 in its container. The kernel doesn't apply a signal's default action to PID 1, so without a handler, `SIGTERM` is ignored.

```dockerfile
# Risky: a shell may be PID 1 and not pass SIGTERM on
CMD python server.py

# Better: exec form, so Python receives the signal
CMD ["python", "server.py"]
```

Then handle it. This small server serves the current directory, so run it only somewhere harmless:

```python
import signal, threading
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler

server = ThreadingHTTPServer(("", 8080), SimpleHTTPRequestHandler)
server.daemon_threads = False   # let in-flight requests finish

def stop(signum, frame):
    # shutdown() would deadlock if called on the serving thread
    threading.Thread(target=server.shutdown).start()

signal.signal(signal.SIGTERM, stop)
server.serve_forever()
server.server_close()
```

When Kubernetes deletes a pod, it also removes it from the service endpoints. Those two things happen in parallel, so traffic can still arrive after shutdown has started:

```mermaid
sequenceDiagram
    participant K as Kubernetes
    participant L as Load balancer
    participant A as App in pod
    K->>L: remove pod from endpoints
    K->>A: SIGTERM (after any preStop hook)
    L-->>A: a few late requests
    A->>A: finish in-flight work
    A-->>K: exit
    K->>A: SIGKILL if the grace period runs out
```

The grace period is 30 seconds by default, and it includes the time spent in the `preStop` hook. A short `preStop` delay gives the load balancer time to stop sending traffic.

Exit code 137 means the process was ended by `SIGKILL`, which could be an out-of-memory kill or an expired grace period. 143 means it was ended by `SIGTERM`. To tell the two 137 cases apart, look for `OOMKilled` in the container's last state, and check events and the node's kernel log:

```bash
kubectl describe pod <pod-name>
```

## Race conditions and deadlocks

A race condition is when the result depends on which thread gets there first. A lock lets one thread at a time into the critical section.

```python
# Wrong: many threads see "expired" and all call the auth server
def get_token():
    if cache.expired():
        cache.token = fetch_token()
    return cache.token
```

```python
# Right: check and update under one lock
lock = threading.Lock()

def get_token():
    with lock:
        if cache.expired():
            cache.token = fetch_token()   # give this call a timeout
        return cache.token
```

Callers wait while one thread refreshes. The lock also works only within one process, so several pods can still refresh at once. If that matters, use a shared lock with an expiry, or have one component do the refreshing.

A deadlock is when threads wait on each other forever:

```
Thread 1: holds lock A, wants lock B
Thread 2: holds lock B, wants lock A
```

It needs four conditions together: exclusive access, holding while waiting, no forced release and a circular wait. The usual fix is to break the circle by always taking locks in the same order.

A related trap: `fork()` in a multithreaded program copies only the calling thread. A lock held by another thread stays locked in the child, with nobody there to release it.

## Break a process, then diagnose it

You need a Linux machine you can experiment on, Python 3 and `py-spy` (`pip install py-spy`, ideally in a virtual environment).

### A zombie

Save this as `zombie.py`:

```python
import os, subprocess, time

child = subprocess.Popen(["true"])
print("parent", os.getpid(), "child", child.pid, flush=True)
time.sleep(60)
```

Run it in one terminal. In another:

```bash
ps -o pid,ppid,stat,comm --ppid <parent-pid>
```

You should see the child in state `Z`. Before reading on, try to fix it yourself.

The fix is to add `child.wait()` before the sleep. The entry disappears while the parent is still running.

Now run the broken version again and kill the parent. The zombie is handed to PID 1 (or a closer "subreaper"), which should collect it. If it stays, whatever adopted it isn't reaping.

### A deadlock

Save this as `deadlock.py`:

```python
import os, threading, time

a, b = threading.Lock(), threading.Lock()

def work(first, second):
    with first:
        time.sleep(0.1)
        with second:
            pass

print("pid", os.getpid(), flush=True)
t1 = threading.Thread(target=work, args=(a, b))
t2 = threading.Thread(target=work, args=(b, a))
t1.start(); t2.start()
t1.join(); t2.join()
print("done")
```

It hangs. Look at it from another terminal:

```bash
top -H -p <pid>          # three threads, all near 0% CPU
py-spy dump --pid <pid>  # both workers stopped on the inner "with" line
```

`py-spy` may need `sudo`. Fix the lock order, then check it:

```bash
for i in $(seq 20); do timeout 5 python3 deadlock.py | tail -1; done | sort | uniq -c
```

You should see one line, `20 done`.

With the broken version, send `kill -TERM <pid>` and the shell that started it reports status 143. Run it again with `kill -KILL <pid>` and you get 137.

## Troubleshooting a hung or slow-to-stop service

```mermaid
flowchart TD
    A["Service is hung"] --> B{"Is CPU busy?"}
    B -- Yes --> C["top -H, then dump the busy thread's stack"]
    B -- No --> D{"Any task in D state?"}
    D -- Yes --> E["Check the disk or network filesystem"]
    D -- No --> F["Dump stacks: locks, pools, slow dependencies"]
```

```bash
top -H -p <pid>
py-spy dump --pid <pid>
strace -f -p <pid>           # system calls, to see where it blocks
```

Tracing tools can pause or slow a process, so try them outside production first.

| Symptom | Likely cause | What to check |
|---|---|---|
| Requests hang, CPU near zero | Deadlock or connection pool exhaustion | Thread stacks, pool usage |
| `Z` entries pile up | Parent not waiting on children | The parent PID and how it starts commands |
| Pod takes the full grace period to stop | `SIGTERM` not received, or work outlasts the period | What is PID 1, shutdown logs, request durations |
| Exit code 137 | Out-of-memory kill or expired grace period | Last state, events, node kernel log |
| High load, low CPU | Tasks in `D` state | `ps` output with `wchan`, storage health |

## When zombie reaping goes wrong

Cron worker pods had zombie processes, and an earlier fix hadn't worked. A change made orphaned processes get reaped, and an engineer confirmed it. While the change was in review, a CI test failed: a command expected exit code 0 and got -1, next to "reaped orphan pid" log lines. It reportedly failed only on certain PHP versions. A fix and a second pull request followed.

The root cause wasn't recorded, either for the zombies or for the test failure. One plausible explanation, which I haven't checked against the code, is that a general-purpose reaper collected a child before the code that started it called wait. That code would then lose the real exit status.

This is the pattern to be careful with:

```go
// Risky: collects any child, including ones exec.Cmd is waiting for
for {
    var status syscall.WaitStatus
    if _, err := syscall.Wait4(-1, &status, 0, nil); err != nil {
        time.Sleep(time.Second) // for example, no children yet
    }
}
```

A safer design is to let a small init be PID 1 and do the reaping, while your application waits only for the children it starts:

```dockerfile
ENTRYPOINT ["/usr/bin/tini", "--"]     # tini must be installed in the image
CMD ["/app/worker"]
```

## Try it as an interview question

"During every deployment, some requests fail and the old pods take exactly 30 seconds to terminate. How would you investigate?"

Exactly 30 seconds suggests the pods are being killed when the default grace period ends. Check that before assuming it:

1. Find out what PID 1 is in the container, and whether it logs anything when it gets `SIGTERM`.
2. If the signal never arrives, fix the entrypoint. If it arrives, look at what is still running: long requests, open keep-alive connections, background threads.
3. For failed requests, compare their timestamps with endpoint removal and shutdown.
4. Verify the fix with a rollout under load. Errors should stop and pods should exit well inside the grace period.

A longer grace period may hide the errors, but if the app never handles `SIGTERM`, you have only made deployments slower. To catch this before users do, run rollouts under load in a test environment and alert on containers ending with 137.

## Closing

When a process misbehaves, ask what state it is in, who its parent is and what happened to the last signal. Those three answers usually tell you where to look next.