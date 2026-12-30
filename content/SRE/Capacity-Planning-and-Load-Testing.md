---
title: "Capacity planning and load testing"
date: 2026-12-29
tags: sre, capacity, performance, load-testing, interview
---

A sale starts on Friday and traffic is expected to triple. The servers run at 35% CPU today, so someone says three times that is about 100% and will just fit. Why is that a dangerous answer?

The short answer: find what limits the system by **load testing**, know that **latency rises sharply** as any resource nears full use, forecast demand and keep **headroom** for peaks and failures.

## Why it matters

Interviewers ask how many servers you need and how you know. They want a method, stated assumptions and awareness of what breaks first.

This builds on [estimation](../Software%20Engineering/System%20Design/Back-of-the-Envelope-Estimation.md) and [autoscaling](../Kubernetes/Scaling/Autoscaling-Pods-Nodes-and-Events.md).

## The pieces involved

```mermaid
flowchart LR
    D["Demand forecast"] --> P["Plan"]
    T["Load test: capacity per unit"] --> P
    H["Headroom and failure margin"] --> P
    P --> M["Monitor and revise"]
```

### Little's law

`concurrency = arrival rate × time in system`

At 200 requests a second taking 50 ms each, about 10 are in progress. If latency rises to 500 ms, you need 100 threads or connections, and a pool of 20 will queue.

### The knee

Queueing delay grows slowly at first and very quickly near saturation. Running at 90% leaves no room for bursts.

### Sizing

```text
units = peak demand / capacity per unit at acceptable latency
then add spare for failure (for example one zone) and growth
```

Three zones that must survive losing one need each pair to carry the full peak.

## Load testing

| Test | Question |
|---|---|
| Load | Does it meet targets at expected peak? |
| Stress | Where and how does it break? |
| Soak | Does it degrade over hours (leaks)? |
| Spike | Can it absorb a sudden jump? |

- Use realistic request mix and data.
- Generate load at a **fixed arrival rate**. A tool that waits for each reply before sending the next slows down when the system does and hides the problem (**coordinated omission**).
- Watch every dependency, not just the service.
- Test in an environment like production, and get permission for anything shared.

## Forecasting

Use history, seasonality and planned events. Give a range, and revisit. Remember lead times, quotas and limits that do not scale, such as a single database writer.

## Hands-on lab

Goal: find the knee of a small system.

You need Python 3. Eight workers each take about 40 ms per job, so capacity is a little under 200 a second.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > load.py <<'EOF'
import time
from concurrent.futures import ThreadPoolExecutor

WORKERS, SERVICE = 8, 0.04

def run(rate, seconds=4):
    latencies = []
    with ThreadPoolExecutor(WORKERS) as pool:
        start = time.perf_counter()
        for i in range(rate * seconds):
            due = start + i / rate
            time.sleep(max(0, due - time.perf_counter()))
            def job(due=due):
                time.sleep(SERVICE)
                latencies.append(time.perf_counter() - due)
            pool.submit(job)
    latencies.sort()
    p = lambda q: latencies[int(q * (len(latencies) - 1))] * 1000
    print(f"{rate:4}/s  ({rate * SERVICE / WORKERS:4.0%} busy)  p50={p(.5):6.0f} ms  p99={p(.99):6.0f} ms")

for rate in (50, 120, 170, 240):
    run(rate)
EOF
python3 load.py
```

Expected: at low rates latency stays around 40 to 60 ms. As the rate approaches capacity, delays grow, and beyond it latency climbs into seconds because the queue never drains. Exact figures depend on your machine.

### Break it

- Run the last rate for 12 seconds and watch latency keep rising.
- Measure latency from when the job starts instead of when it was due, and see the problem disappear from the report.
- Limit the queue length and reject extra work, then compare p99.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Troubleshooting

| Symptom | Likely cause | Check |
|---|---|---|
| Capacity far below estimate | A shared bottleneck | Database, locks, connection pools |
| Adding servers does not help | Limit is elsewhere | Where time is spent |
| Latency grows during a soak | Leak or growing data | Memory, file handles, table size |
| Test looks fine, production fails | Unrealistic data or mix | Compare traffic shapes |

## Production notes

- Alert on saturation before errors.
- Load shed when beyond capacity.
- Review quotas before events.
- Keep a record of tested limits per service.

## Interview questions

### Basic

1. What is headroom?
2. Load test or stress test?

### Intermediate

3. Explain Little's law.
4. Why does latency rise before 100% use?

### Senior and staff

5. Plan capacity for a tenfold traffic event.
6. How would you make capacity planning routine across teams?

### Scenario

7. CPU is at 40% but requests time out. Why?

## Answer outlines

### 1. Headroom

Spare capacity for bursts, failures and growth.

### 2. Tests

Expected load against finding the breaking point.

### 3. Little

Items in the system equal arrival rate times time spent.

### 4. Queues

Arrivals are uneven, so work waits even with spare average capacity.

### 5. Tenfold

Forecast by endpoint, test limits, find bottlenecks, scale and cache ahead, plan degradation, check quotas, rehearse and staff the event.

### 6. Routine

Per service capacity figures, automated load tests, dashboards of headroom and a review cycle.

### 7. 40%

Another limit: connections, threads, a lock, a single core, throttling or a slow dependency.

## Quick recall

- Concurrency = rate × time.
- Latency bends near saturation.
- Fixed arrival rate.
- Size for failure.
- Find the first bottleneck.

Review these after 1, 3, 7, 21 and 60 days:

1. Concurrency at 500/s and 20 ms?
2. Four test types?
3. What is coordinated omission?
4. Units needed to survive a zone loss?
5. What does a full queue tell you?

## Wrapping up and further reading

Do not guess capacity from average CPU. Measure the limit and plan from it.

Further reading:

- [Google SRE book: software engineering and capacity planning](https://sre.google/sre-book/software-engineering-in-sre/)
- [Google SRE book: handling overload](https://sre.google/sre-book/handling-overload/)
- [Grafana k6: load test types](https://grafana.com/load-testing/types-of-load-testing/)
- [AWS Builders' Library: load shedding](https://aws.amazon.com/builders-library/using-load-shedding-to-avoid-overload/)
