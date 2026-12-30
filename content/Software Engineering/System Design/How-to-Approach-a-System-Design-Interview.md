---
title: "How to approach a system design interview"
date: 2026-12-29
tags: system design, architecture, scalability, reliability, interview
---

"Design a service that lets people share text through a link." The interviewer stops talking and waits. There is no single right answer and the problem is deliberately vague. Where do you start, and what are they looking for?

The short answer is that they want to see how you turn a vague request into a design you can defend. You agree what the system must do, work out roughly how big it is, sketch the simplest design that meets those needs, then look hard at the parts that would break. The diagram matters less than the reasons behind it.

## Why it matters

System design rounds are a major signal for level. For platform, reliability and infrastructure roles the questions often lean towards operations: how you deploy it, what fails, how you know and how you recover. The same routine works for writing a real design document.

Useful background in this notebook: [distributed systems](../Distributed%20Systems/Distributed-Systems-Fundamentals.md), [rate limiting](Design-a-Rate-Limiter.md) and [complexity analysis](../Algorithms/Complexity-Analysis-and-the-Coding-Interview-Approach.md). Later articles in this track cover estimation, the building blocks and specific designs in depth.

## The approach at a glance

```mermaid
flowchart TD
    R["1. Requirements: what and how well"] --> E["2. Estimates: how big"]
    E --> A["3. API and data model: the contract"]
    A --> H["4. High-level design: the simplest thing that works"]
    H --> D["5. Deep dives: the hard parts"]
    D --> F["Failures, bottlenecks and trade-offs"]
    F -->|"new constraint from the interviewer"| R
```

The steps run in order, but it is a loop rather than a straight line. The interviewer may add a constraint, such as "now it must work across two regions", and you go back and adjust.

A workable plan for a 45 minute round:

| Time | Step |
|---|---|
| 0 to 7 minutes | Requirements |
| 7 to 12 | Estimates |
| 12 to 17 | API and data model |
| 17 to 28 | High-level design |
| 28 to 42 | Deep dives and failures |
| 42 to 45 | Summary and your questions |

Say the plan at the start: "I'd like to agree requirements, do a rough estimate, sketch the design and then go deeper. Does that suit you?" It shows control and lets the interviewer steer you.

## Step 1: requirements

There are two kinds. Functional requirements say what the system does. Non-functional requirements say how well it must do it: speed, availability, durability, consistency, security and cost.

For the text sharing service, you might agree:

- Functional: create a paste and get a link, read a paste by its link, optional expiry time.
- Out of scope: editing, user accounts, search.
- Non-functional: reads are far more common than writes, reads should feel instant, a saved paste must not be lost, and links should not be guessable.

Writing down what is out of scope is as useful as writing what is in.

### Questions that change the design

- Who uses it, and how many?
- How many reads for each write?
- How large is one item?
- Must a reader see a write immediately?
- What is worse here: being unavailable or showing old data?
- How long is data kept? Are there legal limits on where it lives?

### Make quality measurable

"Fast" and "reliable" cannot be designed for. "99% of reads finish within 200 ms" and "99.9% availability" can. Availability targets turn into an allowance for downtime:

| Availability | Downtime per year |
|---|---|
| 99% | About 3.7 days |
| 99.9% | About 8.8 hours |
| 99.99% | About 53 minutes |
| 99.999% | About 5 minutes |

Each extra nine usually costs much more than the last. When parts are needed one after another, their availabilities multiply: three components at 99.9% give about 99.7% together. Two redundant copies at 99% give 99.99%, but only if they fail independently, which shared power, networks or bad configuration often prevent.

## Step 2: estimates

The point of estimating is to make decisions, not to be precise. Round hard and say your assumptions.

Assume 10 million new pastes a month, 10 reads per write, 10 KB per paste, peaks of five times the average and five years of storage.

