---
title: "Python concurrency: threads, processes and asyncio"
date: 2026-12-29
tags: python, concurrency, asyncio, interview
---

Your script checks 500 hosts, one after another, waiting three seconds for each dead one. It takes twenty minutes. Adding threads makes it take seconds. So you add threads to a slow calculation, and it gets no faster at all. Why?

The short answer is that it depends on what the program is doing. Waiting can overlap, using threads or `asyncio`. Computing in the standard Python interpreter is limited by a lock, so it usually needs several processes.

## Why it matters

Operations work is full of waiting: APIs, hosts, databases. Interviewers ask when to use each model, what the global interpreter lock does and how you would limit load. The bugs, such as races and stuck event loops, appear only sometimes, which makes them worth understanding before you meet them.

This builds on [Python for operations](Python-for-Operations.md) and [processes and threads](../../Linux/Process_And_Threads.md).

## The pieces involved

**Concurrency** means several tasks are in progress during the same period. **Parallelism** means several are executing at the same instant.

| Model | What it is | Who switches | Memory | Parallel Python code |
|---|---|---|---|---|
| Thread | A flow of execution in one process | The interpreter and operating system | Shared | Not with the GIL |
| Process | A separate program instance | The operating system | Separate | Yes |
| Coroutine | A function that can pause | Your code, at `await` | Shared | No |

```mermaid
flowchart TD
    A{"Mostly waiting or computing?"} -->|Computing| P["Processes"]
    A -->|Waiting| B{"Async libraries available?"}
    B -->|"Yes, and many tasks"| S["asyncio"]
    B -->|"No, or few tasks"| T["Threads"]
```

## The global interpreter lock

In the standard build of CPython, the usual Python interpreter, a **global interpreter lock** (GIL) lets only one thread run Python code at a time. It protects the interpreter's own data.

- A thread releases it while waiting for I/O or sleeping, so waiting overlaps well.
- Some libraries written in C release it during heavy work, so threads can help there.
- The interpreter can switch threads between steps, so the GIL does **not** make your code thread safe.

Since Python 3.13 there is also a **free-threaded** build with the GIL disabled, officially supported from 3.14. It is not the default build, some extension packages are not ready for it, and it makes correct locking matter even more. In an interview, say which build you mean.

## Threads

Use `concurrent.futures`, which manages the threads for you.

```python
from concurrent.futures import ThreadPoolExecutor, as_completed

def check_hosts(hosts, check, workers=20):
    results = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(check, host): host for host in hosts}
        for future in as_completed(futures):
            host = futures[future]
            try:
                results[host] = future.result()
            except OSError as error:
                results[host] = f"failed: {error}"
    return results
```

- An exception inside a task is raised when you call `result()`. If you never call it, the failure is silent.
- A running thread cannot be forcibly stopped. Give each blocking call its own timeout.
- The pool size caps how much load you put on the other side.

### Races and locks

A **race condition** is a result that depends on timing. Reading a value, changing it and writing it back is three steps, and another thread can act between them.

```python
import threading

lock = threading.Lock()
balance = 0

def deposit(amount):
    global balance
    with lock:
        balance = balance + amount
```

Keep the locked section small, but large enough to cover the whole check and change. Better still, avoid shared state: return results from tasks, or pass work through a `queue.Queue`, which is thread safe.

### Deadlock

Two threads each hold one lock and wait for the other's. Prevent it by taking locks in the same order everywhere, holding as few as possible and using timeouts where you can recover.

## Processes

Each process has its own interpreter and its own GIL, so they can use several cores.

```python
from concurrent.futures import ProcessPoolExecutor

def square(number):
    return number * number

if __name__ == "__main__":
    with ProcessPoolExecutor() as pool:
        print(list(pool.map(square, range(10), chunksize=5)))
```

The costs:

- Arguments and results are copied between processes with `pickle`. Lambdas and open connections cannot be sent.
- Starting processes is slow, and each uses its own memory.
- Tiny tasks can spend longer being sent than computed. Send them in chunks.

### How processes start

| Method | How | Default on |
|---|---|---|
| spawn | A fresh interpreter | Windows and macOS |
| forkserver | A small server process forks workers | Linux and similar, from Python 3.14 |
| fork | A copy of the parent | Linux before 3.14 |

With spawn and forkserver, the child imports your module, so the `if __name__ == "__main__":` guard is required. `fork` copies only the calling thread, so a lock held by another thread can stay locked forever in the child.

## asyncio

`asyncio` runs many coroutines on one thread. An **event loop** runs one until it reaches an `await` that has to wait, then runs another.

