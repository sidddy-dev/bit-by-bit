---
title: "Scalability building blocks: load balancers, caches, replication, sharding and queues"
date: 2026-12-29
tags: system design, scalability, load balancing, caching, sharding, replication, queues, interview
---

Your application runs happily on one server. Then traffic grows tenfold. The pages slow down, the database runs hot and one failed machine takes everything with it. What do you add first, and what does each addition cost you?

The short answer is that a handful of parts appear in almost every large design. A load balancer spreads requests, a cache avoids repeating work, replication keeps copies, sharding splits data that no longer fits, and a queue lets slow work happen later. Each solves one problem and creates another.

## Why it matters

These are the pieces you draw in a system design round, and the interviewer's real questions are about them: what happens when the cache is empty, when a copy is behind, or when one shard is far busier than the rest.

Start with [how to approach a system design interview](How-to-Approach-a-System-Design-Interview.md) and [back-of-the-envelope estimation](Back-of-the-Envelope-Estimation.md). The numbers tell you which of these parts you need.

## The pieces involved

```mermaid
flowchart TD
    U["Users"] --> CDN["Content delivery network"]
    CDN --> LB["Load balancer"]
    LB --> A["App servers, no local state"]
    A --> C["Cache"]
    A --> P["Database primary: writes"]
    P -- "replication" --> R["Read replicas"]
    A --> R
    A --> Q["Queue"]
    Q --> W["Workers"]
```

A request comes in through the content delivery network, which serves static files from near the user. The load balancer picks an app server. That server reads from the cache first, then from a replica, sends writes to the primary and puts slow work on a queue.

| Building block | Solves | Creates |
|---|---|---|
| Load balancer | One server is not enough, or fails | A component that must itself survive |
| Cache | Repeated expensive reads | Stale data |
| Replication | Read load and machine loss | Copies that lag |
| Sharding | Data or writes exceed one machine | Hard queries and rebalancing |
| Queue | Slow or bursty work | Delay and duplicate delivery |

## Scaling up and scaling out

Scaling up means a bigger machine. It is simple and keeps everything in one place, but there is a largest size and one machine is still one point of failure.

Scaling out means more machines. It goes much further, but they must share the work.

The key to scaling out app servers is that they keep no state of their own. Sessions, uploads and counters live in a shared store. Then any server can take any request, and losing one loses nothing but the requests in progress.

## Load balancers

A load balancer receives requests and passes each to one of several servers.

### Where it decides

A layer 4 balancer chooses using addresses and ports and passes connections through. A layer 7 balancer reads the request, so it can route by path or host, retry and handle TLS. See [TCP internals](../../Networking/TCP-Internals-Handshake-States-and-Congestion-Control.md) for why long-lived connections can stick to one server.

### How it chooses

| Method | How it works | Watch out for |
|---|---|---|
| Round robin | Each server in turn | Ignores how busy each one is |
| Least connections | The one with fewest in progress | A broken server that fails fast looks idle |
| Two random choices | Pick two at random, use the less busy | Nearly as good as checking all, far cheaper |
| Hashing on a key | Same key goes to the same server | A popular key overloads one server |

### Health checks

The balancer must stop sending to unhealthy servers. A shallow check asks whether the process answers. A deep check also tries dependencies. Deep checks are risky: if a shared database is slow, every server fails its check at once and the balancer removes them all. Decide what should happen then. Many balancers can fail open, sending traffic anyway.

When removing a server on purpose, drain it: stop new requests and let current ones finish.

### The balancer itself

Run more than one, across zones, with DNS, a floating address or anycast in front.

Behind a proxy, your server sees the proxy's address. The client address arrives in a header such as `X-Forwarded-For`. Clients can send that header themselves, and proxies usually append to it, so the leftmost value can be forged. For rate limits or access control, read from the right and skip your own trusted proxies.

## Caches

A cache keeps a copy of something expensive to compute or fetch, somewhere quicker.

### Cache-aside

This is the usual pattern. The application looks in the cache, and on a miss reads the database and stores the result.

```mermaid
sequenceDiagram
    participant A as App
    participant C as Cache
    participant D as Database
    A->>C: get user 42
    C-->>A: miss
    A->>D: read user 42
    D-->>A: data
    A->>C: set user 42, with expiry
```

| Pattern | What happens on a write | Trade-off |
|---|---|---|
| Cache-aside | Write the database, delete the cache entry | Simple, brief staleness possible |
| Write-through | Write cache and database together | Fresher, slower writes |
| Write-behind | Write cache now, database later | Fast, can lose data |

