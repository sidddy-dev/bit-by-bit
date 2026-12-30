---
title: "Design a distributed job scheduler"
date: 2026-12-29
tags: system-design, scheduling, distributed-systems, interview
---

You must run millions of jobs, some once, some every hour, on a fleet of workers that can crash at any moment. A job that does not run is bad. A job that charges a customer twice is worse. How do you build it?

The short answer: store jobs durably, let workers **claim** them with a time-limited **lease**, retry when the lease expires and make jobs **idempotent**, because a job can run more than once. A **fencing token** stops a slow worker from overwriting a newer one.

## Why it matters

The question covers durability, coordination, retries and partial failure in one design.

This builds on [queues and messaging](../../AWS/Serverless/Lambda-API-Gateway-SQS-SNS-and-EventBridge.md) and [retries with backoff](../Algorithms/Rate-Limiting-and-Retry-with-Backoff.md).

## Requirements

- Submit a job to run now, later or on a repeating schedule.
- Run it close to the due time.
- Retry failures and report status.
- Survive the loss of any single machine.
- Handle, say, 10 million jobs a day.

Clarify how late a job may be, how long jobs run and whether they depend on each other.

### Estimate

10 million a day is about 116 a second on average. Schedules cluster on the hour, so plan for peaks many times higher.

## The high-level design

```mermaid
flowchart LR
    C["Client"] --> API["Job API"]
    API --> DB[("Job store")]
    S["Scheduler: finds due jobs"] --> DB
    S --> Q[("Ready queue")]
    Q --> W["Workers"]
    W -->|heartbeat and result| DB
```

A job record holds its ID, schedule, payload, state, next run time, attempts, lease owner, lease expiry and token.

```text
scheduled -> queued -> running -> succeeded
                          |-> retrying -> queued
                          |-> dead
```

## The deep parts

### Finding due jobs

Index on next run time, and have several schedulers each take a batch, for example with `SELECT ... FOR UPDATE SKIP LOCKED` in PostgreSQL. Partition by job ID or time to scale. For recurring jobs, compute and store the next run when this one is queued.

### Leases and heartbeats

A worker claims a job for a short period and renews it while working. If it stops renewing, the job becomes available again.

A lease cannot tell a dead worker from a slow one. A worker paused for a long time may wake and carry on. Each claim therefore gets a **higher token**, and the store, or the downstream system, **rejects older tokens**.

### Exactly once is an illusion

The scheduler can promise **at least once**. Effects become once-only through idempotency: a unique key per run, checked by whatever performs the effect.

### Retries

Capped exponential backoff with jitter, a maximum number of attempts, then a dead state with an alert.

### Fairness

Separate queues or quotas per tenant and priority, so one customer's million jobs do not delay everyone.

### Time

Store times in UTC. Decide what happens to runs missed during an outage: run all, run once or skip. Watch daylight saving time for schedules in local time.

## Hands-on lab

Goal: see a slow worker rejected by a fencing token.

You need Python 3.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > lease.py <<'EOF'
import sqlite3

db = sqlite3.connect(":memory:")
db.execute("create table job (id text primary key, state text, owner text, expires int, token int, result text)")
db.execute("insert into job values ('report', 'queued', null, 0, 0, null)")

def claim(worker, now, lease=10):
    cursor = db.execute(
        "update job set state='running', owner=?, expires=?, token=token+1 "
        "where id='report' and (state='queued' or (state='running' and expires<=?))",
        (worker, now + lease, now))
    if cursor.rowcount != 1:
        return None
    return db.execute("select token from job").fetchone()[0]

def finish(worker, token, fence):
    sql = "update job set state='done', result=? where id='report'"
    args = [f"written by {worker}"]
    if fence:
        sql += " and token=?"
        args.append(token)
    return db.execute(sql, args).rowcount == 1

for fence in (False, True):
    db.execute("update job set state='queued', token=0, result=null")
    print("fencing on" if fence else "fencing off")
    a = claim("A", now=0)
    print("  A claims, token", a)
    print("  B tries while the lease is live:", claim("B", now=5))
    b = claim("B", now=15)
    print("  A has stalled; B claims, token", b)
    print("  B finishes:", finish("B", b, fence))
    print("  A wakes and finishes:", finish("A", a, fence))
    print("  result:", db.execute("select result from job").fetchone()[0])
EOF
python3 lease.py
```

Expected: B cannot claim while A's lease is live, and can after it expires. Without fencing, the late A overwrites B's result. With fencing, A is rejected.

### Break it

- Add a heartbeat that extends the lease and decide how often it should run.
- Make the job send an email, and explain why the token in this database is not enough.
- Set the lease to one second for a ten second job.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Failure handling

| Failure | Effect | Answer |
|---|---|---|
| Worker dies | Job stalls until lease expiry | Heartbeats, sensible lease |
| Scheduler dies | Due jobs delayed | Several schedulers |
| Queue duplicates | Job runs twice | Claim check and idempotency |
| Job store down | Nothing schedules | Replication and failover |
| Poison job | Endless retries | Attempt limit, dead state |

Measure **schedule delay**, the time between due and start. It is the best single sign of trouble.

## Where it shows up

- Kubernetes CronJobs create jobs on a schedule, and their documentation warns that a job can occasionally be created twice or not at all.
- Workflow systems such as Airflow and Temporal add dependencies and durable state.

## Interview questions

### Basic

1. What is a lease?
2. Why persist jobs?

### Intermediate

3. How do several schedulers avoid taking the same job?
4. What is a fencing token?

### Senior and staff

5. Can you guarantee exactly once?
6. How do you handle a million jobs due at midnight?

### Scenario

7. Jobs are starting twenty minutes late. What do you check?

## Answer outlines

### 1. Lease

A claim that expires unless renewed.

### 2. Persist

So that a restart loses nothing.

### 3. No double take

Atomic updates or row locks that skip rows already taken, plus partitioning.

### 4. Fencing

A rising number that lets a resource reject stale holders.

### 5. Exactly once

Not for arbitrary side effects; use at least once plus idempotency.

### 6. Midnight

Add jitter where allowed, enqueue ahead, scale workers in advance, prioritise and limit per tenant.

### 7. Late

Queue depth and age, worker saturation, slow due-job query, lock contention, retries crowding out new work.

## Quick recall

- Durable store, claim, lease.
- Heartbeat.
- Fence stale workers.
- At least once.
- Watch schedule delay.

Review these after 1, 3, 7, 21 and 60 days:

1. The job states?
2. Why can two workers hold one job?
3. What does the token protect?
4. What happens to missed runs?
5. The key metric?

## Wrapping up and further reading

For any step, ask what happens if the process stops right there. If the answer is "the job is picked up again safely", the design holds.

Further reading:

- [Martin Kleppmann: how to do distributed locking](https://martin.kleppmann.com/2016/02/08/how-to-do-distributed-locking.html)
- [Kubernetes: CronJob limitations](https://kubernetes.io/docs/concepts/workloads/controllers/cron-jobs/)
- [PostgreSQL: SELECT locking clause](https://www.postgresql.org/docs/current/sql-select.html)