```python
import asyncio

async def fetch(name, delay):
    await asyncio.sleep(delay)
    return name

async def main():
    async with asyncio.TaskGroup() as group:
        first = group.create_task(fetch("a", 0.1))
        second = group.create_task(fetch("b", 0.1))
    return [first.result(), second.result()]

print(asyncio.run(main()))
```

Both finish in about 0.1 seconds. Calling `fetch(...)` alone only creates a coroutine; nothing runs until it is awaited or made into a task.

| Tool | Behaviour |
|---|---|
| `TaskGroup` (3.11+) | If one task fails, the others are cancelled and the errors are raised together |
| `gather` | The first error is raised, and the other tasks keep running |
| `gather(..., return_exceptions=True)` | Every result or exception is returned |
| `asyncio.timeout` (3.11+) | Cancels the work when time runs out |
| `asyncio.Semaphore` | Limits how many run at once |

If you use `create_task` on its own, keep a reference to the task. The loop holds only a weak one.

### Bounded concurrency with timeouts

```python
import asyncio

async def check_all(hosts, check, limit=50, timeout=2):
    semaphore = asyncio.Semaphore(limit)
    results = {}

    async def one(host):
        async with semaphore:
            try:
                async with asyncio.timeout(timeout):
                    results[host] = await check(host)
            except TimeoutError:
                results[host] = "timeout"
            except OSError as error:
                results[host] = f"failed: {error}"

    async with asyncio.TaskGroup() as group:
        for host in hosts:
            group.create_task(one(host))
    return results
```

The timeout starts after a slot is free, so waiting in line does not count. `TimeoutError` is a kind of `OSError`, so catch it first. For millions of items, use a fixed number of workers reading a bounded queue instead of creating every task at once.

### Never block the loop

One blocking call stops **every** task: `time.sleep`, an ordinary HTTP client or a long calculation.

- Use an async library.
- For blocking calls, use `await asyncio.to_thread(function, argument)`.
- For heavy computing, send it to a process pool.
- Run with `asyncio.run(main(), debug=True)` to log steps that take too long.

### Cancellation

Cancelling a task raises `CancelledError` at its current `await`, and a timeout is a cancellation underneath. The code may be halfway through something.

- Release resources with `async with` or `finally`.
- Do not swallow `CancelledError`. Clean up and let it continue.
- If a connection has sent a request and not read the reply, it is no longer safe to reuse. Close it.

## Limits and backpressure

Unlimited concurrency moves the problem elsewhere: the other service fails, you run out of file descriptors or memory grows.

A useful estimate, **Little's law**: average requests in flight equals request rate times average duration. At 200 requests a second, each taking 0.25 seconds, about 50 are in flight. A limit far below that caps your throughput, and far above it just adds queues.

Use a bounded pool or semaphore, bounded queues, timeouts and retries with backoff.

## Common mistakes

### Threads for heavy computing

In a standard build they take turns, and can be slower than a simple loop.

### Assuming the GIL makes code safe

It does not protect a sequence of steps.

### Forgetting to `await`

The coroutine never runs, and Python warns that it was never awaited.

### A blocking library inside async code

Everything stalls while it waits.

### Unlimited `gather` over thousands of items

Add a limit.

### Sharing one client or connection without checking

Read whether it is safe across threads, tasks or forked processes.

## Hands-on lab

Goal: measure each model, lose updates, freeze an event loop and leak one user's data to another.

You need Python 3.11 or later and at least 2 CPU cores.

```bash
LAB=$(mktemp -d)
cd "$LAB"
```

### Step 1: computing

```bash
cat > cpu.py <<'EOF'
import sys
import time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor

def count_primes(limit):
    total = 0
    for n in range(2, limit):
        if all(n % d for d in range(2, int(n ** 0.5) + 1)):
            total += 1
    return total

def timed(label, run):
    start = time.perf_counter()
    result = run()
    print(f"{label:<11} {time.perf_counter() - start:.2f} s")
    return result

if __name__ == "__main__":
    print("GIL enabled:", getattr(sys, "_is_gil_enabled", lambda: True)())
    jobs = [150_000] * 4
    expected = timed("one by one", lambda: [count_primes(j) for j in jobs])
    for label, pool_type in (("threads", ThreadPoolExecutor), ("processes", ProcessPoolExecutor)):
        with pool_type(max_workers=4) as pool:
            assert timed(label, lambda: list(pool.map(count_primes, jobs))) == expected
EOF
python3 cpu.py
```

One run on a 10 core laptop printed:

```text
GIL enabled: True
one by one  0.44 s
threads     0.44 s
processes   0.18 s
```

Threads gave no speed-up. Processes were about 2.5 times faster with four workers, and not four times, because starting and feeding them costs time.

### Step 2: waiting

