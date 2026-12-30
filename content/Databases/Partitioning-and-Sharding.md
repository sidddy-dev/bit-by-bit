---
title: "Partitioning and sharding"
date: 2026-12-29
tags: databases, sharding, partitioning, interview
---

One database server can no longer hold the data or take the writes. You split it across ten. A week later one of the ten is at 100% and nine are idle. What did the split get wrong?

The short answer: **partitioning** divides data by a **key**. The key decides whether load spreads evenly, which queries stay on one shard and how painful it is to add more. Choose it from the access patterns.

## Why it matters

"How would you shard this?" appears in almost every data heavy design. Interviewers want hot spots, cross-shard queries and resharding discussed.

This builds on [replication](Replication.md) and [the distributed cache design](../Software%20Engineering/System%20Design/Design-a-Distributed-Cache.md).

## The pieces involved

```mermaid
flowchart LR
    A["Application"] --> R["Router"]
    R -->|keys A to H| S1[("Shard 1")]
    R -->|keys I to P| S2[("Shard 2")]
    R -->|keys Q to Z| S3[("Shard 3")]
```

**Partitioning** splits a table, possibly on one server. **Sharding** spreads partitions across servers. Each shard is usually replicated.

| Strategy | Strength | Weakness |
|---|---|---|
| Range | Efficient range queries | Sequential keys all hit one shard |
| Hash | Even spread | Range queries touch every shard |
| Directory | Flexible placement | The lookup must be highly available |
| Geography or tenant | Locality, isolation | Uneven sizes |

## Choosing a key

A good key has many values, spreads reads and writes evenly, appears in most queries and keeps data used together on one shard.

A timestamp as a range key sends all new writes to one place. A tenant ID keeps a customer together, until one customer is huge.

### Hot spots

Split a hot key with a suffix and combine on read, cache it, or give a large tenant its own shard.

### What gets harder

Joins and transactions across shards, unique constraints, secondary lookups (local indexes need every shard; global indexes add write cost) and schema changes on many servers.

## Rebalancing

Use many more logical partitions than servers and move whole partitions. A safe migration: copy, keep in sync, verify, switch reads and writes, then remove the old copy.

Delay sharding while you can: indexes, caching, replicas and a bigger server are simpler.

## Hands-on lab

Goal: compare strategies on sequential keys and a heavy tenant.

You need Python 3.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > shards.py <<'EOF'
import hashlib
from collections import Counter

N = 4
h = lambda text: int(hashlib.sha256(text.encode()).hexdigest(), 16)

def by_range(order_id):
    return min(order_id // 25_000, N - 1)

def by_hash(key):
    return h(str(key)) % N

def show(name, shards):
    load = Counter(shards)
    print(f"{name:34}", [load[i] for i in range(N)])

new_orders = range(80_000, 90_000)
show("range on order id, newest writes", (by_range(i) for i in new_orders))
show("hash on order id, newest writes", (by_hash(i) for i in new_orders))

tenants = ["big"] * 6000 + [f"small-{i}" for i in range(4000)]
show("hash on tenant, one huge tenant", (by_hash(t) for t in tenants))
show("tenant plus suffix for the big one", (by_hash(f"{t}#{i % 8}" if t == "big" else t) for i, t in enumerate(tenants)))

moved = sum(h(str(i)) % 4 != h(str(i)) % 5 for i in range(10_000)) / 10_000
print(f"hash mod N, 4 to 5 shards: {moved:.0%} of keys move")
EOF
python3 shards.py
```

Expected: range partitioning sends every new order to one shard, hashing spreads them. A huge tenant overloads one shard until its key is split, which improves but may not fully even it. About 80% of keys move when the modulus changes.

### Break it

- Give the big tenant 64 suffixes and compare.
- Count how many shards "all orders for the big tenant" now touches.
- Use 1,024 logical partitions mapped to four servers and add a fifth.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| One shard hot | Skewed or sequential key | Change or split the key |
| Slow queries after sharding | Scatter to all shards | Include the key, add a lookup table |
| Duplicate values | Uniqueness only per shard | Global ID or a dedicated table |
| Resharding stalls | Copy slower than writes | Throttle and plan capacity |

## Production notes

- Watch size and load per shard.
- Automate schema changes.
- Plan split and merge before you need them.
- Back up consistently across shards.

## Interview questions

### Basic

1. Partitioning or sharding?
2. Range or hash?

### Intermediate

3. What makes a good shard key?
4. What is a hot partition?

### Senior and staff

5. Shard a messaging system.
6. Migrate a live database to shards without downtime.

### Scenario

7. One shard is at full load. What do you do?

## Answer outlines

### 1. Terms

Splitting data against splitting it across servers.

### 2. Choice

Range queries against even spread.

### 3. Key

High cardinality, even load, matches queries.

### 4. Hot partition

One partition takes a disproportionate share.

### 5. Messaging

By conversation, so history is local; handle very large groups and keep a user to conversations index.

### 6. Migration

Dual writes or change capture, backfill, compare, switch reads, then writes, with a way back.

### 7. Hot shard

Find the key, relieve with cache or limits, split or move partitions and fix the key design.

## Quick recall

- Key decides everything.
- Sequential keys hurt range shards.
- Cross-shard work is costly.
- Many logical partitions.
- Shard late.

Review these after 1, 3, 7, 21 and 60 days:

1. Why does `mod N` move most keys?
2. Three things that get harder?
3. How do you split a hot key?
4. Local or global secondary index?
5. Migration steps?

## Wrapping up and further reading

Write the five most frequent queries first. The shard key should serve them.

Further reading:

- [MongoDB: shard keys](https://www.mongodb.com/docs/manual/core/sharding-shard-key/)
- [Vitess: sharding](https://vitess.io/docs/reference/features/sharding/)
- [PostgreSQL: table partitioning](https://www.postgresql.org/docs/current/ddl-partitioning.html)
