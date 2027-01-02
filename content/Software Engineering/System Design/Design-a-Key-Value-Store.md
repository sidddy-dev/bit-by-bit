---
title: "Design a key-value store"
date: 2027-01-02
tags: system-design, databases, distributed-systems, interview
---

You need to store billions of items and fetch each by its key. One machine cannot hold them or stay up on its own. How do you build a key-value store across many machines that survives failures?

The short answer: split keys across nodes with consistent hashing, copy each key to several nodes, let reads and writes wait for a quorum, and use a storage engine that makes writes cheap.

## Why it matters

This question combines most distributed systems ideas: partitioning, replication, consistency, failure detection and storage. Unlike a [cache](Design-a-Distributed-Cache.md), it must not lose data.

This builds on [replication](../../Databases/Replication.md), [partitioning](../../Databases/Partitioning-and-Sharding.md) and [storage engines](../../Databases/Storage-Engines-and-Indexing.md).

## Requirements

Ask, then state your assumptions:

- **Operations:** `put(key, value)`, `get(key)`, `delete(key)`.
- **Size:** values up to 1 MB, say 10 TB in total.
- **Load:** say 100,000 reads and 20,000 writes a second.
- **Availability:** keep serving when a node or zone fails.
- **Consistency:** adjustable, and say what a reader may see.

### Estimate

10 TB with three copies is 30 TB. At 2 TB of data per node, that is 15 nodes, before leaving room for compaction and growth.

## API

```text
PUT    /keys/{key}     body: value
GET    /keys/{key}     returns value and version
DELETE /keys/{key}
```

## The high-level design

```mermaid
flowchart LR
    C["Client"] --> Co["Coordinator: any node"]
    Co --> N1[("Replica 1, zone A")]
    Co --> N2[("Replica 2, zone B")]
    Co --> N3[("Replica 3, zone C")]
    N1 -.gossip.- N2
    N2 -.gossip.- N3
```

Any node can receive a request. It finds the replicas for the key and talks to them. Nodes share who is alive by gossip, which means each tells a few others what it knows.

## Partitioning

Hash each key onto a ring. A node owns many small ranges, called virtual nodes, so that load is even and a new node takes a little from many others. The key's replicas are the next three distinct nodes around the ring, in different zones.

## Quorums

With `N` copies, a write waits for `W` of them and a read asks `R`.

| N, W, R | Behaviour |
|---|---|
| 3, 2, 2 | A read set and a write set always share a node |
| 3, 1, 1 | Fast and available, may read old data |
| 3, 3, 1 | Fast reads, writes fail if any replica is down |

`R + W > N` makes the read see the latest successful write in the simple case. It is not the same as strong consistency: failed partial writes, concurrent writes and stand-in nodes can still surprise you.

## The storage engine

Writes must be cheap, so many stores use a log-structured merge tree:

```mermaid
flowchart LR
    W["Write"] --> L["Commit log on disk"]
    W --> M["Memtable in memory"]
    M -->|full| S["Sorted file on disk"]
    S -->|compaction| B["Fewer, larger files"]
```

The commit log allows recovery after a crash. A read checks memory, then the sorted files, using a Bloom filter per file to skip files that cannot hold the key. A delete writes a marker, called a tombstone, which must live long enough for every replica to hear of it, or the value can return.

## Conflicts and repair

Two clients can write one key at the same time on different replicas.

| Approach | Effect |
|---|---|
| Last write wins, by timestamp | Simple, silently drops a write, trusts clocks |
| Version vectors | Detects concurrent writes; the application merges them |
| One leader per partition with consensus | Prevents conflicts, unavailable without a majority |

Replicas that missed writes catch up in three ways:

- Hinted handoff: another node holds the write and passes it on later.
- Read repair: a read notices an old copy and updates it.
- Anti-entropy: replicas compare hash trees in the background and send only what differs.

If the interviewer wants strong consistency, choose a leader per partition with [Raft](../Distributed%20Systems/Consensus-and-Raft.md) and say what you give up during failures.

## When things go wrong

| Problem | Effect | Defence |
|---|---|---|
| Node down | Fewer replicas | Quorum, hinted handoff, then replace |
| Network partition | Two sides accept writes | Choose availability or a majority, on purpose |
| Hot key | One replica set overloaded | Cache it, split it, limit it |
| Compaction falls behind | Slow reads, disk fills | Watch pending compaction, keep free space |

