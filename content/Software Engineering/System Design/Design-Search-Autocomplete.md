---
title: "Design search autocomplete"
date: 2027-01-02
tags: system-design, search, trie, interview
---

As someone types "kube" into a search box, you show the ten most popular searches that start with those letters, before the next key is pressed. How do you answer that fast enough for millions of people?

The short answer: do the work in advance. Count searches offline, build a structure that holds the top results for each prefix, load it into memory on serving machines and refresh it regularly.

## Why it matters

It is a favourite design question because it separates two paths with opposite needs: a slow one that builds the data and a very fast one that reads it.

This builds on [tries](../Algorithms/Tries.md), [estimation](Back-of-the-Envelope-Estimation.md) and [scalability building blocks](Scalability-Building-Blocks.md).

## Requirements

Ask, then state your assumptions:

- Return up to 10 suggestions for a prefix, ranked by popularity.
- Answer within 100 ms from the user's point of view.
- New trends may take an hour to appear.
- Remove offensive or illegal suggestions quickly.
- Start with one language and no personalisation.

### Estimate

Say 1 billion searches a day, about 12,000 a second. If each needs about 6 suggestion requests after the browser waits for a pause, that is about 70,000 requests a second, and perhaps 200,000 at peak.

## API

```text
GET /suggest?q=kube&limit=10   ->  ["kubernetes", "kubectl cheat sheet", ...]
```

A `GET` can be cached by browsers and CDNs.

## The high-level design

```mermaid
flowchart LR
    U["Browser"] --> C["CDN and browser cache"]
    C --> S["Suggestion servers: index in memory"]
    Q["Search logs"] --> A["Aggregation job"]
    A --> B["Index builder"]
    F["Block list"] --> B
    B --> O[("Versioned index files")]
    O --> S
    F --> S
```

Two paths:

- **Serving:** read only, in memory, replicated.
- **Building:** collect search logs, count them, filter, build a new index and publish it.

## The data structure

A trie is a tree where each step is one letter, so all words with a prefix sit under one node. Walking to the node is quick. Finding the most popular words under it is not, if you search the whole subtree on every key press.

So store the top 10 at each node when building. A lookup then costs only the length of the prefix. The price is memory and a slower build. Alternatives are a key-value store from prefix to results, which is simple, or a finite state transducer, which is compact.

## Splitting and caching

- The index for popular languages can fit on one machine. Then copy it to many.
- If not, split by prefix ranges, measured by traffic, because some letters are far busier.
- Short prefixes are few and requested constantly: cache them at the edge.
- In the browser, wait for a short pause before asking, and cancel older requests so that a late answer cannot replace a newer one.

## Freshness and ranking

Rank by how often a query was searched, with recent searches counting more. A batch job builds the main index. A small stream job can track fast-rising queries and merge them at serving time.

Count only queries that many different people searched. This removes noise and stops private text, such as someone's name and address, from being suggested.

## When things go wrong

| Problem | Response |
|---|---|
| A harmful suggestion appears | Block list applied while serving, effective in seconds |
| A bad index is built | Version indexes, check size and samples before publishing, roll back |
| Log pipeline is delayed | Keep serving the last good index |
| Suggestion service is down | The search box still works without suggestions |
| Someone floods a query to promote it | Count distinct users, not requests, and rate limit |

## A practice scenario

This story is hypothetical.

A new index is published and suggestions for many prefixes are empty. A change in the log format made the counting job drop most queries, and nothing checked the result. The team rolls back to the previous version and adds checks: the number of entries and a list of sample prefixes must look normal before an index goes live.

## Hands-on lab

Goal: compare scanning every time with precomputed results.

You need Python 3.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > suggest.py <<'EOF'
import random, string, time

random.seed(7)
counts = {}
for _ in range(100_000):
    word = "".join(random.choices(string.ascii_lowercase[:8], k=random.randint(3, 9)))
    counts[word] = counts.get(word, 0) + random.randint(1, 1000)

def scan(prefix, k=10):
    found = [w for w in counts if w.startswith(prefix)]
    return sorted(found, key=lambda w: (-counts[w], w))[:k]

def build(k=10):
    top = {}
    for word in sorted(counts, key=lambda w: (-counts[w], w)):
        for end in range(1, len(word) + 1):
            best = top.setdefault(word[:end], [])
            if len(best) < k:
                best.append(word)
    return top

start = time.perf_counter()
index = build()
print(f"built {len(index):,} prefixes in {time.perf_counter() - start:.2f} s")

prefixes = ["a", "ab", "abc", "h", "hg"] * 20
for name, lookup in [("scan", scan), ("precomputed", lambda p: index.get(p, []))]:
    start = time.perf_counter()
    results = [lookup(p) for p in prefixes]
    print(f"{name:12} {(time.perf_counter() - start) / len(prefixes) * 1000:8.3f} ms per lookup")

print("same answers:", all(scan(p) == index.get(p, []) for p in set(prefixes)))

blocked = {index["a"][0]}
print("blocked word removed:", index["a"][0] not in [w for w in index["a"] if w not in blocked])
EOF
python3 suggest.py
```

Expected: both give the same answers, and the precomputed lookup is thousands of times faster. The build takes longer and uses memory.

### Break it

- With a block list, a node can return fewer than 10. Store 20 and filter to 10.
- Make recent searches count double and see the ranking change.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Interview questions

### Basic

1. What is a trie?
2. Why precompute?

### Intermediate

3. How do you update the index without stopping?
4. How do you cut the request rate?

### Senior and staff

5. How would you add trending queries?
6. How would you add personalisation?

### Scenario

7. An offensive suggestion is trending. What do you do now and later?

## Answer outlines

### 1. Trie

A tree of characters where words sharing a prefix share a path.

### 2. Precompute

Reads far outnumber changes and must be very fast.

### 3. Update

Build a new version aside, check it, load it and switch, keeping the old one.

### 4. Requests

Debounce, browser and CDN caching, and skip very short prefixes if acceptable.

### 5. Trending

A stream job with time decay, merged with the batch results.

### 6. Personalisation

Merge a small per-user list, often on the client, without making the shared index per user.

### 7. Offensive

Block it at serving time at once, then remove it from the build and review the filters.

## Quick recall

- Build slowly, serve from memory.
- Top results stored at each prefix.
- Debounce and cache.
- Block list and rollback.

Review after 1, 3, 7, 21 and 60 days:

1. Why not search the subtree per request?
2. How do you shard?
3. Why count distinct users?

## Wrapping up and further reading

When reads must be instant and data changes slowly, move the work to write time, and make sure a bad build cannot reach users.

Further reading:

- [Elasticsearch: suggesters](https://www.elastic.co/docs/reference/elasticsearch/rest-apis/search-suggesters)
- [Mike McCandless: finite state transducers in Lucene](https://blog.mikemccandless.com/2010/12/using-finite-state-transducers-in.html)
