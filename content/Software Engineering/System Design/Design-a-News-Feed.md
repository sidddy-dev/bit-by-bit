---
title: "Design a news feed"
date: 2026-12-29
tags: system-design, feeds, caching, fanout, interview
---

You open an app and see recent posts from everyone you follow, newest or most relevant first, in well under a second. One of those people has 30 million followers. When they post, what happens?

The short answer is that there are two ways to build a feed: push each new post into every follower's feed when it is written, or gather posts from everyone you follow when you read. Real designs mix them: push for most authors, pull for the few with enormous audiences.

## Why it matters

It is a classic design question about read and write trade-offs, fan-out, caching and pagination. The same trade-off appears in activity logs, notifications and materialised views.

This builds on [scalability building blocks](Scalability-Building-Blocks.md), [estimation](Back-of-the-Envelope-Estimation.md) and [the chat system](Design-a-Chat-System.md).

## Step 1: requirements

| Question | Assumption used here |
|---|---|
| What is in a feed? | Posts from followed accounts |
| Order? | Newest first to start, ranking later |
| Follow limits? | Anyone can follow up to 5,000 accounts |
| Audience size? | Most authors small, a few with tens of millions |
| Freshness? | A few seconds is fine |
| Media? | Images and video, served from a CDN |

Quality targets: feed loads in under 500 ms at the 99th percentile; posts are never lost; the feed may be slightly behind.

## Step 2: estimates

Assume 100 million daily users, each opening the feed 10 times and 10% posting once a day, with 200 followers on average.

| Quantity | Calculation | Result |
|---|---|---|
| Feed reads | 100M × 10 ÷ 86,400 | About 12,000 a second |
| Posts | 10M ÷ 86,400 | About 116 a second |
| Push deliveries | 116 × 200 | About 23,000 feed inserts a second |
| Feed storage | 100M users × 800 IDs × 16 bytes | About 1.3 TB before copies |

Reads dominate posts by about a hundred to one, which favours doing work at write time. The average hides the problem: one post by an account with 30 million followers is 30 million inserts.

## Step 3: API and data

```text
POST /v1/posts            {"text": "...", "media_ids": [...]}
GET  /v1/feed?cursor=...  -> {"items": [...], "next": "..."}
PUT  /v1/follows/{user}
```

| Data | Key | Store |
|---|---|---|
| Posts | post ID | Partitioned database |
| Posts by author | author, then time | Same, indexed |
| Follow graph | follower to followees, and the reverse | Key-value or graph store, both directions |
| Feeds | user, list of post IDs | In memory store |

Feeds hold **IDs only**. The post text and author details are fetched separately and cached, so an edit or deletion takes effect everywhere.

Make post IDs sortable by time, for example a timestamp followed by a sequence and machine number.

## Step 4: high-level design

```mermaid
flowchart LR
    U["User"] --> API["API"]
    API -->|"post"| PS["Post service"] --> PDB["Posts"]
    PS --> Q["Fan-out queue"]
    Q --> W["Fan-out workers"]
    G["Follow graph"] --> W
    W --> F["Feed store"]
    API -->|"read feed"| FS["Feed service"]
    FS --> F
    FS --> PDB
    FS --> G
```

## Deep dive 1: push, pull or both

| Approach | On post | On read | Problem |
|---|---|---|---|
| Fan out on write (push) | Insert the ID into every follower's feed | Read one list | Huge audiences, and wasted work for inactive users |
| Fan out on read (pull) | Store the post once | Merge recent posts of everyone followed | Slow when you follow thousands |
| Hybrid | Push for ordinary authors | Merge in the large authors | More complex |

The hybrid:

```mermaid
sequenceDiagram
    participant R as Reader
    participant F as Feed service
    participant S as Feed store
    participant P as Posts by author
    R->>F: get feed
    F->>S: pushed post IDs
    F->>P: recent posts of followed large accounts
    F->>F: merge, filter, rank
    F->>R: page of posts
```

Choose the threshold by follower count, and by how often followers actually read. Also skip pushing to users who have not opened the app for weeks, and rebuild their feed when they return.