| Quantity | Working | Result |
|---|---|---|
| Writes per second | 10 million divided by about 2.6 million seconds | About 4, peak 20 |
| Reads per second | 10 times the writes | About 40, peak 200 |
| Peak read bandwidth | 200 times 10 KB | About 2 MB per second |
| New data per month | 10 million times 10 KB | 100 GB |
| Five years | 100 GB times 60 | 6 TB |
| With three copies | 6 TB times 3 | 18 TB |
| Items after five years | 10 million times 60 | 600 million |

Now use the numbers out loud. Two hundred reads a second is modest, so a few application servers are enough, and you need more than one for availability rather than load. Six terabytes of text is large for one database table but ordinary for object storage. Nothing here justifies sharding on day one.

A day has 86,400 seconds, so 1 million requests a day is about 12 a second.

Rough speeds worth knowing, as orders of magnitude only: reading main memory takes about 100 nanoseconds, a random read from an SSD about 100 microseconds, a round trip within a data center under a millisecond, and a round trip across a continent or ocean tens to hundreds of milliseconds.

## Step 3: API and data model

The API is the contract. A few endpoints are enough.

```text
POST /pastes
  body:    { "content": "...", "expires_in_seconds": 86400 }
  header:  Idempotency-Key: <client generated value>
  returns: 201 { "id": "Ab3xK9pQ", "url": "https://paste.example/Ab3xK9pQ" }

GET /pastes/{id}
  returns: 200 { "content": "...", "created_at": "..." }
           404 if unknown or expired
           429 if the caller is over the rate limit
```

The idempotency key lets a client retry a timed out request without creating two pastes. The server stores the key with the result and returns the same answer for a repeat.

For data, start from how it will be read and written.

| Field | Notes |
|---|---|
| `id` | Primary key, random, 8 characters |
| `created_at`, `expires_at` | For expiry |
| `size`, `storage_key` | Where the content lives |
| `owner_ip_hash` | For abuse handling |

The access pattern is almost always "get one record by ID". That suits a key-value store or a relational database with that primary key. Say what would change your choice: joins and transactions favour relational, very high write volume with simple lookups favours a distributed key-value store.

Keep the content itself in object storage and only its location in the database. Databases are a costly place for large blobs, and backups and replication get slower as they grow.

### Choosing the ID

Eight random characters from letters and digits give `62^8`, about 218 trillion possibilities. With 600 million pastes, the chance that a new ID is already taken is about 3 in a million. Enforce uniqueness in the database and retry on conflict. Use a cryptographically secure random generator, so that links cannot be predicted. A simple counter would never collide but would let anyone read every paste by counting.

## Step 4: high-level design

Draw the smallest design that meets the requirements, then walk through one write and one read.

```mermaid
flowchart LR
    U["Client"] --> LB["Load balancer"]
    LB --> API["API servers, stateless, at least 2"]
    API --> C["Cache"]
    API --> DB[("Metadata database with a replica")]
    API --> OS[("Object storage for content")]
    J["Expiry job"] --> DB
    J --> OS
```

The load balancer spreads requests across identical API servers. They keep no state of their own, so any one can be replaced. The cache holds popular pastes. The database holds metadata, and object storage holds the text. A background job removes expired data.

```mermaid
sequenceDiagram
    participant U as Client
    participant A as API server
    participant O as Object storage
    participant D as Database
    participant C as Cache
    U->>A: POST /pastes
    A->>O: store content
    A->>D: insert metadata
    A-->>U: 201 with the link
    U->>A: GET /pastes/id
    A->>C: look up id
    alt cache hit
        C-->>A: metadata and content
    else cache miss
        A->>D: read metadata
        A->>O: read content
        A->>C: fill cache
    end
    A-->>U: 200 with content
```

The order of the write matters. Content is stored before the metadata that points to it. If the server dies between the two, you get an orphaned object that a cleanup job can delete. The other order would leave a link that points to nothing.

## Step 5: deep dives, failures and trade-offs

