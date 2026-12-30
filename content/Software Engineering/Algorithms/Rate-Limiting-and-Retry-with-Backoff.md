---
title: "Operations coding: rate limiters, retries and circuit breakers"
date: 2026-12-29
tags: algorithms, coding, reliability, python, interview
---

A dependency slows down. Your service retries each failed call three times, so the struggling dependency now receives several times the traffic and falls over completely. What should the client have done?

The short answer: retry only what is safe to retry, wait **longer each time with random jitter**, cap the total and stop calling for a while when most calls fail. On the receiving side, a **rate limiter** refuses what cannot be served.

## Why it matters

These are favourite coding questions for infrastructure roles, because a correct-looking version can make an outage worse.

This builds on [concurrency problems](Concurrency-Problems.md), which has a token bucket, and [reliable API clients](../../Programming/Patterns/Writing-Reliable-API-Clients.md). For the service design, see [the rate limiter](../System%20Design/Design-a-Rate-Limiter.md).

## The pieces involved

```mermaid
flowchart LR
    C["Caller"] --> B{"Circuit open?"}
    B -->|Yes| F["Fail fast"]
    B -->|No| S["Call"]
    S -->|retryable failure| W["Wait with backoff and jitter"] --> B
    S --> L["Server rate limiter"]
```

| Limiter | How | Trade-off |
|---|---|---|
| Fixed window | Count per minute | Allows double at the boundary |
| Sliding log | Keep each timestamp | Exact, more memory |
| Sliding counter | Weight the previous window | Small, approximate |
| Token bucket | Refill steadily, spend tokens | Allows controlled bursts |

## Worked problems

### 1. Sliding window log (medium)

At most `limit` requests in any `window` seconds, per key.

```python
import time
from collections import defaultdict, deque

class SlidingLog:
    def __init__(self, limit, window, clock=time.monotonic):
        self.limit, self.window, self.clock = limit, window, clock
        self.calls = defaultdict(deque)

    def allow(self, key):
        now, calls = self.clock(), self.calls[key]
        while calls and calls[0] <= now - self.window:
            calls.popleft()
        if len(calls) >= self.limit:
            return False
        calls.append(now)
        return True
```

Rejected requests are not recorded. Memory is up to `limit` timestamps per key, and idle keys must be expired in a real service.

### 2. Sliding window counter (medium)

```python
class SlidingCounter:
    def __init__(self, limit, window, clock=time.monotonic):
        self.limit, self.window, self.clock = limit, window, clock
        self.index, self.current, self.previous = 0, 0, 0

    def allow(self):
        now = self.clock()
        index = int(now // self.window)
        if index != self.index:
            self.previous = self.current if index == self.index + 1 else 0
            self.index, self.current = index, 0
        overlap = 1 - (now % self.window) / self.window
        if self.current + self.previous * overlap >= self.limit:
            return False
        self.current += 1
        return True
```

It assumes the previous window's requests were spread evenly, so it is approximate.

### 3. Retry with exponential backoff and jitter (medium)

```python
import random

class Retryable(Exception):
    def __init__(self, retry_after=None):
        self.retry_after = retry_after

def retry(call, attempts=4, base=0.1, cap=5.0, sleep=time.sleep, rand=random.uniform):
    for attempt in range(attempts):
        try:
            return call()
        except Retryable as error:
            if attempt == attempts - 1:
                raise
            delay = rand(0, min(cap, base * 2 ** attempt))
            if error.retry_after is not None:
                delay = max(delay, error.retry_after)
            sleep(delay)
```

This "full jitter" picks a random delay up to the exponential limit. Only `Retryable` errors are retried. It honours a server's request to wait; a real client would also give up if that exceeds its deadline.

### 4. Circuit breaker (medium)

```python
class CircuitOpen(Exception):
    pass

class Breaker:
    def __init__(self, threshold=3, cooldown=30, clock=time.monotonic):
        self.threshold, self.cooldown, self.clock = threshold, cooldown, clock
        self.failures, self.opened_at = 0, None

    def call(self, fn):
        if self.opened_at is not None and self.clock() - self.opened_at < self.cooldown:
            raise CircuitOpen
        try:
            result = fn()
        except Exception:
            self.failures += 1
            if self.failures >= self.threshold:
                self.opened_at = self.clock()
            raise
        self.failures, self.opened_at = 0, None
        return result
```

After the cooldown a call is let through as a trial. Success closes the circuit; failure opens it again. This version is for one thread; with many, guard it with a lock and allow only one trial.