### Staleness

Every cache can be wrong for a while. Set an expiry even when you also delete on write, so mistakes heal. Decide how stale each kind of data may be. A product description can lag a minute. An account balance usually cannot.

### When it is full

Caches discard something, often the least recently used entry. Real traffic is uneven, so a small cache holding the popular items can serve most reads.

### Failure modes

- Stampede: a popular entry expires and many requests miss at once, all hitting the database. Let one request refresh while others wait or use the old value.
- Avalanche: many entries expire together. Add random variation to expiry times.
- Penetration: requests for things that do not exist always miss. Cache the "not found" for a short time.
- Hot key: one entry gets more traffic than a node can serve. Keep a copy in the app, or copy it to several nodes.

Watch the database load you would have without the cache. A system that only works at a 99% hit ratio has a hidden single point of failure.

## Replication

Replication keeps copies of data on several machines, for safety and to serve more reads.

```mermaid
flowchart LR
    W["Writes"] --> L["Leader"]
    L --> F1["Follower"]
    L --> F2["Follower"]
    F1 --> R["Reads"]
    F2 --> R
```

| Choice | Meaning | Trade-off |
|---|---|---|
| Synchronous | Wait for the copy before confirming | No loss on failover, slower and may stall |
| Asynchronous | Confirm, then copy | Fast, recent writes can be lost |
| Single leader | One place takes writes | Simple, leader limits write rate |
| Multiple leaders | Several take writes | Conflicts to resolve |
| Leaderless with quorums | Write to and read from several | Tunable, more complex |

With `N` copies, writing to `W` and reading from `R`, choosing `W + R` greater than `N` means every read set overlaps every write set.

### Replication lag

With asynchronous copies, a user can save a change, reload and not see it. The usual fix is to read from the leader for a short time after that user writes, or to ask a replica only once it has caught up to their write.

### Failover

When the leader dies, a follower is promoted. The dangers are losing writes that had not been copied, and two nodes both believing they lead, called split brain. Systems use majority votes so that only one side can win, and fencing so an old leader cannot keep writing.

## Sharding

Sharding, or partitioning, splits data across machines, each holding a part. Replication copies the same data. Sharding divides it. Large systems do both.

### Choosing the shard key

| Method | Good at | Weak at |
|---|---|---|
| Range of keys | Range queries | Hot spots, such as today's date |
| Hash of the key | Even spread | Range queries touch every shard |
| Lookup table | Moving keys freely | The table must be fast and reliable |

A good key has many distinct values, spreads load evenly and matches the most common query. For a messaging app, the conversation ID keeps one conversation together. A very busy conversation is still one hot shard.

### Adding shards

With `hash(key) % servers`, changing the number of servers moves almost every key. Consistent hashing places servers on a ring, and each key belongs to the next server clockwise. Adding one moves only about its share. Giving each server many points on the ring, called virtual nodes, evens out the load.

```mermaid
flowchart LR
    K["Hash the key"] --> P["Position on the ring"]
    P --> S["Walk clockwise to the next server point"]
```

The costs are real: joins and transactions across shards are hard, and moving data while serving traffic needs care. Shard late, but choose your keys early.

## Queues

A queue holds work until a worker is ready.

```mermaid
flowchart LR
    API["API: accept and reply"] --> Q["Queue"] --> W["Workers"] --> D["Email, images, reports"]
    Q -- "keeps failing" --> DL["Dead letter queue"]
```

It hides slow work from the user, absorbs bursts and lets each side scale separately.

- Delivery is usually at least once, so the same message can arrive twice. Make processing safe to repeat.
- Order is normally kept only within one partition.
- A queue does not add capacity. If work arrives faster than it is done for long, it grows until something breaks. See [stacks and queues](../Algorithms/Stacks-Queues-and-Monotonic-Stacks.md) for a real example.

## Putting it together

Add a part when a number or a failure tells you to, not before.

| Stage | Signal | Add |
|---|---|---|
| One server | Starting out | Backups and monitoring |
| Separate database | App and database compete | A second machine |
| Several app servers | CPU limits, or no tolerance for failure | Load balancer, shared sessions |
| Caching | Same reads repeat | Cache, content delivery network |
| Read replicas | Read load or failover need | Replicas, handle lag |
| Background work | Slow requests, bursts | Queue and workers |
| Shards | Writes or size exceed one primary | Partitioning |