This is where levels separate. Pick the two or three hardest parts, or ask which the interviewer cares about.

### Ask "what if this fails?" of every box

| Failure | What happens | Response |
|---|---|---|
| One API server | Requests in flight fail | Health checks remove it, clients retry safely |
| Cache | All reads hit the database and storage | Size them for it, or limit load, and warm the cache gradually |
| Database primary | Writes stop | Fail over to a replica, keep serving cached reads |
| Object storage errors | Some reads and writes fail | Timeouts, retries with backoff, clear error |
| Whole region | Everything stops | Decide whether the requirements justify a second region |
| Bad deployment | Errors everywhere at once | Gradual rollout and fast rollback |

Retries need care. Use timeouts, a small number of attempts, growing delays with random jitter, and only for operations that are safe to repeat. Otherwise retries multiply the load on a struggling system.

### Consistency

With replicas and caches, a reader may see old data. Say where that is acceptable. Here a paste never changes after creation, which makes caching easy. The one trap is reading a new paste from a replica that has not received it yet, so a miss on a replica should be checked on the primary, or new pastes should be put in the cache on write. Expiry is the other: check `expires_at` on every read, including cached ones.

### Scaling, when the numbers change

Suppose reads grow a thousand times, to 200,000 a second. Add a content delivery network in front for public pastes, grow the cache, add read replicas and only then partition the metadata by ID. Random IDs spread evenly across partitions. One very popular paste is still a hot spot, which the network edge and the cache absorb.

### Operating it

- Metrics: request rate, errors, latency percentiles and saturation for each component, plus cache hit ratio.
- Alerts tied to what users feel, such as the error rate and latency of reads.
- Backups that you have restored at least once, with a stated limit on lost data (recovery point) and on time to recover (recovery time).
- Limits on paste size and request rate, and a way to take down abusive content.

### State trade-offs as pairs

"I chose a single primary with replicas. Writes are simple and consistent. The cost is a short write outage during failover, which is acceptable at 99.9%." That shape, choice, benefit, cost and why it is acceptable, is what interviewers listen for.

## Common mistakes

### Drawing before asking

Wrong: starting with boxes in the first minute. Right: agree what is being built and what is out of scope.

### Naming products instead of needs

Wrong: "I'll use Kafka." Right: "Writes arrive in bursts and can be processed later, so I want a durable queue. Kafka is one option, and here is why I would or would not pick it."

### Designing for a scale nobody asked for

Sharding, many microservices and multiple regions for 200 requests a second suggest that you did not use your estimates.

### Estimating and then ignoring the result

Every number should lead to a sentence that starts with "so".

### Only the happy path

If you never say what fails, the interviewer has to ask, and that counts against you more for senior roles.

### A monologue

Check in at each step. Hints are help, so take them.

### Freezing on an unknown

Say what you know, state an assumption and move on: "I haven't run that database. I'd expect it to offer X, and if it doesn't, I'd do Y."

## Hands-on practice

Goal: run the routine once under time pressure, then find the flaws in a weak design. You need paper or a drawing tool and a timer. Recording yourself helps.

### Part 1: a timed design

Spend 45 minutes on: "Design a service that lets users upload a profile photo and see it at several sizes." Follow the five steps and speak out loud.

### Part 2: score yourself

Give one point for each:

- Listed functional and non-functional requirements and something out of scope.
- Stated assumptions and estimated traffic and storage.
- Used a number to make a decision.
- Defined the API and the main data.
- Walked through one write and one read.
- Named at least three failures and responses.
- Explained two trade-offs with their costs.
- Said what you would monitor.
- Finished within the time.

Seven or more is a solid run. Repeat the same question a few days later and compare.

### Break it

Review this design for the same photo service and find at least five problems:

```mermaid
flowchart LR
    U["Client"] --> S["One server"]
    S -->|"resizes during the upload request"| S
    S --> D[("One database holding the photo bytes")]
    S -->|"waits for the email provider before replying"| E["Email provider"]
```

