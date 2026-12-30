---
title: "Design a CI system"
date: 2026-12-29
tags: system-design, ci, devops, interview
---

Every push from two thousand engineers should be built and tested within minutes. Jobs run arbitrary code, some of it from strangers, and at 5 p.m. the queue explodes. How would you design the system that does this?

The short answer: turn each pipeline into a **graph of jobs**, put ready jobs on a **queue**, run each one in a **fresh isolated worker**, cache what has not changed and keep logs and artifacts in durable storage.

## Why it matters

It is a natural design question for DevOps and platform roles, and you can draw on daily experience. Interviewers look for isolation, scaling, caching and trust.

This builds on [job scheduling](Design-a-Distributed-Job-Scheduler.md) and [pipeline design](../../DevOps/CI-CD/Designing-Fast-and-Reliable-CI-Pipelines.md).

## Requirements

- Trigger on pushes, pull requests and schedules.
- Run steps with dependencies, in parallel where possible.
- Show live logs and results, and report back to the code host.
- Isolate jobs from each other and protect secrets.
- Start most jobs within a minute.

### Estimate

2,000 engineers × 10 pushes = 20,000 pipelines a day. At 10 jobs of 5 minutes each that is 1 million job minutes a day, about 700 busy workers on average. If the peak is three times that, plan for around 2,000.

## The high-level design

```mermaid
flowchart LR
    G["Code host"] -->|webhook| API["Trigger service"]
    API --> O["Orchestrator: builds the graph"]
    O --> Q[("Job queues by type")]
    Q --> W["Ephemeral workers"]
    W --> C[("Cache")]
    W --> A[("Artifacts and logs")]
    W -->|status| O
    O -->|result| G
```

| Part | Job |
|---|---|
| Trigger | Verify the webhook, remove duplicates |
| Orchestrator | Store pipeline state, release jobs whose dependencies passed |
| Queues | Separate by size, platform and trust |
| Workers | Run one job, then be destroyed |
| Stores | Cache, artifacts, logs, metadata |

## The deep parts

### Isolation and trust

Treat job code as hostile. Use a new virtual machine or microVM per job, not a shared host with a container socket. Untrusted pull requests get **no secrets** and limited network. Prefer short-lived credentials from workload identity, scoped to one repository and branch.

### Caching

Key a cache on a **hash of the inputs**: source files, lock file, tool versions and command. Same inputs, reuse the output. A key that misses an input gives wrong builds. Do not let untrusted jobs write a cache that trusted ones read.

### Scaling

Scale workers on queue length and waiting time, keep a warm pool for fast start and use cheaper interruptible capacity for jobs that can be retried. Fair share per team stops one repository taking everything.

### Reliability

Workers send heartbeats; lost jobs are rescheduled. Retry infrastructure failures automatically, but not test failures. Track **flaky tests** separately.

### Monorepos

Work out what a change affects from the dependency graph, and only build and test that.

## Hands-on lab

Goal: run a job graph in parallel and skip what has not changed.

You need Python 3.

```bash
LAB=$(mktemp -d)
cd "$LAB"
mkdir src
echo "library v1" > src/lib
echo "app v1" > src/app
echo "docs v1" > src/docs
cat > ci.py <<'EOF'
import hashlib, json, os, time
from concurrent.futures import ThreadPoolExecutor
from graphlib import TopologicalSorter

jobs = {
    "build-lib": (["src/lib"], []),
    "build-app": (["src/app"], ["build-lib"]),
    "docs": (["src/docs"], []),
    "test": ([], ["build-app"]),
}
cache = json.load(open("cache.json")) if os.path.exists("cache.json") else {}

def run(name, keys):
    files, needs = jobs[name]
    text = name + "".join(open(f).read() for f in files) + "".join(keys[n] for n in needs)
    key = hashlib.sha256(text.encode()).hexdigest()
    if key in cache:
        return name, key, "cached"
    time.sleep(1)
    cache[key] = name
    return name, key, "ran"

graph = TopologicalSorter({name: needs for name, (_, needs) in jobs.items()})
graph.prepare()
keys, start = {}, time.perf_counter()
with ThreadPoolExecutor() as pool:
    while graph.is_active():
        batch = sorted(graph.get_ready())
        for name, key, status in pool.map(lambda n: run(n, keys), batch):
            keys[name] = key
            print(f"  {name:10} {status}")
            graph.done(name)
json.dump(cache, open("cache.json", "w"))
print(f"  took about {round(time.perf_counter() - start)} s")
EOF
echo "first run"; python3 ci.py
echo "nothing changed"; python3 ci.py
echo "docs changed"; echo "docs v2" > src/docs; python3 ci.py
echo "library changed"; echo "library v2" > src/lib; python3 ci.py
```

Expected: the first run takes about 3 seconds although four jobs take one second each, because two run together. A repeat is instant. A docs change runs only `docs`. A library change reruns it and everything that depends on it, but not `docs`.

### Break it

- Remove the dependency keys from the hash and see which job is wrongly skipped.
- Add a third file that a job reads but does not declare.
- Add a cycle and read the error.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Failure handling

| Failure | Effect | Answer |
|---|---|---|
| Worker lost | Job stuck | Heartbeat timeout, reschedule |
| Duplicate webhook | Two pipelines | Deduplicate by delivery ID and commit |
| Queue surge | Long waits | Autoscale, priorities, quotas |
| Cache corrupted | Wrong results | Verify checksums, allow a clean build |
| Dependency registry down | All builds fail | Mirror or proxy |

Measure queue time, total pipeline time, success rate, flakiness and cost per pipeline.

## Interview questions

### Basic

1. What triggers a pipeline?
2. Why use fresh workers?

### Intermediate

3. How does build caching work?
4. How do you run jobs in the right order?

### Senior and staff

5. How do you run untrusted code safely?
6. How would you cut pipeline time in half?

### Scenario

7. Jobs wait 20 minutes every afternoon. What do you do?

## Answer outlines

### 1. Triggers

Events from the code host, schedules or people.

### 2. Fresh

No leftover state or secrets, and reproducible results.

### 3. Caching

Store outputs under a hash of all inputs.

### 4. Order

Topological order of the graph, running ready jobs in parallel.

### 5. Untrusted

Strong isolation, no secrets, restricted network, limits and separate caches and runners.

### 6. Faster

Measure the critical path, parallelise, cache, split tests by time, build only affected parts and speed up worker start.

### 7. Waiting

Check which queue and why: capacity, quota or slow start. Scale ahead of the peak, add priorities and move scheduled jobs.

## Quick recall

- Graph, queue, fresh worker.
- Cache on all inputs.
- Untrusted gets no secrets.
- Retry infrastructure, not tests.
- Watch queue time.

Review these after 1, 3, 7, 21 and 60 days:

1. Workers needed in the estimate?
2. What goes into a cache key?
3. Why separate queues by trust?
4. What is the critical path?
5. How do you handle flaky tests?

## Wrapping up and further reading

Draw the path of one push from webhook to green tick, then ask what happens when each box fails or is attacked.

Further reading:

- [GitHub Actions: security hardening](https://docs.github.com/en/actions/reference/security/secure-use)
- [Bazel: remote caching](https://bazel.build/remote/caching)
- [Python: graphlib](https://docs.python.org/3/library/graphlib.html)
- [SLSA: supply chain levels](https://slsa.dev)
