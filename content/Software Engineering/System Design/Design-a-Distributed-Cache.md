---
title: "Design a distributed cache"
date: 2026-12-29
tags: system-design, caching, redis, interview
---

Your database is at its limit, and most requests ask for the same small set of records. Keeping those in memory would help. But one machine does not have enough memory, and if it dies every request lands on the database at once. How do you build a cache from many machines?

The short answer: split the keys across nodes with a scheme that moves few keys when nodes change, keep replicas, evict what is not used and design for the moment the cache is empty or wrong.

## Why it matters

A distributed cache is a common design question by itself and a part of most others. Interviewers push on partitioning, invalidation and what happens when things fail.

This builds on [scalability building blocks](Scalability-Building-Blocks.md) and [estimation](Back-of-the-Envelope-Estimation.md).

## Requirements

Ask, then state your assumptions:

- **Operations:** `get`, `set` with a time to live, `delete`.
- **Scale:** say 1 million reads a second and 1 TB of hot data.
- **Latency:** around a millisecond within a region.
- **Consistency:** brief staleness is acceptable; say for how long.
- **Durability:** none required; the database is the source of truth.

### Estimate

1 TB of 1 KB values is about a billion entries. With about 48 GB usable per node, that is about 22 primary nodes, or 44 with one replica each. A million requests a second over 22 nodes is about 45,000 each, so **memory**, not throughput, sets the count. Add space for per-key overhead and growth.

## The high-level design

```mermaid
flowchart LR
    A["Application"] -->|"1. get"| R["Cache client or proxy"]
    R --> N1[("Node 1 + replica")]
    R --> N2[("Node 2 + replica")]
    R --> N3[("Node 3 + replica")]
    A -->|"2. on a miss"| DB[("Database")]
    A -->|"3. set with TTL"| R
```

This is **cache-aside**, the usual pattern.

| Pattern | How | Trade-off |
|---|---|---|
| Cache-aside | App reads cache, then database, then fills | Simple; first read is slow |
| Read-through | Cache fetches on a miss | Logic moves into the cache |
| Write-through | Write cache and database together | Fresher, slower writes |
| Write-behind | Write cache, save later | Fast, can lose data |

## Splitting the keys

`hash(key) % nodes` is simple, but adding one node moves almost every key, and the database receives all those misses.

**Consistent hashing** places nodes and keys on a ring; a key belongs to the next node clockwise. Adding a node takes only about its share of keys. Giving each node many **virtual points** evens out the load.

Some systems use a fixed number of **slots** instead: Redis Cluster has 16,384, and moving capacity means moving slots.

Who routes? A smart client (one hop, more complex clients), a proxy (simple clients, one more hop) or the nodes themselves redirecting.

## Memory: expiry and eviction

- **TTL** bounds how stale data can be. Add random jitter so keys do not expire together.
- Expired keys are removed when read and by background sampling.
- **LRU** evicts the least recently used; **LFU** the least often used. Real systems approximate both by sampling.

## Keeping it correct

After writing to the database, **delete** the cached key rather than setting it. One race remains:

1. A reader misses and reads the old value from the database.
2. A writer updates the database and deletes the key.
3. The reader now stores the old value.

The stale entry stays until the TTL. Always have a TTL; where it matters, store a version and refuse older ones, or delete again shortly after. Feeding invalidation from the database change log stops it depending on every writer remembering.

## When things go wrong

| Problem | What happens | Defence |
|---|---|---|
| Stampede | A popular key expires and many requests hit the database | Let one request load it; serve stale meanwhile |
| Avalanche | Many keys expire or a node dies | Jitter, replicas, limit database load |
| Hot key | One node takes most traffic | Small local cache, copies of the key |
| Penetration | Requests for keys that do not exist | Cache "not found" briefly, or a Bloom filter |
| Cold start | Empty cache after restart | Warm up, shift traffic gradually |

The question to ask: **can the database survive with the cache gone?** If not, the cache is critical infrastructure and needs protecting as such, with load shedding.

## Replication and failover

A primary copies to replicas, usually asynchronously, so a failover can lose recent writes. For a cache that is normally fine. In a network partition two nodes may both think they are primary; require a majority to promote one.

## Hands-on lab

Goal: measure key movement, stop a stampede and reproduce the stale read.

You need Python 3.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > cache.py <<'EOF'
import bisect, hashlib, threading, time
from collections import Counter

def h(text):
    return int(hashlib.md5(text.encode()).hexdigest()[:16], 16)

keys = [f"user:{i}" for i in range(100_000)]

def modulo(n):
    return {k: h(k) % n for k in keys}