```bash
cat > waiting.py <<'EOF'
import asyncio
import time
from concurrent.futures import ThreadPoolExecutor

JOBS, DELAY = 100, 0.05

def blocking(_):
    time.sleep(DELAY)

def threads(workers):
    with ThreadPoolExecutor(workers) as pool:
        list(pool.map(blocking, range(JOBS)))

async def tasks():
    await asyncio.gather(*(asyncio.sleep(DELAY) for _ in range(JOBS)))

for label, run in (
    ("one by one", lambda: [blocking(i) for i in range(JOBS)]),
    ("10 threads", lambda: threads(10)),
    ("100 threads", lambda: threads(100)),
    ("asyncio", lambda: asyncio.run(tasks())),
):
    start = time.perf_counter()
    run()
    print(f"{label:<12} {time.perf_counter() - start:.2f} s")
EOF
python3 waiting.py
```

Expected: about 5 seconds, then about 0.5, then close to 0.05 for the last two.

### Step 3: lost updates

```bash
cat > race.py <<'EOF'
import threading
import time
from contextlib import nullcontext

def run(guard):
    balance = 0

    def deposit():
        nonlocal balance
        for _ in range(1000):
            with guard:
                current = balance
                time.sleep(0)  # let another thread run here
                balance = current + 1

    threads = [threading.Thread(target=deposit) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return balance

print("without a lock:", run(nullcontext()), "of 4000")
print("with a lock:   ", run(threading.Lock()), "of 4000")
EOF
python3 race.py
```

Expected: far less than 4000 without the lock, and exactly 4000 with it. The `sleep(0)` widens the gap so that the race shows every time.

### Step 4: a frozen event loop

```bash
cat > freeze.py <<'EOF'
import asyncio
import time

async def heartbeat(gaps):
    last = time.perf_counter()
    while True:
        await asyncio.sleep(0.05)
        now = time.perf_counter()
        gaps.append(now - last)
        last = now

async def measure(label, work):
    gaps = []
    beat = asyncio.create_task(heartbeat(gaps))
    await asyncio.sleep(0.1)
    await work()
    await asyncio.sleep(0.1)
    beat.cancel()
    print(f"{label}: longest gap between heartbeats {max(gaps):.2f} s")

async def blocking():
    time.sleep(1)

async def offloaded():
    await asyncio.to_thread(time.sleep, 1)

async def main():
    await measure("time.sleep", blocking)
    await measure("to_thread ", offloaded)

asyncio.run(main())
EOF
python3 freeze.py
```

Expected: a gap of about 1 second when blocking, and about 0.05 when the work runs in a thread.

### Step 5: the wrong user's data

```bash
cat > leak.py <<'EOF'
import asyncio

class Connection:
    """Replies come back in the order in which requests were sent."""

    def __init__(self):
        self.replies = asyncio.Queue()

    async def get(self, user):
        reply = f"private data of {user}"
        asyncio.get_running_loop().call_later(0.1, self.replies.put_nowait, reply)
        return await self.replies.get()

class Reusing:
    def __init__(self):
        self.connection = Connection()

    async def get(self, user):
        return await self.connection.get(user)

class Discarding(Reusing):
    async def get(self, user):
        try:
            return await self.connection.get(user)
        except BaseException:
            self.connection = Connection()  # its state is unknown
            raise

async def demo(client):
    try:
        async with asyncio.timeout(0.05):
            await client.get("alice")
    except TimeoutError:
        pass
    await asyncio.sleep(0.2)
    print(f"{type(client).__name__:<10} bob received: {await client.get('bob')}")

async def main():
    await demo(Reusing())
    await demo(Discarding())

asyncio.run(main())
EOF
python3 leak.py
```

Expected: with the reused connection, Bob receives Alice's data. Discarding it after the cancelled request fixes this. This miniature handles one request at a time.

### Break it

- Remove the `if __name__` guard from `cpu.py` and run it. Explain the result on your system.
- Write two functions that take two locks in opposite orders, and make them deadlock.
- Use `check_all` with `limit=1` and then `limit=100` on 100 fake hosts, and compare the times.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## A real incident: ChatGPT, March 2023