## A real incident: DynamoDB, September 2015

Amazon reports that after a brief network disruption, many DynamoDB storage servers asked an internal metadata service which partitions they owned, at the same time. The lists had grown large, responses took longer than the servers allowed, and the servers took themselves out of service and retried, which added load.

The lesson: the small service that says who owns what is critical. Watch the size of what it returns, and make sure retries back off.

## Hands-on lab

Goal: see stale reads, fix them with a quorum and lose a write to a wrong clock.

You need Python 3. This is a model in memory, not a network.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > kv.py <<'EOF'
import random

replicas = [dict(), dict(), dict()]
up = [True, True, True]

def put(key, value, stamp, w):
    live = [i for i in range(3) if up[i]]
    if len(live) < w:
        return False
    for i in random.sample(live, w):
        if key not in replicas[i] or replicas[i][key][0] < stamp:
            replicas[i][key] = (stamp, value)
    return True

def get(key, r):
    live = [i for i in range(3) if up[i]]
    answers = [replicas[i].get(key, (0, None)) for i in random.sample(live, r)]
    return max(answers, key=lambda a: a[0])[1]

def stale_rate(w, r, trials=10_000):
    stale = 0
    for n in range(1, trials + 1):
        put("k", n, n, w)
        stale += get("k", r) != n
    return stale / trials

random.seed(1)
for w, r in [(1, 1), (2, 2), (3, 1)]:
    for d in replicas: d.clear()
    print(f"W={w} R={r}: stale reads {stale_rate(w, r):.0%}")

up[0] = False
print("W=3 with one node down:", put("k", "x", 1, 3))
print("W=2 with one node down:", put("k", "x", 1, 2))

up[0] = True
for d in replicas: d.clear()
put("price", "from the client with a fast clock", 2000, 3)
put("price", "written later, correct clock", 1000, 3)
print("last write wins kept:", get("price", 3))
EOF
python3 kv.py
```

Expected: many stale reads with `W=1 R=1`, none with quorums that overlap. A write needing all three fails with one node down. The later write is silently lost because its timestamp was smaller.

The model updates only `W` replicas, so it exaggerates staleness. Real stores also send the write to the rest.

### Break it

- Add hinted handoff: store writes for the down node and replay them when it returns.
- Add a delete without a tombstone and watch the value come back after a repair.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Running it

Watch latency at the 99th percentile, disk free space, pending compaction, hints waiting, repair age and the busiest partitions. Rehearse replacing a node and restoring from backup. Replication is not a backup: a delete is replicated too.

## Interview questions

### Basic

1. How do you choose which node holds a key?
2. What is a quorum?

### Intermediate

3. Why is an LSM tree good for writes?
4. What is a tombstone for?

### Senior and staff

5. Does `R + W > N` give strong consistency?
6. How do you handle concurrent writes?

### Scenario

7. A node was down for a week and rejoins. What can go wrong?

## Answer outlines

### 1. Placement

Consistent hashing with virtual nodes, replicas in different zones.

### 2. Quorum

The number of replicas that must answer for an operation to succeed.

### 3. LSM

Appends and batched sorted writes avoid random updates in place.

### 4. Tombstone

It records a delete so that an old copy cannot restore the value.

### 5. R + W

Not by itself: partial failures, concurrency and stand-in nodes break it.

### 6. Concurrency

Last write wins, version vectors or a leader, each with its cost.

### 7. Rejoin

Deleted data returns if tombstones have expired. Rebuild the node from healthy replicas.

## Quick recall

- Ring with virtual nodes.
- Three copies in three zones.
- Commit log, memtable, sorted files.
- Overlapping quorums are not magic.
- Replication is not backup.

Review after 1, 3, 7, 21 and 60 days:

1. Draw a write and a read with N=3.
2. Three ways replicas catch up?
3. Why can last write wins lose data?

## Wrapping up and further reading

Say what a client can see when a node is slow, down or back again. That answer matters more than the boxes.

Further reading:

- [Dynamo: Amazon's highly available key-value store](https://www.allthingsdistributed.com/files/amazon-dynamo-sosp2007.pdf)
- [Apache Cassandra: Dynamo-style architecture](https://cassandra.apache.org/doc/latest/cassandra/architecture/dynamo.html)
- [Amazon's summary of the 2015 DynamoDB disruption](https://aws.amazon.com/message/5467D2/)