The merge of several sorted lists is the heap merge from [heaps](../Algorithms/Heaps-and-Priority-Queues.md).

## Deep dive 2: fan-out workers

- Split a large fan-out into batches so that work is spread and can resume.
- Make inserts idempotent, since a batch may run twice.
- Trim each feed to a fixed length. Older items are computed on demand.
- Watch the lag from posting to appearing.

## Deep dive 3: pagination

Offsets break when new posts arrive: page two repeats items. Use a **cursor**, the ID of the last item seen, and ask for items older than it.

## Deep dive 4: ranking

Ranking usually happens in stages: gather a few hundred candidates, score them with a model using features such as relationship and engagement, then apply rules such as variety and safety. It adds latency, so set a time budget and fall back to time order.

## Deletions, privacy and blocks

Do not rely on removing IDs from millions of feeds. Check at read time: is the post deleted, is the reader still allowed, is either blocked? Cached permissions need a short life.

## Bottlenecks and failures

| Failure | Effect | Response |
|---|---|---|
| Fan-out backlog | Posts appear late | Scale workers, prioritise active readers |
| Feed store node lost | Some feeds missing | Replicas, or rebuild from posts |
| Viral post | One key very hot | Replicate and cache the post |
| Ranking slow | Slow feed | Time budget and fallback |
| Follow graph slow | Both paths suffer | Cache, partition by user |

The feed store is **derived data**. It can be rebuilt, so losing it is slow, not permanent.

## Trade-offs

| Choice | Gain | Cost |
|---|---|---|
| Push | Fast reads | Write amplification |
| Pull | Cheap writes, fresh | Slow reads |
| IDs in feeds | Small, edits apply | Extra lookups |
| Ranking | Relevance | Latency and complexity |

## Presenting it in 45 minutes

| Minutes | Do |
|---|---|
| 0 to 5 | Feed contents, order and scale |
| 5 to 10 | Estimates, showing the skew |
| 10 to 15 | API and data |
| 15 to 25 | Posting and reading paths |
| 25 to 40 | Push, pull and hybrid; pagination |
| 40 to 45 | Ranking, deletions, failures |

## Common mistakes

### Designing only push

It collapses with very large accounts.

### Storing full posts in every feed

Storage multiplies and edits are impossible.

### Offset pagination

Duplicates and gaps.

### Using averages only

State the biggest account and what it does.

### Treating the feed as the source of truth

The posts are the truth; feeds are a cache.

## Hands-on lab

Goal: measure the work of push, pull and hybrid with a few very popular accounts.

You need Python 3.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > fanout.py <<'EOF'
import random

rng = random.Random(1)
USERS = 10_000
# A few accounts have huge audiences; most have small ones.
followers = [min(USERS, int(rng.paretovariate(1.1) * 20)) for _ in range(USERS)]
following = sum(followers) / USERS
posts = 1_000                 # posts made
reads = 100_000               # feed loads

authors = rng.choices(range(USERS), k=posts)

def cost(threshold):
    """Push authors at or below the threshold; merge the others on read."""
    inserts = sum(followers[a] for a in authors if followers[a] <= threshold)
    large = sum(f for f in followers if f > threshold) / USERS  # large accounts each reader follows
    worst = max((f for f in followers if f <= threshold), default=0)
    return inserts, 1 + large, int(reads * (1 + large)), worst

print(f"largest audience {max(followers)}, average follows {following:.0f}")
for name, threshold in (("push all", USERS), ("hybrid", 5_000), ("pull all", 0)):
    inserts, lists, total, worst = cost(threshold)
    print(f"{name:<9} inserts {inserts:>7} | lists per load {lists:>6.1f} | list reads {total:>9} | worst single post {worst:>6}")