OpenAI [explained](https://openai.com/index/march-20-chatgpt-outage/) that a bug in the `redis-py` library's `asyncio` client let some users see other users' chat titles, and may have exposed payment details of some subscribers.

- The server kept a shared pool of Redis connections.
- If a request was cancelled after being sent but before its reply was read, the connection was left with that reply waiting.
- The next, unrelated request on the connection could receive it.
- Often this caused an error. When the data happened to have the expected type, it looked valid.
- A server change on 20 March caused a spike in cancellations.

The library was fixed, and OpenAI added checks that cached data belongs to the requesting user.

The lessons: cancellation is a code path to test, a half used connection must not return to the pool and private data deserves a check at the point of use.

## Troubleshooting

| Symptom | Likely cause | What to do |
|---|---|---|
| Threads give no speed-up | CPU work under the GIL | Profile, then use processes |
| Occasional wrong totals | Race | Lock the whole read and write, or remove sharing |
| Program hangs | Deadlock, or a call with no timeout | Dump the stacks, for example with `py-spy dump` |
| All async requests slow together | Blocked event loop | Debug mode and look for blocking calls |
| "Task was destroyed but it is pending" | Task not awaited or reference lost | Use a `TaskGroup` |
| "An attempt has been made to start a new process" | Missing main guard | Add it |
| `PicklingError` | Sending something unpicklable | Send plain data and create resources in the worker |
| "Too many open files" | Unbounded connections | Add a limit and close connections |

## At scale

- Web servers usually combine models: several worker processes, each with threads or an event loop.
- In containers, check how many CPUs you are really allowed, since a default pool size may assume more. See [namespaces and cgroups](../../Linux/Namespaces-and-Cgroups-How-Containers-Work.md).
- Each process needs its own connections, so total connections are processes times pool size. This can exhaust a database.
- Watch event loop delay, queue depth and pool saturation, not only CPU.
- Beyond one machine, use a queue and separate workers, with idempotent tasks.

## Interview questions

Answer each aloud before reading the outlines.

### Core

1. Concurrency and parallelism: what is the difference?
2. What is the GIL?
3. When would you use threads, processes or `asyncio`?

### Deeper

4. Does the GIL prevent race conditions?
5. What happens if you call `time.sleep` inside a coroutine?
6. Why does a multiprocessing script need a main guard?

### Senior and staff

7. An async service has rare responses containing another user's data. How do you investigate?
8. How do you choose a concurrency limit?

### Live

9. "Check 10,000 URLs as fast as is reasonable."

## Answer outlines

### 1. Concurrency and parallelism

Overlapping progress against simultaneous execution. One core can be concurrent but not parallel.

### 2. GIL

A lock in the standard CPython build allowing one thread to run Python code at a time, released during blocking waits. Mention the free-threaded build.

### 3. Choosing

Computing: processes. Waiting with blocking libraries: threads. Very many waits with async libraries: `asyncio`. Say you would measure.

### 4. Races

No. A switch can happen between reading and writing. Use locks or avoid sharing.

### 5. Blocking a coroutine

The whole loop stops, including timeouts and health checks. Use `asyncio.sleep`, `to_thread` or a process.

### 6. Main guard

With spawn or forkserver, workers import the module. Without the guard they would run the startup code again.

### 7. Wrong data

Treat it as a security incident: contain it first. Then look for shared state across requests: pooled connections, globals, caches keyed too broadly. Check cancellations and timeouts, reproduce by cancelling at each await, fix and add a check that data matches the requester.

### 8. Limit

Start from the other side's capacity and Little's law, load test, watch latency and errors and make it configurable. Consider the total across all instances.

### 9. Many URLs

Ask about rate limits, timeouts and what to record. Use `asyncio` with an async HTTP client, a fixed limit, timeouts, limited retries with backoff, collected failures and progress. Protect each target host, not only the total.

## Quick recall

- Waiting overlaps; computing needs cores.
- The GIL is not thread safety.
- Lock the whole check and change.
- Main guard for processes.
- Never block the event loop.
- Cancellation can leave things half done.
- Always set a limit and a timeout.

Review these after 1, 3, 7, 21 and 60 days:

1. When does a thread release the GIL?
2. How does a `TaskGroup` differ from `gather`?
3. What is the default start method on your system?
4. Write a bounded `asyncio` checker from memory.
5. State Little's law.
6. What went wrong in the ChatGPT incident?

## Wrapping up and further reading

Ask first what the program waits for and what it computes, then pick the model, then set a limit. Run steps 3 to 5 of the lab: seeing each failure once makes it far easier to recognise later.

Further reading:

- [Python: concurrent execution](https://docs.python.org/3/library/concurrency.html)
- [Python: asyncio tasks](https://docs.python.org/3/library/asyncio-task.html)
- [Python: developing with asyncio](https://docs.python.org/3/library/asyncio-dev.html)
- [Python: multiprocessing start methods](https://docs.python.org/3/library/multiprocessing.html#contexts-and-start-methods)
- [Python: free threading](https://docs.python.org/3/howto/free-threading-python.html)
- [PEP 779: supported status for free-threaded Python](https://peps.python.org/pep-0779/)
- [OpenAI: March 20 ChatGPT outage](https://openai.com/index/march-20-chatgpt-outage/)