def ring(n, points):
    marks = sorted((h(f"node{node}-{p}"), node) for node in range(n) for p in range(points))
    hashes = [m for m, _ in marks]
    return {k: marks[bisect.bisect(hashes, h(k)) % len(marks)][1] for k in keys}

def report(name, before, after):
    moved = sum(before[k] != after[k] for k in keys) / len(keys)
    load = Counter(before.values())
    print(f"{name:14} moved {moved:5.1%}   busiest node has {max(load.values()) / (len(keys) / 10):.2f} x average")

report("modulo", modulo(10), modulo(11))
for points in (1, 100):
    report(f"ring, {points} points", ring(10, points), ring(11, points))

def stampede(single_flight):
    cache, loads, lock = {}, [], threading.Lock()

    def load():
        loads.append(1)
        time.sleep(0.2)
        return "value"

    def get():
        if "k" in cache:
            return
        if single_flight:
            with lock:
                if "k" not in cache:
                    cache["k"] = load()
        else:
            cache["k"] = load()

    threads = [threading.Thread(target=get) for _ in range(50)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    print(f"single flight {single_flight!s:5}: database loads = {len(loads)}")

stampede(False)
stampede(True)

database, cache = {"price": 10}, {}
read = database["price"]          # reader misses and reads
database["price"] = 12            # writer updates
cache.pop("price", None)          # writer invalidates
cache["price"] = read             # slow reader fills the cache
print(f"database = {database['price']}, cache = {cache['price']}")
EOF
python3 cache.py
```

Expected: modulo moves about 90% of keys. A ring moves far fewer; with one point per node the load is very uneven, and with 100 it is close to even. Without single flight nearly all 50 threads hit the database; with it, one does. The last line shows the cache holding the old price.

The lock here works within one process. Across many servers you need a short lease in the cache itself.

### Break it

- Try 1,000 points per node and weigh the balance against the memory.
- Give the stale entry a version and reject the older write.
- Add an LRU limit and measure the hit rate with skewed traffic.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Running it

Watch hit rate, latency, memory use, evictions, connection count, replication lag and the busiest key. A falling hit rate shows up as database load soon after.

Secure it: a cache often holds personal data, so keep it on a private network with authentication and TLS, and never share keys across users by mistake.

## Where it shows up

- Memcached is commonly split across nodes by clients using consistent hashing.
- Redis Cluster uses hash slots with primary and replica nodes.
- Facebook's paper on scaling Memcache describes leases that address both stampedes and stale sets.
- The same ideas apply to [CDN caching](../../Networking/CDN-and-Edge-Cache-Keys-Invalidation-and-DDoS.md).

## Interview questions

### Basic

1. What is cache-aside?
2. LRU or LFU?

### Intermediate

3. Why consistent hashing?
4. Why delete rather than update the cache on write?
5. What is a cache stampede?

### Senior and staff

6. How do you handle one extremely hot key?
7. How would you keep caches in two regions consistent?

### Scenario

8. The cache cluster restarted and the database is overloaded. What do you do?

## Answer outlines

### 1. Cache-aside

The application checks the cache, loads from the database on a miss and stores the result.

### 2. LRU or LFU

LRU suits recency; LFU keeps steadily popular items through bursts of one-off reads.

### 3. Consistent hashing

Only a small share of keys moves when nodes join or leave.

### 4. Delete

Two concurrent writers can set values out of order; deleting lets the next read fetch the truth, though the read race remains.

### 5. Stampede

Many misses for one key at once. Coalesce, lease, refresh early.

### 6. Hot key

Detect it, cache it locally for a second or keep several copies and read one at random.

### 7. Two regions

Accept staleness, send invalidations from the database replication stream and set TTLs. Ask what staleness costs.

### 8. Restart

Protect the database first with rate limits and load shedding, then warm the cache and let traffic back gradually.

## Quick recall

- Cache-aside plus TTL.
- Ring or slots, not modulo.
- Delete on write; a race remains.
- One loader per key.
- Plan for the empty cache.

Review these after 1, 3, 7, 21 and 60 days:

1. How many keys move with modulo?
2. Describe the stale-set race.
3. What do virtual points do?
4. Name four failure modes.
5. What set the node count in the estimate?

## Wrapping up and further reading

Drawing a cache is easy. Say what happens when it is stale, hot or gone, because that is what the interview is about.

Further reading:

- [Scaling Memcache at Facebook (NSDI 2013)](https://www.usenix.org/conference/nsdi13/technical-sessions/presentation/nishtala)
- [Redis Cluster specification](https://redis.io/docs/latest/operate/oss_and_stack/reference/cluster-spec/)
- [Redis: key eviction](https://redis.io/docs/latest/develop/reference/eviction/)
