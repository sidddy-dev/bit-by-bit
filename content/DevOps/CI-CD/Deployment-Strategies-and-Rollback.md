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

Use **expand and contract**: add the new column, write both, backfill, read the new one and only later remove the old. Every step before the removal can be rolled back.

### Renaming a column with no downtime

`ALTER TABLE users RENAME COLUMN fullname TO display_name` is quick, but every instance still running the old code starts failing at once. During a rolling deploy old and new code run together, so rename in steps and finish each one on **all** instances before the next.

| Step | Change | Reads | Writes | If something goes wrong |
|---|---|---|---|---|
| 1. Expand | Add `display_name`, nullable | old | old | Safe: nothing uses it |
| 2. Release A | Write both columns | old | both | Safe: roll back the code |
| 3. Backfill | Copy old rows in batches | old | both | Safe: stop the job; old is still the truth |
| 4. Release B | Read the new column | new | both | Safe: back to A, because old is still current |
| 5. Release C | Stop using the old column | new | new | Safe back to B only. A would read stale data |
| 6. Contract | Drop `fullname` | new | new | **Point of no return** |

Details that decide whether it works:

- **Write both in one statement or transaction**, so the columns cannot disagree. A database trigger is another way if you cannot change every writer.
- **Start the backfill only after every instance runs A.** An instance still on the old code writes only `fullname`. If you roll A back, run the backfill again later.
- **Backfill in small batches** by primary key, with pauses, while watching lock waits and replication lag.
- **Check before release B** that no rows differ.
- **Before release C**, remove any `NOT NULL` on the old column, or give it a default. Otherwise inserts that skip it fail.
- **Before dropping**, find other readers: reports, views, data pipelines and change data capture. Make sure no running code still selects the column, including an ORM that cached the column list. Wait long enough that you will not need to return to B, and keep a backup.
- **Constraints and indexes** on the new column need care too. In PostgreSQL, use `CREATE INDEX CONCURRENTLY`.
- **A quick `ALTER TABLE` can still cause an outage** if it waits for a lock behind a long query and other queries queue behind it. In PostgreSQL, set a short `lock_timeout` and retry.

A PostgreSQL backfill batch, repeated over the ID ranges:

```sql
UPDATE users
SET display_name = fullname
WHERE id > 0 AND id <= 1000
  AND display_name IS DISTINCT FROM fullname;
```

To verify, this should return `0` (on a very large table, check it range by range):

```sql
SELECT count(*) FROM users WHERE display_name IS DISTINCT FROM fullname;
```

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

5. You need to rename a column in a busy production table. The service runs many instances, deploys are rolling and you cannot take downtime. How would you do it, and at which points can you still roll back safely?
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

Say why a direct rename breaks a rolling deploy. Then add the column, write both, backfill and verify, switch reads, stop old writes and drop later. Rollback is easy while both columns are written. After old writes stop, you can go back one release only. After the drop, recovery means adding the column again and copying the data back. See [the full steps](#renaming-a-column-with-no-downtime).

Follow-ups to expect:

- Why not write both and read the new column in one release? During the rollout, instances on the old code write only the old column, so new instances would read stale or missing values.
- What if the table has hundreds of millions of rows? Batch, throttle, make the job resumable and watch replication lag.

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
- [PostgreSQL: ALTER TABLE](https://www.postgresql.org/docs/current/sql-altertable.html)