For each problem, say what the user would see, how you would detect it and what you would change. Then say which to fix first.

## A real incident: GitHub, October 2018

This comes from GitHub's public analysis. It is a clear example of why "what happens when the network splits?" belongs in every design.

Symptom: GitHub's service was degraded for 24 hours and 11 minutes. Users saw out of date and inconsistent information, and for most of that time webhooks and Pages builds were not processed.

Trigger: on 21 October at 22:52 UTC, maintenance on network equipment cut the link between the US East Coast network hub and the primary East Coast data center for 43 seconds.

Root cause: GitHub used a tool, Orchestrator, to manage MySQL failover automatically. During the split, the nodes that could still reach each other formed a majority and promoted databases on the West Coast to primary. It did what it was configured to do, but the applications could not cope with the extra latency of a cross-country primary. Both sites also held writes that the other lacked, so switching back was not safe.

```mermaid
sequenceDiagram
    participant A as Applications in the East
    participant E as East Coast primary
    participant W as West Coast database
    Note over E,W: network link lost for 43 seconds
    W->>W: promoted to primary automatically
    A->>W: new writes go West
    Note over E,W: each side now has writes the other does not
```

Detection: monitoring alerts began at 22:54. By 23:02 responders saw that database clusters were arranged in an unexpected way.

Response: they locked deployments, paused some background processing and chose to protect data over speed of recovery, restoring from backups and replaying queued work. The analysis says no user data was lost, although a few seconds of writes needed manual reconciliation.

Follow-up actions: stop automatic promotion of primaries across regions, report status for each component, work towards serving from several data centers, and test failure assumptions with fault injection.

Lessons for a design round:

- Automatic failover is a trade-off, not a free improvement. Say when it should act.
- A short fault can cause a long recovery when data diverges.
- Decide in advance whether consistency or availability wins.
- Redundancy helps only if the applications work in the failed-over shape.

