---
title: "Start here: the system design study order"
date: 2027-01-02
tags: system-design, roadmap, interview
---

There are many system design notes here, and they are not equally useful on day one. This page tells you which to read first, what each step gives you and how to know you are ready to move on.

The short answer: learn the method, then the building blocks, then data, then distribution and reliability, and only then practise full designs, easiest first.

## The path

```mermaid
flowchart TD
    A["1. Method and estimates"] --> B["2. Network and API basics"]
    B --> C["3. Building blocks"]
    C --> D["4. Data"]
    D --> E["5. Distributed systems"]
    E --> F["6. Warm-up designs"]
    F --> G["7. Core designs"]
    G --> H["8. Platform and infrastructure designs"]
```

Each step builds on the one before. If a design feels impossible, the gap is usually in steps 3 to 5, not in the design itself.

## 1. Method and estimates

| Read | You can |
|---|---|
| [How to approach a system design interview](How-to-Approach-a-System-Design-Interview.md) | Run the 45 minutes in order |
| [Back-of-the-envelope estimation](Back-of-the-Envelope-Estimation.md) | Turn users into requests a second and terabytes |

Ready when you can clarify a vague question and estimate its load in five minutes.

## 2. Network and API basics

| Read | You can |
|---|---|
| [What happens when you type a URL](../../Networking/OSI-and-TCP-IP-Models-and-What-Happens-When-You-Type-a-URL.md) | Follow a request end to end |
| [HTTP and caching](../../Networking/HTTP-1.1-HTTP-2-HTTP-3-and-Caching.md) | Explain headers, connections and caching |
| [Load balancing](../../Networking/Load-Balancing-Algorithms-Health-Checks-and-Draining.md) | Choose how traffic is spread |
| [CDN and edge](../../Networking/CDN-and-Edge-Cache-Keys-Invalidation-and-DDoS.md) | Decide what to serve from the edge |
| [API design](API-Design-REST-gRPC-Pagination-and-Idempotency.md) | Write endpoints, paginate and retry safely |

## 3. Building blocks

| Read | You can |
|---|---|
| [Scalability building blocks](Scalability-Building-Blocks.md) | Say when to add a cache, replica, shard or queue |

This is the most important single page. Read it twice.

## 4. Data

| Read | You can |
|---|---|
| [SQL vs NoSQL](../../Databases/SQL-vs-NoSQL.md) | Choose a database and defend it |
| [Storage engines and indexing](../../Databases/Storage-Engines-and-Indexing.md) | Explain why reads or writes are fast |
| [Transactions and isolation](../../Databases/Transactions-and-Isolation-Levels.md) | Name the anomaly you are preventing |
| [Replication](../../Databases/Replication.md) | Handle lag and failover |
| [Partitioning and sharding](../../Databases/Partitioning-and-Sharding.md) | Pick a shard key and handle hot spots |

## 5. Distributed systems and reliability

| Read | You can |
|---|---|
| [Distributed systems fundamentals](../Distributed%20Systems/Distributed-Systems-Fundamentals.md) | Reason about timeouts, clocks and partial failure |
| [Consistency, CAP and PACELC](../Distributed%20Systems/Consistency-Models-CAP-and-PACELC.md) | Say what a user may see |
| [Consensus and Raft](../Distributed%20Systems/Consensus-and-Raft.md) | Explain quorums and leader election |
| [Queues and streams](../Distributed%20Systems/Queues-Streams-and-Delivery-Semantics.md) | Handle duplicates, order and backpressure |
| [Distributed transactions](../Distributed%20Systems/Distributed-Transactions-Sagas-and-the-Outbox.md) | Keep several services consistent |
| [Reliability patterns](../../SRE/Reliability-Patterns.md) | Use retries, circuit breakers and load shedding |

## 6. Warm-up designs

Small enough to finish, and they teach ideas you reuse.

| Design | What it teaches |
|---|---|
| [URL shortener](Design-a-URL-Shortener.md) | The full method on a small problem |
| [Unique ID generator](Design-a-Unique-ID-Generator.md) | Coordination and clocks |
| [Rate limiter](Design-a-Rate-Limiter.md) | Shared counters and races |

## 7. Core designs

| Order | Design | Main idea |
|---|---|---|
| 1 | [Distributed cache](Design-a-Distributed-Cache.md) | Consistent hashing, invalidation |
| 2 | [Key-value store](Design-a-Key-Value-Store.md) | Quorums and storage engines |
| 3 | [Message queue](Design-a-Message-Queue.md) | Partitioned logs |
| 4 | [Notification system](Design-a-Notification-System.md) | Fan-out, retries, no duplicates |
| 5 | [News feed](Design-a-News-Feed.md) | Push against pull |
| 6 | [Chat system](Design-a-Chat-System.md) | Long-lived connections and ordering |
| 7 | [Search autocomplete](Design-Search-Autocomplete.md) | Precomputing for fast reads |
| 8 | [Web crawler](Design-a-Web-Crawler.md) | Queues, politeness and deduplication |
| 9 | [Object storage](Design-an-Object-Storage-System.md) | Durability and metadata |

## 8. Platform and infrastructure designs

For platform, DevOps and SRE roles these are where you can stand out.

| Design | Main idea |
|---|---|
| [Metrics and monitoring](Design-a-Metrics-and-Monitoring-System.md) | Time series and cardinality |
| [Logging pipeline](Design-a-Logging-Pipeline.md) | Ingestion, cost and backpressure |
| [Distributed job scheduler](Design-a-Distributed-Job-Scheduler.md) | Run each job, once if possible |
| [CI system](Design-a-CI-System.md) | Isolation and queueing |
| [Deployment platform](Design-a-Deployment-Platform.md) | Safe rollouts and rollback |
| [Multi-region active-active](Design-Multi-Region-Active-Active.md) | Conflicts and failover |
| [LLM serving platform](Design-an-LLM-Serving-Platform.md) | GPUs, batching and latency |

## How to practise a design

1. Before reading, try it on a blank page for 45 minutes.
2. Read the note and mark what you missed.
3. The next day, redraw the design from memory.
4. A week later, explain it aloud in ten minutes.

Reading alone feels like progress. Drawing from a blank page is what shows it.

## Still to be written

These are common enough to be worth adding next:

- File storage and sync, such as a shared drive
- Video streaming
- Payment system and ledger
- Proximity search, such as nearby drivers
- Ticket booking, where many people want one seat
- Top-K and ad click aggregation
