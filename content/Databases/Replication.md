---
title: "Database replication"
date: 2026-12-29
tags: databases, replication, distributed-systems, interview
---

A user changes their profile name, the page reloads and the old name is back. A minute later it is right. The write succeeded, so where did the old value come from?

The short answer: **replication** keeps copies of data on several nodes. Reading from a copy that has not caught up returns old data. Who accepts writes, and whether a commit waits for copies, decides what you can lose and what users see.

## Why it matters

Replication is in every design that needs availability or read scale. Interviewers ask about lag, failover and conflicts.

This builds on [transactions](Transactions-and-Isolation-Levels.md).

## The pieces involved

```mermaid
flowchart LR
    W["Writes"] --> L["Leader"]
    L -->|log stream| F1["Follower 1"]
    L -->|log stream| F2["Follower 2"]
    F1 --> R["Reads"]
    F2 --> R
```

| Model | Who accepts writes | Trade-off |
|---|---|---|
| Single leader | One node | Simple, failover needed |
| Multi leader | Several, often per region | Write conflicts |
| Leaderless | Any replica, with quorums | Tunable, more work for clients |

### Synchronous or asynchronous

| | Synchronous | Asynchronous |
|---|---|---|
| Commit waits for | A copy to confirm | Only the leader |
| Data lost on failover | None for confirmed copies | Recent writes |
| Latency and availability | Slower, may block | Faster |

Many systems require one of several followers to confirm.

## Replication lag

Problems it causes, and what helps:

- **Not reading your own write:** read from the leader for a while after writing, or wait for the replica to reach that position.
- **Going back in time:** keep a user on one replica.
- **Seeing effects before causes:** keep related data together.

## Failover

Detect the failure, choose the most up to date follower, promote it and point clients to it. The risks: a wrong detection, lost writes and **split brain** with two leaders. Require a majority to elect, and **fence** the old leader.

## Quorums

With `n` replicas, writing to `w` and reading from `r` so that `w + r > n` makes read and write sets overlap. This helps, but by itself does not guarantee linearizable reads, because of concurrent writes and partial failures.

Replication is not a backup: deletions replicate too.

## Hands-on lab

Goal: simulate lag, failover loss and a quorum.

You need Python 3.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > replicate.py <<'EOF'
import itertools

leader, follower, pending = [], [], []

def write(value, synchronous=False):
    leader.append(value)
    if synchronous:
        follower.append(value)
    else:
        pending.append(value)

def catch_up(n=1):
    for _ in range(min(n, len(pending))):
        follower.append(pending.pop(0))

write("name=Asha")
catch_up()
write("name=Asha K")
print("leader reads:  ", leader[-1])
print("follower reads:", follower[-1], f"(lag {len(pending)} write)")

write("order-17")
print("leader dies now; promoting follower loses:", [v for v in leader if v not in follower])

leader.clear(); follower.clear(); pending.clear()
write("order-18", synchronous=True)
print("synchronous write lost on failover:", [v for v in leader if v not in follower])

n = 3
for w, r in ((2, 2), (1, 1), (3, 1)):
    always = all(set(ws) & set(rs)
                 for ws in itertools.combinations(range(n), w)
                 for rs in itertools.combinations(range(n), r))
    print(f"n=3 w={w} r={r}: every read set meets every write set: {always}")
EOF
python3 replicate.py
```

Expected: the follower still shows the old name. Promoting it loses the two writes it had not received, while a synchronous write is kept. Sets overlap for `w=2, r=2` and `w=3, r=1`, not for `w=1, r=1`.

### Break it

- Add a second follower and require either one to confirm.
- Implement read your own writes by waiting until the follower reaches a position.
- With `w=3`, take one replica away and see what happens to writes.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Troubleshooting

| Symptom | Likely cause | Check |
|---|---|---|
| Stale reads | Lag | Replica positions |
| Lag keeps growing | Slow replica, huge transaction | Apply rate, long queries |
| Leader disk fills | A dead replica holds the log | Replication slots |
| Writes block | Synchronous replica unavailable | Standby state |
| Two leaders | Failover without fencing | Stop one, reconcile |

## Production notes

- Alarm on lag in time and bytes.
- Rehearse failover.
- Decide what data loss is acceptable and configure for it.
- Keep separate backups.

## Interview questions

### Basic

1. Why replicate?
2. Synchronous or asynchronous?

### Intermediate

3. What is replication lag and why does it matter?
4. What is split brain?

### Senior and staff

5. Explain quorums and their limits.
6. How do you fail over with minimal loss?

### Scenario

7. After failover some confirmed orders are missing. Why?

## Answer outlines

### 1. Why

Availability, read capacity and locality.

### 2. Difference

Safety against latency and availability.

### 3. Lag

Delay before copies apply writes, causing stale or inconsistent reads.

### 4. Split brain

Two nodes both accepting writes as leader.

### 5. Quorum

Overlap helps reads see recent writes, but concurrency, sloppy quorums and failed writes can still break it.

### 6. Failover

Synchronous copy to at least one standby, consensus based election, fencing and client reconnection.

### 7. Missing

Asynchronous replication: they were confirmed by the old leader only. Recover from it if possible and reconsider the commit setting.

## Quick recall

- Followers lag.
- Async can lose writes.
- Fence the old leader.
- `w + r > n` overlaps.
- Not a backup.

Review these after 1, 3, 7, 21 and 60 days:

1. Three replication models?
2. How do you read your own writes?
3. What fills a leader's disk?
4. Why a majority for election?
5. What does a quorum not guarantee?

## Wrapping up and further reading

Ask two questions of any replicated system: what can a read see, and what can a failover lose?

Further reading:

- [PostgreSQL: replication](https://www.postgresql.org/docs/current/warm-standby.html)
- [MySQL: replication](https://dev.mysql.com/doc/refman/8.4/en/replication.html)
- [The Dynamo paper](https://www.allthingsdistributed.com/files/amazon-dynamo-sosp2007.pdf)
