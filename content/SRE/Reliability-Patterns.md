---
title: "Reliability patterns: bulkheads, load shedding and degradation"
date: 2026-12-29
tags: sre, reliability, resilience, interview
---

The recommendations service becomes slow. It is optional, yet the whole shop stops responding. How can one unimportant dependency take down everything, and how do you stop it?

The short answer: slow calls hold shared resources until none are left. Put **timeouts** on every call, give dependencies **separate limits** (bulkheads), stop calling what is failing (circuit breaker), **reject** excess work early and **degrade** to something simpler instead of failing.

## Why it matters

Cascading failure is a favourite senior topic. Interviewers want to hear how failures spread and which pattern stops each path.

This builds on [retries and circuit breakers in code](../Software%20Engineering/Algorithms/Rate-Limiting-and-Retry-with-Backoff.md) and [capacity](Capacity-Planning-and-Load-Testing.md).

## The pieces involved

```mermaid
flowchart LR
    U["Requests"] --> S["Shop service"]
    S -->|pool 1| C["Checkout database"]
    S -->|pool 2| R["Recommendations"]
    R -.->|slow| R
```

| Pattern | Stops |
|---|---|
| Timeout and deadline | Waiting for ever |
| Retry with backoff and budget | Brief faults, without multiplying load |
| Circuit breaker | Calling something that is down |
| Bulkhead | One dependency using all resources |
| Load shedding | Accepting more than can be served |
| Backpressure | Producers outrunning consumers |
| Graceful degradation | Total failure when a part fails |
| Redundancy | A single point of failure |

## How they work

- **Deadlines** pass down the chain, so inner calls do not work for a caller that has given up.
- **Bulkheads** are separate pools, queues or instances, per dependency or customer.
- **Load shedding** rejects early and cheaply, lowest priority first. A fast `503` is better than a slow timeout.
- **Degradation** serves cached or default content and hides optional features.
- **Health checks** should not fail a whole fleet because a shared dependency is down.

### Cascading failure

One instance dies, the others get more load, they slow, health checks fail and more are removed. Break it with headroom, shedding and careful health checks. Recovery may need traffic reduced and then raised gradually.

Every pattern adds behaviour that must be tested. A fallback that has never run may not work.

## Hands-on lab

Goal: let a slow optional dependency starve checkout, then isolate it.

You need Python 3.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > bulkhead.py <<'EOF'
import time
from concurrent.futures import ThreadPoolExecutor

def checkout():
    time.sleep(0.02)

def recommendations():
    time.sleep(1.0)

def run(isolated):
    shared = ThreadPoolExecutor(10)
    optional = ThreadPoolExecutor(3) if isolated else shared
    started, waits = time.perf_counter(), []
    for i in range(60):
        optional.submit(recommendations)
        sent = time.perf_counter()
        shared.submit(lambda sent=sent: (checkout(), waits.append(time.perf_counter() - sent)))
        time.sleep(0.02)
    shared.shutdown(wait=True)
    optional.shutdown(wait=False, cancel_futures=True)
    waits.sort()
    name = "separate pools" if isolated else "one shared pool"
    print(f"{name:16} checkout median {waits[len(waits) // 2] * 1000:6.0f} ms, worst {waits[-1] * 1000:6.0f} ms")

run(False)
run(True)
EOF
python3 bulkhead.py
```

Expected: with one pool, checkout takes seconds although its own work is 20 ms. With a separate small pool for recommendations, checkout stays near 20 to 30 ms. The recommendations are still slow, which is now only their problem.

### Break it

- Give recommendations a 50 ms timeout instead of a separate pool and compare.
- Reject a recommendation call when its pool is busy, rather than queueing it.
- Add three retries to the slow call and see the effect on the shared pool.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| All endpoints slow | Shared pool exhausted | Bulkheads and timeouts |
| Recovery fails after outage | Retry storm, cold caches | Shed, ramp traffic |
| Breaker flapping | Thresholds too tight | Longer window, trial limit |
| Fallback errors | Never exercised | Test it regularly |
| Fleet marked unhealthy | Deep health check | Check the instance, not dependencies |

## Production notes

- List each dependency and what happens without it.
- Set limits from measured behaviour.
- Emit metrics when a protection triggers.
- Inject failures to prove it works.

## Interview questions

### Basic

1. Why set timeouts?
2. What is a circuit breaker?

### Intermediate

3. What is a bulkhead?
4. Load shedding or autoscaling?

### Senior and staff

5. How do cascading failures happen and how do you stop one?
6. Design degradation for a shopping site under overload.

### Scenario

7. A dependency recovered but your service did not. Why?

## Answer outlines

### 1. Timeouts

To free resources and fail predictably.

### 2. Breaker

Stops calls after repeated failures and tests again later.

### 3. Bulkhead

Isolated resources so one failure cannot consume all.

### 4. Both

Shedding acts at once; scaling takes time and may not help if the limit is elsewhere.

### 5. Cascade

Load shifts to survivors. Shed, keep headroom, limit retries and recover gradually.

### 6. Degradation

Rank features, serve cached catalogue, disable recommendations and reviews, queue non urgent work and protect checkout.

### 7. No recovery

Queued and retried work keeps it overloaded, breakers or connections are stuck, or caches are cold. Drain queues, shed and ramp up.

## Quick recall

- Timeout everything.
- Separate the pools.
- Reject early.
- Degrade, do not collapse.
- Test the fallback.

Review these after 1, 3, 7, 21 and 60 days:

1. How did the slow dependency starve checkout?
2. What is a retry budget?
3. What should be shed first?
4. Why can deep health checks hurt?
5. How do you recover from a storm?

## Wrapping up and further reading

For every arrow in your architecture, say what happens when the other end is slow. Slow is often worse than down.

Further reading:

- [Google SRE book: addressing cascading failures](https://sre.google/sre-book/addressing-cascading-failures/)
- [AWS Builders' Library: load shedding](https://aws.amazon.com/builders-library/using-load-shedding-to-avoid-overload/)
- [Azure architecture: bulkhead pattern](https://learn.microsoft.com/en-us/azure/architecture/patterns/bulkhead)
- [AWS Builders' Library: avoiding fallback](https://aws.amazon.com/builders-library/avoiding-fallback-in-distributed-systems/)
