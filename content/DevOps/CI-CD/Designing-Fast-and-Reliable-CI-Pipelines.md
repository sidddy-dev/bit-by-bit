---
title: "Designing fast and reliable CI pipelines"
date: 2026-12-29
tags: ci, devops, testing, interview
---

The pipeline takes 50 minutes and fails one run in three for no real reason. People press "retry" without reading, and batch their changes to avoid waiting. How do you make it something they trust?

The short answer: give **fast feedback first**, run independent work in **parallel**, **cache** by the content of inputs, build an artifact **once** and treat **flaky tests** as bugs with owners.

## Why it matters

A slow or unreliable pipeline slows every engineer. Interviewers ask how you would speed one up and keep it honest.

For the system that runs pipelines, see [designing a CI system](../../Software%20Engineering/System%20Design/Design-a-CI-System.md).

## The pieces involved

```mermaid
flowchart LR
    L["Lint and unit tests"] --> B["Build once"]
    B --> I["Integration tests, in parallel"]
    B --> S["Security scans"]
    I --> P["Publish artifact"]
    S --> P
```

| Goal | Practice |
|---|---|
| Fail fast | Cheapest, most likely to fail first |
| Parallel | Split independent jobs and test shards |
| Cache | Dependencies and build outputs |
| Reproducible | Pinned versions, clean environments |
| Trustworthy | No ignored failures |

## Speed

Find the **critical path**, the longest chain of dependent jobs. Speeding up anything else changes nothing.

- **Cache keys** include the lock file and tool version. Too broad gives stale results; too narrow never hits.
- **Shard tests by time**, not by number of files.
- In a **monorepo**, build only what a change affects, and run everything on a schedule to catch mistakes in that logic.
- For containers, order layers so that rarely changing steps come first.

Run quick checks on every push and slow suites before release or overnight, if you accept later detection.

## Reliability

A test is **flaky** if it passes and fails on the same code. Causes: timing assumptions, shared state, test order, real network calls and random data.

Small rates add up. With 500 tests that each fail 0.1% of the time, only about 61% of runs pass cleanly.

- Detect by rerunning and tracking history.
- **Quarantine** with an owner and a deadline, so it does not stay ignored.
- Never add blanket retries to hide failures.

## Security

Give jobs only the permissions they need, prefer short-lived identity to stored keys, pin third-party actions to a commit and keep secrets away from untrusted pull requests.

## Hands-on lab

Goal: compare two ways of splitting tests and see what flakiness does.

You need Python 3.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > shard.py <<'EOF'
import heapq, random

random.seed(3)
times = [round(random.paretovariate(1.3), 1) for _ in range(120)]
runners = 4

def by_count():
    size = len(times) // runners
    return [sum(times[i * size:(i + 1) * size]) for i in range(runners)]

def by_time():
    loads = [0.0] * runners
    for t in sorted(times, reverse=True):
        heapq.heappush(loads, heapq.heappop(loads) + t)
    return loads

print(f"total work {sum(times):.0f} s, ideal {sum(times) / runners:.0f} s, longest test {max(times):.0f} s")
for name, loads in (("by count", by_count()), ("by time ", by_time())):
    print(f"{name}: wall clock {max(loads):.0f} s, runners {[round(x) for x in loads]}")

for rate in (0.001, 0.01):
    print(f"500 tests, {rate:.1%} flaky each: {(1 - rate) ** 500:.1%} of runs are clean")
EOF
python3 shard.py
```

Expected: splitting by count leaves some runners idle while one finishes late. Placing the longest tests first balances them, although no split can beat the single longest test. The flaky figures show about 61% and under 1% clean runs.

### Break it

- Use 16 runners and find what now limits the wall clock.
- Add random noise to the recorded times and see whether the balance holds.
- Allow one retry per test and recompute the clean run share, then say what it hides.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Troubleshooting

| Symptom | Likely cause | Check |
|---|---|---|
| Passes locally, fails in CI | Different versions, order or resources | Pin, reproduce in the same image |
| Cache never hits | Key changes each run | What goes into the key |
| Wrong build from cache | Missing input in the key | Clean build comparison |
| Random timeouts | Shared or overloaded runners | Runner metrics |
| Long queue | Too little capacity | Queue time separately from run time |

## Production notes

- Set job timeouts.
- Cancel superseded runs on the same branch.
- Track duration, failure causes, flakiness and queue time.
- Keep pipeline definitions reviewed like code.
- Provide shared templates so teams start well.

## Interview questions

### Basic

1. What is continuous integration?
2. Why build once?

### Intermediate

3. How do you speed up a pipeline?
4. What makes a good cache key?

### Senior and staff

5. How do you handle flaky tests across many teams?
6. How would you design CI for a monorepo?

### Scenario

7. Pipeline time doubled over three months. Investigate.

## Answer outlines

### 1. CI

Merging small changes often, each verified automatically.

### 2. Build once

So the tested artifact is the one released.

### 3. Speed

Measure, cut the critical path, cache, parallelise, select tests.

### 4. Key

Every input that can change the output and nothing else.

### 5. Flaky

Detect automatically, quarantine with owners and deadlines, report trends and fix root causes.

### 6. Monorepo

Dependency graph, affected targets, remote cache, sharding, merge queue and periodic full builds.

### 7. Slower

Split queue from execution time, compare job durations over time, check cache hit rate and new tests, and fix the largest growth.

## Quick recall

- Fast checks first.
- Shorten the critical path.
- Key caches on inputs.
- Flakiness compounds.
- Build once.

Review these after 1, 3, 7, 21 and 60 days:

1. What is the critical path?
2. Why shard by time?
3. Clean run share for 500 tests at 0.1%?
4. What should quarantine include?
5. Why pin actions?

## Wrapping up and further reading

Measure before optimising, and protect trust: a red build should always mean something.

Further reading:

- [Martin Fowler: continuous integration](https://martinfowler.com/articles/continuousIntegration.html)
- [Google testing blog: flaky tests](https://testing.googleblog.com/2016/05/flaky-tests-at-google-and-how-we.html)
- [GitHub Actions: caching dependencies](https://docs.github.com/en/actions/reference/workflows-and-actions/dependency-caching)
- [DORA: continuous integration](https://dora.dev/capabilities/continuous-integration/)
