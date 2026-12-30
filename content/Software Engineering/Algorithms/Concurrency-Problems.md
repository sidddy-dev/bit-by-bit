---
title: "Concurrency coding problems"
date: 2026-12-29
tags: algorithms, coding, concurrency, threads, interview
---

Two threads each add one to a counter that reads 5. You expect 7 and get 6. The code passed every test, and fails once a week in production. How do you write code that is correct whatever order the threads run in?

The short answer: protect shared state with a lock, make threads **wait for a condition** instead of polling, and take multiple locks in one agreed order. Then state the invariant that stays true every time the lock is released.

## Why it matters

Infrastructure interviews often ask for a bounded queue, a thread-safe cache or a rate limiter. The interviewer looks for races, deadlocks and clean shutdown.

This builds on [processes and threads](../../Linux/Process_And_Threads.md) and [Python concurrency](../../Programming/Python/Python-Concurrency-Threads-Processes-and-Asyncio.md).

## The pieces involved

| Tool | What it does | Typical use |
|---|---|---|
| Lock | One thread at a time | Protect shared data |
| Condition | Wait until something is true | Bounded queue |
| Semaphore | A limited number of permits | Cap parallel calls |
| Event | A one-way signal | Stop or start |
| `queue.Queue` | A ready-made thread-safe queue | Producer and consumer |

```mermaid
flowchart LR
    P["Producers"] -->|"put: wait while full"| Q["Bounded queue"]
    Q -->|"get: wait while empty"| C["Consumers"]
```

A **race** is when the result depends on timing. A **deadlock** is when threads wait for each other for ever.

Do not rely on Python's global interpreter lock to make your code correct. It does not make a read followed by a write into one step, and newer Python versions can run without it.

## Worked problems

### 1. Bounded blocking queue (medium)

`put` waits when full, `get` waits when empty, and `close` lets everyone finish.

```python
import threading
from collections import deque

class Closed(Exception):
    pass

class BoundedQueue:
    def __init__(self, size):
        self.items, self.size, self.closed = deque(), size, False
        lock = threading.Lock()
        self.not_full = threading.Condition(lock)
        self.not_empty = threading.Condition(lock)

    def put(self, item):
        with self.not_full:
            while len(self.items) >= self.size and not self.closed:
                self.not_full.wait()
            if self.closed:
                raise Closed
            self.items.append(item)
            self.not_empty.notify()

    def get(self):
        with self.not_empty:
            while not self.items and not self.closed:
                self.not_empty.wait()
            if not self.items:
                raise Closed
            item = self.items.popleft()
            self.not_full.notify()
            return item

    def close(self):
        with self.not_empty:
            self.closed = True
            self.not_empty.notify_all()
            self.not_full.notify_all()
```

Use `while`, not `if`: after waking, another thread may already have taken the item. Both conditions share one lock.

### 2. Run steps in order (easy)

Three threads must run first, second, third.

```python
class InOrder:
    def __init__(self):
        self.after_first = threading.Event()
        self.after_second = threading.Event()

    def first(self, work):
        work()
        self.after_first.set()

    def second(self, work):
        self.after_first.wait()
        work()
        self.after_second.set()

    def third(self, work):
        self.after_second.wait()
        work()
```

### 3. Thread-safe LRU cache (medium)

```python
from collections import OrderedDict

class LRUCache:
    def __init__(self, size):
        self.data, self.size = OrderedDict(), size
        self.lock = threading.Lock()

    def get(self, key):
        with self.lock:
            if key not in self.data:
                return None
            self.data.move_to_end(key)
            return self.data[key]

    def put(self, key, value):
        with self.lock:
            self.data[key] = value
            self.data.move_to_end(key)
            if len(self.data) > self.size:
                self.data.popitem(last=False)
```

`get` also needs the lock, because it reorders entries. Sharding the keys over several locks reduces contention.

### 4. Token bucket rate limiter (medium)

```python
import time

class TokenBucket:
    def __init__(self, rate, capacity, clock=time.monotonic):
        self.rate, self.capacity, self.clock = rate, capacity, clock
        self.tokens, self.last = capacity, clock()
        self.lock = threading.Lock()

    def allow(self):
        with self.lock:
            now = self.clock()
            self.tokens = min(self.capacity, self.tokens + (now - self.last) * self.rate)
            self.last = now
            if self.tokens < 1:
                return False
            self.tokens -= 1
            return True
```

A monotonic clock does not jump when the wall clock is corrected. Passing the clock in makes it testable without sleeping.

### 5. Transfer between accounts (medium)

```python
class Account:
    def __init__(self, number, balance):
        self.number, self.balance = number, balance
        self.lock = threading.Lock()

def transfer(source, target, amount):
    if source is target:
        return
    first, second = sorted((source, target), key=lambda a: a.number)
    with first.lock, second.lock:
        if source.balance < amount:
            raise ValueError("insufficient funds")
        source.balance -= amount
        target.balance += amount
```