## Rules for safe retries

- Retry timeouts, connection errors, `429` and `503`. Do not retry `400` or `403`.
- Writes must be **idempotent**, for example with an idempotency key.
- Retry at **one layer**. Three layers with three attempts each can make 27 calls.
- Set an overall deadline, and consider a **retry budget**, a small share of normal traffic.

## Common mistakes

### No jitter

Clients that failed together return together.

### Catching everything

Programming errors get retried too.

### Wall clock

Use a monotonic clock for intervals.

### Untestable time

Pass in `clock` and `sleep` so tests do not wait.

### Local limits on many servers

Ten servers each allowing 100 allow 1,000. Use a shared store or divide the limit.

## Hands-on lab

Goal: see what jitter does when many clients retry at once.

You need Python 3.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > storm.py <<'EOF'
import heapq, random

def simulate(jitter, clients=200, per_tick=10, cap=64):
    random.seed(1)
    due = [(0, i, 0) for i in range(clients)]
    used, calls, finished = {}, 0, 0
    arrivals = {}
    while due:
        tick, client, attempt = heapq.heappop(due)
        calls += 1
        arrivals[tick] = arrivals.get(tick, 0) + 1
        if used.get(tick, 0) < per_tick:
            used[tick] = used.get(tick, 0) + 1
            finished = max(finished, tick)
            continue
        limit = min(cap, 2 ** attempt)
        delay = random.randint(1, limit) if jitter else limit
        heapq.heappush(due, (tick + delay, client, attempt + 1))
    peak = max(n for t, n in arrivals.items() if t > 10)
    name = "with jitter" if jitter else "no jitter"
    print(f"{name:12} calls={calls:5}  biggest burst after tick 10={peak:4}  all done at tick {finished}")

simulate(False)
simulate(True)
EOF
python3 storm.py
```

Expected: without jitter the clients arrive in large synchronised waves, mostly refused, and finishing takes far longer. With jitter there are fewer calls, smaller bursts and an earlier finish.

### Break it

- Set `cap=4` and watch the load stay high.
- Give each client a limit of four attempts and count how many never succeed.
- Make the server's capacity 1 per tick and compare again.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Where it shows up

- Cloud SDKs include retries with backoff and jitter.
- API gateways apply token bucket limits and answer `429` with `Retry-After`.
- Service meshes offer retry budgets and outlier ejection.

## Practice list and interview questions

### Practice problems

1. Logger Rate Limiter (easy)
2. Design Hit Counter (medium)
3. Add a per-key token bucket with idle expiry.
4. Add an overall deadline to `retry`.
5. Make the breaker open on a failure ratio instead of a count.

### Interview questions

#### Basic

1. Why back off exponentially?
2. What does `429` mean?

#### Intermediate

3. Why add jitter?
4. Token bucket or sliding window?

#### Senior and staff

5. How do you limit requests across 50 servers?
6. How do retries cause cascading failure, and how do you stop it?

#### Live problem

7. "Wrap this flaky HTTP call so it is safe in production."

## Answer outlines

### 1. Backoff

Gives the dependency time to recover and lowers load.

### 2. 429

Too many requests; wait, honouring `Retry-After`.

### 3. Jitter

Spreads clients that failed together.

### 4. Choice

Buckets allow bursts up to capacity; sliding windows enforce a strict count over time.

### 5. Distributed

Atomic counters in a shared store with expiry, or local limits with a share each. Decide whether to allow or refuse when the store is down.

### 6. Cascade

Retries multiply load. One retrying layer, budgets, breakers, deadlines and load shedding.

### 7. Flaky call

Timeouts, classify errors, idempotency, capped backoff with jitter, deadline, breaker, logging and metrics, and tests with a fake clock.

## Quick recall

- Timeouts first.
- Backoff plus jitter.
- One retry layer.
- Idempotent writes.
- Fail fast when broken.

Review these after 1, 3, 7, 21 and 60 days:

1. Write full jitter in one line.
2. Why can a fixed window allow double?
3. Which errors should not be retried?
4. The three states of a breaker?
5. How many calls can three layers of three attempts make?

## Wrapping up and further reading

Ask of every retry: what happens if the other side is already overloaded? Good answers start there.

Further reading:

- [AWS Builders' Library: timeouts, retries and backoff with jitter](https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/)
- [Google SRE book: handling overload](https://sre.google/sre-book/handling-overload/)
- [Martin Fowler: circuit breaker](https://martinfowler.com/bliki/CircuitBreaker.html)