In an interview, walk through this order and say what forces each step.

## Common mistakes

### Adding everything at once

Wrong: opening an interview with shards, queues and three caches. Right: start simple and add each part for a stated reason.

### Sessions in server memory

Wrong: users are logged out when a server restarts, or must stick to one server. Right: keep state in a shared store.

### Caching without an expiry

A missed invalidation then stays wrong for ever. Set an expiry.

### Treating replicas as backups

A bad delete is copied to every replica at once. You still need backups, and you need to test restoring them.

### Picking a shard key by habit

Wrong: sharding by creation date, so all new writes hit one shard. Right: choose a key from the main queries and the spread of values.

### Believing a queue fixes overload

It only delays it. Set a limit and decide what happens there.

## Hands-on lab

Goal: see for yourself how balancing methods differ, how many keys move when you add a server and how a cache stampede happens.

You need Python 3. Everything is a simulation: nothing is installed or changed.

### Compare balancing methods

Save as `balance.py`. Ten servers receive requests, and 1 in 20 requests is ten times slower than the rest:

```python
import random
from collections import deque

def round_robin(number, queues, rng):
    return number % len(queues)

def pure_random(number, queues, rng):
    return rng.randrange(len(queues))

def two_choices(number, queues, rng):
    a, b = rng.sample(range(len(queues)), 2)
    return a if len(queues[a]) <= len(queues[b]) else b

def least_connections(number, queues, rng):
    return min(range(len(queues)), key=lambda i: len(queues[i]))

def simulate(choose, servers=10, requests=20_000):
    rng, picker = random.Random(1), random.Random(2)
    queues = [deque() for _ in range(servers)]  # finish times
    latencies, now = [], 0.0
    for number in range(requests):
        now += rng.expovariate(8.0)  # about 8 arrivals a second
        work = 5.0 if rng.random() < 0.05 else 0.5
        for queue in queues:
            while queue and queue[0] <= now:
                queue.popleft()
        queue = queues[choose(number, queues, picker)]
        finish = (queue[-1] if queue else now) + work
        queue.append(finish)
        latencies.append(finish - now)
    latencies.sort()
    p99 = latencies[int(len(latencies) * 0.99)]
    print(f"{choose.__name__:<18} median {latencies[len(latencies) // 2]:.2f}s  p99 {p99:.2f}s")

for method in (pure_random, round_robin, two_choices, least_connections):
    simulate(method)
```

Guess the order of the four before you run it. Then raise the arrival rate from 8 to 12 and see which method suffers first.

### Move keys

Save as `hashing.py`:

```python
import bisect
import hashlib
from collections import Counter

def position(text):
    return int(hashlib.sha256(text.encode()).hexdigest()[:16], 16)

def modulo(key, servers):
    return servers[position(key) % len(servers)]

class Ring:
    def __init__(self, servers, points=100):
        self.ring = sorted((position(f"{s}#{i}"), s) for s in servers for i in range(points))
        self.positions = [value for value, _ in self.ring]

    def lookup(self, key):
        index = bisect.bisect(self.positions, position(key)) % len(self.ring)
        return self.ring[index][1]

keys = [f"user-{n}" for n in range(100_000)]
old = [f"server-{n}" for n in range(10)]
new = old + ["server-10"]

print("modulo moved", sum(modulo(k, old) != modulo(k, new) for k in keys))
before, after = Ring(old), Ring(new)
print("ring moved  ", sum(before.lookup(k) != after.lookup(k) for k in keys))

for points in (1, 10, 100, 1000):
    ring = Ring(new, points)
    load = Counter(ring.lookup(k) for k in keys)
    print(f"{points:>4} points: busiest server has {max(load.values()) / (len(keys) / len(new)):.2f}x its share")
```

Expected: modulo moves about 91,000 of the 100,000 keys. The ring moves about 7,700, in the region of the new server's share of 1 in 11. More points give a more even spread.

### Cause a stampede

Save as `stampede.py`:

```python
import threading
import time

calls = 0
calls_lock = threading.Lock()
refresh_lock = threading.Lock()
cache = {}

def slow_database():
    global calls
    with calls_lock:
        calls += 1
    time.sleep(0.2)
    return "value"

def naive():
    if "key" not in cache:
        cache["key"] = slow_database()

def one_refresh():
    if "key" not in cache:
        with refresh_lock:
            if "key" not in cache:  # someone may have filled it while we waited
                cache["key"] = slow_database()

for function in (naive, one_refresh):
    cache.clear()
    calls = 0
    threads = [threading.Thread(target=function) for _ in range(50)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    print(function.__name__, "database calls:", calls)
```