Locking "source then target" deadlocks when two threads transfer in opposite directions. A fixed order removes the cycle.

## Deadlock

All four must hold: exclusive use, holding one while waiting for another, no forced release and a circular wait. Break any one. Ordering locks breaks the circle; a timeout lets a thread give up and release.

## Common mistakes

### `if` around `wait`

Always recheck in a loop.

### Holding a lock during slow calls

Never call the network while holding a lock that others need.

### Check, then act

`if key not in cache: cache[key] = load()` is two steps. Hold the lock across both, or keep a per-key lock.

### Forgetting shutdown

Threads waiting on an empty queue never exit without a close signal.

### Testing by running once

Races are rare. Run many times and reason about invariants.

## Hands-on lab

Goal: see a lost update and a deadlock, then fix both.

You need Python 3.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > races.py <<'EOF'
import threading, time

def count(use_lock):
    total, lock = [0], threading.Lock()

    def add():
        current = total[0]
        time.sleep(0.001)      # widen the gap between read and write
        total[0] = current + 1

    def work():
        if use_lock:
            with lock:
                add()
        else:
            add()

    threads = [threading.Thread(target=work) for _ in range(100)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return total[0]

print("without a lock:", count(False), "of 100")
print("with a lock:   ", count(True), "of 100")

def opposite(ordered):
    a, b = threading.Lock(), threading.Lock()
    failed = []

    def move(first, second):
        if ordered:
            first, second = sorted((first, second), key=id)
        with first:
            time.sleep(0.05)
            if second.acquire(timeout=0.5):
                second.release()
            else:
                failed.append(1)

    threads = [threading.Thread(target=move, args=pair) for pair in ((a, b), (b, a))]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return "a thread timed out waiting" if failed else "both finished"

print("opposite order:", opposite(False))
print("fixed order:   ", opposite(True))
EOF
python3 races.py
```

Expected: without the lock the total is far below 100; with it, exactly 100. Taking locks in opposite orders makes a thread time out, which without the timeout would be a permanent deadlock. A fixed order lets both finish.

### Break it

- Change `while` to `if` in `get`, run several consumers and find the failure.
- Replace `notify_all` in `close` with `notify`.
- Use `time.time` in the bucket and think through a clock correction.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Where it shows up

- Worker pools and connection pools are bounded queues.
- Databases detect deadlocks and abort one transaction.
- API gateways use token buckets to limit rates.
- Across machines, a local lock is not enough; see [the distributed cache design](../System%20Design/Design-a-Distributed-Cache.md).

## Practice list and interview questions

### Practice problems

1. Print in Order (easy)
2. Print FooBar Alternately (medium)
3. Design Bounded Blocking Queue (medium)
4. The Dining Philosophers (medium)
5. Building H2O (medium)
6. Web Crawler Multithreaded (medium)

### Interview questions

#### Basic

1. What is a race condition?
2. Lock or semaphore?

#### Intermediate

3. Why wait in a loop?
4. What causes deadlock?

#### Senior and staff

5. How would you reduce contention on a hot lock?
6. How do you find a race that happens rarely?

#### Live problem

7. "Implement a job runner that allows at most five jobs at once and can be shut down."

## Answer outlines

### 1. Race

Outcome depends on the order of unsynchronised accesses.

### 2. Lock or semaphore

A lock admits one holder; a semaphore admits up to a set number.

### 3. Loop

The condition may be false again by the time the thread runs, and wake-ups can be spurious.

### 4. Deadlock

The four conditions; breaking any one prevents it.

### 5. Contention

Shorten the critical section, shard the data, avoid sharing or use per-thread results merged later.

### 6. Rare races

Read for shared state, use race detectors such as ThreadSanitizer or Go's `-race`, stress test and add assertions on invariants.

### 7. Job runner

A thread pool of five with a bounded queue, a stop signal, draining or cancelling on shutdown and error handling that does not kill workers silently.

## Quick recall

- Guard shared state.
- `while` around `wait`.
- One lock order.
- No slow calls inside locks.
- Plan shutdown.

Review these after 1, 3, 7, 21 and 60 days:

1. Write the bounded queue.
2. Name the four deadlock conditions.
3. Why does `get` on an LRU cache need the lock?
4. Why a monotonic clock?
5. What is check-then-act?

## Wrapping up and further reading

For every shared variable, be able to say which lock protects it. If you cannot, you have found the bug.

Further reading:

- [Python: threading](https://docs.python.org/3/library/threading.html)
- [Python: queue](https://docs.python.org/3/library/queue.html)
- [Go: data race detector](https://go.dev/doc/articles/race_detector)
