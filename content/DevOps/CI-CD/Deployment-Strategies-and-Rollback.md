---
title: "Deployment strategies and rollback"
date: 2026-12-29
tags: ci-cd, deployment, devops, feature-flags, interview
---

A new version has a bug that only shows under real traffic. With one strategy every user meets it at once; with another, one in a hundred does. How do you choose how to release?

The short answer: **rolling** replaces instances gradually, **blue-green** switches all traffic between two environments, **canary** sends a small share first and **feature flags** separate deploying code from turning behaviour on.

## Why it matters

Interviewers ask you to compare these and then ask what happens to the database, open connections and rollback.

This builds on [artifacts and promotion](Artifacts-Versioning-and-Promotion.md) and [workload rollouts in Kubernetes](../../Kubernetes/Fundamentals/Workloads-Probes-Rollouts-and-Graceful-Shutdown.md).

## The pieces involved

```mermaid
flowchart LR
    LB["Router"] -->|99%| O["Old version"]
    LB -->|1%| N["New version"]
```

| Strategy | Extra capacity | Exposure to a bug | Rollback |
|---|---|---|---|
| Recreate | None | Everyone, with downtime | Redeploy |
| Rolling | A little | Grows as it proceeds | Roll back gradually |
| Blue-green | About double | Everyone after the switch | Switch back quickly |
| Canary | A little | The chosen share | Route away |
| Shadow | Extra | None, responses discarded | Stop mirroring |

Shadow traffic must not cause real side effects such as charging cards.

## What all of them require

- **Two versions run together**, so APIs, messages and data must be compatible both ways.
- **Readiness checks** before traffic arrives.
- **Connection draining** before an instance stops.
- A way to tell the versions apart in metrics.

### Database changes

Use **expand and contract**: add the new column, write both, backfill, read the new one and only later remove the old. Each release can then be rolled back.

### Feature flags

Deploy code switched off, then enable it for staff, a percentage or a region. A kill switch is faster than a redeploy. Flags are debt: give each an owner and remove it when done.

Assign users by hashing a stable ID, so the same user keeps the same experience and raising the percentage only adds users.

### Rollback or fix forward

Rolling back is usually safest. Fix forward when rollback would lose data or cannot be done. Practise rollback, or it will not work when needed.

## Hands-on lab

Goal: see a stable percentage rollout and an instant switch.

You need Python 3.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > release.py <<'EOF'
import hashlib

users = [f"user-{i}" for i in range(10_000)]

def bucket(flag, user):
    return int(hashlib.sha256(f"{flag}:{user}".encode()).hexdigest(), 16) % 100

def enabled(flag, percent):
    return {u for u in users if bucket(flag, u) < percent}

previous = set()
for percent in (1, 10, 50):
    now = enabled("new-checkout", percent)
    print(f"{percent:3}%: {len(now):5} users, everyone from before still in: {previous <= now}")
    previous = now

other = enabled("new-search", 10)
print("in both 10% groups:", len(enabled("new-checkout", 10) & other), "users")

live = {"colour": "blue"}
versions = {"blue": "v1", "green": "v2"}
serve = lambda: versions[live["colour"]]
print("serving", serve())
live["colour"] = "green"
print("switched:", serve())
live["colour"] = "blue"
print("rolled back:", serve())
EOF
python3 release.py
```

Expected: each step keeps the earlier users and adds more, with counts close to the percentage. The two flags at 10% overlap in only about 1% of users because the flag name is part of the hash. The router change switches versions immediately.

### Break it

- Use `random.random()` instead of a hash and check whether users stay in.
- Remove the flag name from the hash and compare the overlap.
- Add a database write made only by `v2` and ask what rollback leaves behind.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Errors only during rollout | Versions incompatible | Compatibility across one version |
| Dropped requests | No draining or early readiness | Probes and graceful shutdown |
| Canary looks fine, rollout fails | Too little traffic | Longer window, better metrics |
| Rollback does not help | Data or cache changed | Compatible schemas, versioned keys |
| Switch is not instant | DNS caching or long connections | Route at the load balancer |

## Production notes

- Separate deploy from release where you can.
- Define abort criteria before starting.
- Deploy in small changes, often.
- Keep the previous version ready.
- Audit flag changes like deployments.

## Interview questions

### Basic

1. Blue-green or rolling?
2. What is a canary?

### Intermediate

3. How do you deploy without dropping requests?
4. What are feature flags for?

### Senior and staff

5. How do you rename a column with no downtime?
6. Which strategy for a stateful service?

### Scenario

7. Error rate rises slowly after a release finished. What do you do?

## Answer outlines

### 1. Difference

Gradual replacement against two full environments and a switch.

### 2. Canary

A small share of real traffic on the new version, judged before continuing.

### 3. No drops

Readiness before traffic, drain before stop, handle termination and keep spare capacity.

### 4. Flags

Release control, targeting, experiments and kill switches.

### 5. Rename

Add, write both, backfill, switch reads, stop old writes, drop later.

### 6. Stateful

Ordered, one member at a time, respecting quorum, with backups and a tested downgrade or no-return decision.

### 7. Slow rise

Correlate with the release, check leaks and caches, roll back if plausible and confirm the rate recovers.

## Quick recall

- Versions coexist.
- Canary limits exposure.
- Blue-green switches.
- Flags separate deploy from release.
- Expand, then contract.

Review these after 1, 3, 7, 21 and 60 days:

1. Which strategy needs double capacity?
2. Why hash for flags?
3. Steps of expand and contract?
4. When to fix forward?
5. Risk of shadow traffic?

## Wrapping up and further reading

Choose by asking how many users a mistake may reach and how fast you must undo it.

Further reading:

- [Martin Fowler: blue-green deployment](https://martinfowler.com/bliki/BlueGreenDeployment.html)
- [Martin Fowler: canary release](https://martinfowler.com/bliki/CanaryRelease.html)
- [Martin Fowler: feature toggles](https://martinfowler.com/articles/feature-toggles.html)
- [Martin Fowler: parallel change](https://martinfowler.com/bliki/ParallelChange.html)