Source: [GitHub: October 21 post-incident analysis](https://github.blog/news-insights/company-news/oct21-post-incident-analysis/).

## Troubleshooting your interview

| Symptom | Likely cause | What to do |
|---|---|---|
| Fifteen minutes gone and still on requirements | Too many small questions | State assumptions and ask only what changes the design |
| You do not know where to start the diagram | No API or data flow yet | Follow one write from the client |
| The design keeps growing | Solving problems nobody raised | Return to the requirements and estimates |
| Interviewer keeps asking "why?" | Choices without reasons | Give choice, benefit and cost |
| Interviewer redirects you | They want signal on another part | Follow, and park your topic aloud |
| You find a flaw in your own design | Normal | Say it, explain the fix |
| Time runs out before failures | No time plan | Mention top risks at the high-level design stage |

## What senior and staff answers add

Expectations differ between companies and teams, so treat this as a guide.

| Level | Typically expected |
|---|---|
| Mid level | A working design with sensible components, with some prompting |
| Senior | Drives the discussion, goes deep on hard parts, covers failures and trade-offs unprompted |
| Staff | Questions the problem itself, connects the design to cost, teams and migration, and plans how it evolves |

Things that lift an answer:

- Migration: how you get from the current system to the new one without downtime, and how you roll back.
- Cost: which part dominates the bill, and a cheaper option with its downside.
- Ownership: who operates each part and what happens at night.
- Evolution: what you would build first, and what signal would tell you to change it.
- Security and privacy by design: authentication, encryption, data retention and abuse.
- Blast radius: how to stop one bad customer, release or region from affecting everyone.

## Interview questions

Answer each out loud before reading the outlines.

### Basic

1. What is the difference between functional and non-functional requirements?
   - Follow-up: give a measurable version of "it should be reliable".
2. Why estimate at all?
   - Follow-up: how many requests per second is 1 million a day?

### Intermediate

3. Why should application servers be stateless?
   - Follow-up: where does the state go?
4. When would you add a cache, and what new problems does it bring?
   - Follow-up: the cache restarts empty at peak. What happens?
5. A client times out while creating something. Is it safe to retry?
   - Follow-up: design the server side so that it is.

### Senior and staff

6. Should database failover be automatic?
   - Follow-up: across regions?
7. Your design needs 99.99% but depends on a service that offers 99.9%. What do you do?
   - Follow-up: who do you need to talk to?
8. How would you move a running system to a new database without downtime?
   - Follow-up: how do you roll back halfway through?

### Live problem

9. "Reads of popular items became slow after the last release, and the database is at full CPU." Walk through how you would investigate and stabilise it.

## Answer outlines

### 1. Two kinds of requirement

What it does versus how well. "99.9% of read requests succeed over 30 days, and 99% of them finish within 200 ms."

### 2. Why estimate

To decide between designs, such as one database or partitions. About 12 requests a second on average, with peaks several times higher.

### 3. Stateless servers

Any server can handle any request, so you can add, remove or replace them. State goes into databases, caches, object storage or signed tokens held by the client.

### 4. Caching

Add one when the same data is read repeatedly and some staleness is acceptable. It brings invalidation, inconsistency and a new dependency. An empty cache sends the full load to the database, so limit concurrency, let only one request per key refill, and warm it gradually.

### 5. Retrying

Only if the operation is idempotent. Accept an idempotency key, record it with the result in the same transaction as the write, and return the stored result on a repeat. Retry with backoff and jitter.

### 6. Automatic failover

Within a region, often yes, with care to avoid two primaries, using a majority and fencing the old one. Across regions, consider latency and replication lag: promotion may lose recent writes or leave applications far from the database. Many teams require a person's decision there. State the recovery point and time you accept.

### 7. A weaker dependency

Make it optional where possible: cache, queue the work, serve a reduced result or use a second provider. If it must be synchronous, you cannot honestly promise 99.99%. Talk to its owners and to whoever set the requirement.

### 8. Migration

Copy existing data, keep the new store updated through change capture or dual writes with a single source of truth, compare continuously, move reads gradually, then writes. Keep the old store updated until you are confident, so that switching back stays possible.

### 9. Slow reads after a release

Mitigate first: roll back the release. Then compare cache hit ratio, query count per request and slow queries before and after. Likely causes are a changed cache key, a lost cache write or a new query without an index. Protect the database with limits while you fix it, and add a check that would have caught it.

## Quick recall

- Requirements, estimates, API and data, high-level design, deep dives.
- Say what is out of scope.
- Every estimate ends in "so".
- Start simple, then scale the part that needs it.
- Ask of each box: what if it fails?
- Trade-off: choice, benefit, cost, why acceptable.
- Retries need idempotency, backoff and limits.

Review these after 1, 3, 7, 21 and 60 days:

1. Name the five steps.
2. How much downtime a year does 99.9% allow?
3. About how many requests a second is 10 million a day?
4. Why store content before the metadata that points to it?
5. Why not use a counter for public paste IDs?
6. What happens to availability when components depend on each other in series?
7. What did the 43 second network fault at GitHub lead to, and why?
8. What does a staff answer add to a senior one?

## Wrapping up and further reading

A good system design round feels like two engineers working through a problem. Ask what matters, put numbers on it, draw the simplest design that works and then be honest about where it breaks and what each fix costs. Practise the routine on ordinary services until you no longer have to think about the steps, only about the problem.

Further reading:

- [Google: Site Reliability Engineering book](https://sre.google/sre-book/table-of-contents/)
- [Amazon Builders' Library: timeouts, retries and backoff with jitter](https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/)
- [AWS Well-Architected Framework](https://docs.aws.amazon.com/wellarchitected/latest/framework/welcome.html)
- [GitHub: October 21 post-incident analysis](https://github.blog/news-insights/company-news/oct21-post-incident-analysis/)