Expected: about 50 calls for the first and 1 for the second. The lock works inside one process. Across many servers you need a shared lock or request coalescing in the cache layer.

### Break it

This follows the cache-aside rules and still ends up wrong. Save as `race.py`:

```python
database = {"price": 100}
cache = {}

def reader():
    if "price" not in cache:
        value = database["price"]
        yield  # a pause: a slow network or a busy process
        cache["price"] = value

def writer():
    database["price"] = 120
    cache.pop("price", None)

slow_read = reader()
next(slow_read)      # the reader has the old value
writer()             # the price changes and the cache is cleared
next(slow_read, None)  # the reader finishes
print("database", database["price"], "cache", cache["price"])
```

Run it, explain the order of events and then design a fix. One approach stores a version number with each value and refuses to overwrite a newer one, including after a delete. An expiry limits how long the damage lasts, but does not prevent it.

### Cleanup

Delete the four files.

## A real incident: 43 seconds, then a day of repair at GitHub

GitHub published a detailed analysis of 21 to 22 October 2018.

What happened: at 22:52 UTC, maintenance on optical equipment broke the link between an East Coast network hub and the main East Coast data center for 43 seconds. The tool managing MySQL failover could still form a majority from other sites, and promoted database primaries on the West Coast.

```mermaid
flowchart LR
    P["43 second network break"] --> F["Primaries moved to the West Coast"]
    F --> D["Each coast has writes the other lacks"]
    D --> S["No safe quick way back"]
```

Impact: service was degraded for 24 hours and 11 minutes. The East Coast had some writes that never reached the West, so switching back was unsafe. Applications in the East now faced a cross-country delay on each database call. GitHub reported that no user data was ultimately lost, though some writes needed manual reconciliation. One busy cluster had 954 such writes.

Response: the team chose to protect data over speed. They paused webhooks and site builds, restored from backups, rebuilt replication and then worked through the queued jobs. Restores took hours, and replicas caught up more slowly than a straight-line estimate predicted, partly because daytime traffic added writes. About 200,000 queued webhook payloads had outlived a time limit and were dropped before the team noticed and raised it.

Prevention: among other steps, GitHub said it would stop the failover tool from promoting primaries across regions.

Lessons:

- Automatic failover did what it was configured to do. The application could not live with the result.
- Know what data is lost or stranded when you promote a lagging copy.
- Test restores and time them. Recovery time is part of the design.
- Messages waiting in a queue can expire during an outage.