EOF
python3 fanout.py
```

It prints:

```text
largest audience 10000, average follows 111
push all  inserts  110430 | lists per load    1.0 | list reads    100000 | worst single post  10000
hybrid    inserts   95612 | lists per load   18.5 | list reads   1847700 | worst single post   4699
pull all  inserts       0 | lists per load  112.4 | list reads  11241530 | worst single post      0
```

Plain push does the least total work here. The hybrid is not about total work: it caps the worst single post, which is what causes backlog and delay. It pays with more reads per load, which caching the large accounts' recent posts makes cheap. Pull alone is the most expensive, because reads far outnumber posts.

The model is rough: it treats follows as spread in proportion to audience size.

### Break it

- Change the threshold to 200 and 9,000. How do the reads and the worst post move?
- Multiply `posts` by 100. Which approach now wins?
- Add inactive users and skip pushing to them.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## A real design: Twitter's home timeline

A [High Scalability summary](https://highscalability.com/the-architecture-twitter-uses-to-deal-with-150m-active-users/) of a Twitter engineering talk from 2013 describes:

- Home timelines kept in a Redis cluster, with at most 800 entries each.
- A write based fan-out: posting a tweet inserts it into followers' timelines.
- Large audiences making sending slow, with up to five minutes for a tweet to reach 31 million followers.

It shows both sides: precomputing makes reads fast, and very large audiences are where it hurts. The system has certainly changed since then.

## Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| Posts appear late | Fan-out lag | Queue age |
| Duplicate items across pages | Offset pagination or re-inserted IDs | Cursor logic |
| Deleted post still shown | No check at read time | Read-time filtering |
| Slow feed for some users | They follow very many large accounts | Cache their merged result |
| Empty feed after failover | Feed store lost | Rebuild path |

## What senior and staff answers add

- Make the threshold and rebuild behaviour tunable and measured.
- State cost: memory for precomputed feeds against compute on read.
- Plan degradation: serve a slightly stale or unranked feed rather than nothing.
- Discuss how ranking experiments are run and measured.
- Consider regions: posts replicate, feeds are built locally.

## Likely follow-up questions

### Core

1. Push or pull?
2. What do you store in a feed?
3. How do you paginate?

### Deeper

4. A celebrity posts. What happens?
5. How are deletions handled?
6. How would you add ranking?

### Senior and staff

7. How do you rebuild feeds after data loss?
8. How would you cut the cost of the feed store by half?

### Live

9. "New posts take ten minutes to appear for some users."

## Answer outlines

### 1. Push or pull

Explain both costs and choose a hybrid based on audience size.

### 2. Feed content

Post IDs, trimmed to a fixed length.

### 3. Pagination

Cursor on a sortable ID.

### 4. Celebrity

No push; followers merge the author's recent posts when they read, and the post is cached widely.

### 5. Deletions

Mark deleted and filter on read; clean up lazily.

### 6. Ranking

Candidates, scoring, rules, within a latency budget with a fallback.

### 7. Rebuild

From posts and the follow graph, lazily for active users first, rate limited.

### 8. Cost

Shorter feeds, no feeds for inactive users, higher pull threshold, compact encoding, measured against read latency.

### 9. Late posts

Find which authors and readers. Check fan-out queue age and failed batches, a hot partition, a large fan-out blocking others and recent changes. Separate queues for large jobs and add workers.

## Quick recall

- Push for small audiences, pull for huge.
- Feeds hold IDs.
- Cursors, not offsets.
- Filter deletions on read.
- Feeds are derived and rebuildable.
- Always state the biggest account.

Review these after 1, 3, 7, 21 and 60 days:

1. Cost of one post to 30 million followers with push?
2. When is pull better?
3. Why cursors?
4. How do you handle a block?
5. What limited Twitter's push model?

## Wrapping up and further reading

The interesting part is the skew. Say what an ordinary author costs, then what the biggest costs, and let that shape the design.

Further reading:

- [High Scalability: the architecture Twitter uses to deal with 150M active users](https://highscalability.com/the-architecture-twitter-uses-to-deal-with-150m-active-users/)
- [Redis: sorted sets](https://redis.io/docs/latest/develop/data-types/sorted-sets/)
- [Python: heapq.merge](https://docs.python.org/3/library/heapq.html#heapq.merge)