Source: [GitHub: October 21 post-incident analysis](https://github.blog/news-insights/company-news/oct21-post-incident-analysis/).

## Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| One server much busier | Sticky or long-lived connections, or a hot key | Requests per server, connection age |
| All servers marked unhealthy | Deep health check on a shared dependency | What the check tests |
| Database spike at regular times | Entries expiring together | Expiry times and hit ratio |
| Users do not see their own change | Replica lag | Lag metric, read routing |
| Old data never goes away | Missed or raced invalidation | Expiry and versioning |
| One shard is full or hot | Poor shard key | Size and traffic per shard |
| Queue keeps growing | Consumers too slow or failing | Age of oldest message, errors |
| Same action happens twice | Redelivery or retry | Idempotency |

## At scale

### Failures spread

When one part slows, callers wait, hold resources and retry. The load on the struggling part rises just when it can bear least. Defences:

- Timeouts on every call.
- Retries with backoff, jitter and a budget, so they cannot multiply without limit.
- Circuit breakers that stop calling a failing dependency for a while.
- Load shedding: reject low priority work early.

### Capacity with a failure in it

Plan for losing a zone while at peak. Include what happens to the database when the cache is restarted empty. A cold cache often needs traffic brought back gradually.

### Multiple regions

| Shape | You gain | You pay |
|---|---|---|
| One region, several zones | Simplicity, low latency between copies | A region outage stops you |
| Active and passive regions | Recovery option | Idle capacity, lag, failover that must be practised |
| Active in several regions | Low latency and resilience | Conflicts, or slow cross-region writes |

### What a staff engineer watches

- Latency percentiles, not only averages, per server and per shard.
- Cache hit ratio together with database load.
- Replication lag, and whether failover would lose data.
- Queue age and dead letter count.
- Skew: the busiest shard against the average.

## Interview questions

Answer each out loud, with a diagram, before reading the outlines.

### Basic

1. What is the difference between scaling up and scaling out?
   - Follow-up: what makes a service easy to scale out?
2. How does a load balancer choose a server?
   - Follow-up: how does it know a server is broken?

### Intermediate

3. Explain cache-aside and how you keep it fresh.
   - Follow-up: can it still serve old data for ever?
4. What is the difference between replication and sharding?
   - Follow-up: a user cannot see the comment they just posted. Why?
5. Why use consistent hashing?

### Senior and staff

6. Choose a shard key for a chat application.
   - Follow-up: one group has a million members. What now?
7. The cache cluster restarts empty at peak. What happens and how do you prevent an outage?
8. How would you design database failover, and what can go wrong?
9. A dependency is slow. How do you stop it taking down the whole system?

### Live problem

10. "Our read-heavy service is at its database limit and traffic will triple in a month." Propose a plan.

## Answer outlines

### 1. Up and out

A bigger machine against more machines. Stateless servers with shared state are easy to scale out. Databases are harder because data must be copied or divided.

### 2. Choosing a server

Round robin, least connections, two random choices or hashing. Health checks, passive error tracking and draining handle failures. Beware deep checks on shared dependencies.

### 3. Cache-aside

Read the cache, fall back to the database and fill. Delete on write and set an expiry. A slow reader can write an old value after the delete, so use versions where that matters. With an expiry it cannot last for ever.

### 4. Replication and sharding

Replication copies the same data, sharding divides it. The missing comment suggests a lagging replica: read from the leader after a write, or wait for the replica to catch up.

### 5. Consistent hashing

Adding or removing a server moves only about its share of keys instead of most of them. Virtual nodes even out the load.

### 6. Chat shard key

Conversation ID keeps a conversation and its order together. A huge group becomes hot, so split it by time bucket or sub-partition, separate delivery from storage and treat very large groups differently.

### 7. Empty cache

The database receives the full read load and may fail. Prevent it with replicated cache nodes, request coalescing, warming important keys, limiting the rate of misses, serving stale data and admitting traffic gradually.

### 8. Failover

Decide synchronous or not from how much loss is acceptable. Use a majority to elect, fence the old leader, keep promotion within what the application can tolerate and rehearse it. Risks are lost writes, split brain, a flapping election and clients still pointing at the old leader.

### 9. Slow dependency

Timeouts, limited retries, circuit breakers, separate resource pools so one dependency cannot use every thread, a fallback or degraded answer and shedding.

### 10. Tripling reads

Measure first: which queries, hit ratio potential and write share. Fix slow queries and indexes, add caching with a stampede plan, add read replicas with lag handling, then consider a bigger primary. Load test at more than three times, and keep a way to shed load. Sharding is a longer project, so start it only if writes or size demand it.

## Quick recall

- Stateless app servers, shared state.
- Balancers choose, health check and drain.
- Every cache can be stale: set an expiry.
- Replication copies, sharding divides.
- Consistent hashing moves only a share.
- Queues delay overload, they do not remove it.
- Timeouts, backoff and shedding stop failures spreading.

Review these after 1, 3, 7, 21 and 60 days:

1. What problem does a load balancer create?
2. Why can least connections favour a broken server?
3. Name three cache failure modes.
4. What does `W + R > N` give you?
5. What is split brain?
6. What happens with `hash % n` when `n` changes?
7. Why must queue consumers be safe to run twice?
8. Why could GitHub not simply switch back to the East Coast?

## Wrapping up and further reading

Each building block is an answer to a specific pressure. In a design, name the pressure, add the block and then say what can now go wrong. That last step is what separates a senior answer from a diagram full of boxes.

Further reading:

- [Google SRE book: load balancing at the frontend](https://sre.google/sre-book/load-balancing-frontend/)
- [Google SRE book: addressing cascading failures](https://sre.google/sre-book/addressing-cascading-failures/)
- [Amazon Builders' Library: caching challenges and strategies](https://aws.amazon.com/builders-library/caching-challenges-and-strategies/)
- [Amazon Builders' Library: implementing health checks](https://aws.amazon.com/builders-library/implementing-health-checks/)
- [MDN: X-Forwarded-For](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/X-Forwarded-For)
- [GitHub: October 21 post-incident analysis](https://github.blog/news-insights/company-news/oct21-post-incident-analysis/)
