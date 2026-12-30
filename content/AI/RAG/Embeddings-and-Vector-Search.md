---
title: "Embeddings and vector search"
date: 2026-12-29
tags: ai, rag, embeddings, vector-database, interview
---

A user searches for "cannot log in" and the help article titled "Resetting your password" does not appear, because they share no words. How can a search understand that they are related?

The short answer: an **embedding** model turns text into a list of numbers so that similar meanings are close together. **Vector search** finds the nearest ones, usually **approximately**, trading a little accuracy for a lot of speed.

## Why it matters

It underlies semantic search, recommendations and retrieval for language models. Interviewers ask about indexes, recall and operating a vector store.

This builds on [how LLMs work](../LLM%20Fundamentals/How-LLMs-Work.md).

## The pieces involved

```mermaid
flowchart LR
    D["Documents"] --> E["Embedding model"] --> I[("Vector index")]
    Q["Query"] --> E2["Same model"] --> S["Nearest neighbours"]
    I --> S
```

| Similarity | Measures |
|---|---|
| Cosine | Angle between vectors |
| Dot product | Angle and length |
| Euclidean distance | Straight line distance |

Use the measure the embedding model was built for.

## Indexes

| Index | Idea | Trade-off |
|---|---|---|
| Flat | Compare with everything | Exact, slow at scale |
| IVF | Cluster, search only the closest clusters | Faster, may miss |
| HNSW | A layered graph walked towards the query | Fast and accurate, memory hungry |
| Product quantisation | Compress vectors | Less memory, less precise |

**Recall at k** is the share of the true nearest results that the index returns. Tuning trades recall, latency and memory.

## Practical concerns

- Changing the embedding model means **re-embedding everything**.
- **Metadata filtering** (tenant, date, permissions) affects both speed and recall. Enforce access control here.
- **Hybrid search** combines keyword and vector results, which helps with exact codes and names.
- Options range from a database extension such as pgvector to dedicated vector databases.

## Hands-on lab

Goal: measure what an approximate index misses.

You need Python 3. Random vectors stand in for embeddings, which shows the index behaviour, not meaning.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > ivf.py <<'EOF'
import math, random

random.seed(1)
unit = lambda v: [x / math.sqrt(sum(y * y for y in v)) for x in v]
vectors = [unit([random.gauss(0, 1) for _ in range(16)]) for _ in range(4000)]
dot = lambda a, b: sum(x * y for x, y in zip(a, b))

centres = random.sample(vectors, 40)
lists = [[] for _ in centres]
for i, v in enumerate(vectors):
    lists[max(range(40), key=lambda c: dot(v, centres[c]))].append(i)

queries = [unit([random.gauss(0, 1) for _ in range(16)]) for _ in range(50)]
top = lambda q, ids: sorted(ids, key=lambda i: -dot(q, vectors[i]))[:10]
exact = [set(top(q, range(len(vectors)))) for q in queries]

for probes in (1, 4, 10, 40):
    found = compared = 0
    for q, truth in zip(queries, exact):
        near = sorted(range(40), key=lambda c: -dot(q, centres[c]))[:probes]
        ids = [i for c in near for i in lists[c]]
        compared += len(ids) + 40
        found += len(truth & set(top(q, ids)))
    print(f"probes={probes:2}: recall@10 {found / 500:4.0%}, comparisons per query {compared // 50:5} of {len(vectors)}")
EOF
python3 ivf.py
```

Expected: one probe compares very few vectors and misses many true neighbours. More probes raise recall and cost, and probing all clusters gives 100%.

Real embeddings cluster better than random vectors, so recall is usually higher than here.

### Break it

- Use 200 clusters and compare.
- Generate vectors in a few tight groups and watch recall improve.
- Filter to 1% of the items after searching and see results disappear.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Troubleshooting

| Symptom | Likely cause | Check |
|---|---|---|
| Irrelevant results | Wrong model or chunking | Evaluate on real queries |
| Missing obvious items | Low recall or filtering after search | Index parameters |
| Exact IDs not found | Pure semantic search | Add keyword search |
| Memory growth | Large vectors, graph index | Dimensions, compression |

## Production notes

- Store the model name and version with every vector.
- Plan reindexing without downtime.
- Measure recall and relevance regularly.
- Delete vectors when the source is deleted.

## Interview questions

### Basic

1. What is an embedding?
2. What is cosine similarity?

### Intermediate

3. Why approximate search?
4. How does HNSW work at a high level?

### Senior and staff

5. Design semantic search over 100 million documents.
6. How do you upgrade the embedding model?

### Scenario

7. Users see documents they should not. What is wrong?

## Answer outlines

### 1. Embedding

A numeric representation in which similar items are close.

### 2. Cosine

Similarity of direction.

### 3. Approximate

Exact search is linear in the number of items.

### 4. HNSW

Greedy walk through a graph, from a sparse top layer to a dense bottom one.

### 5. At scale

Shard, compress, hybrid search, rerank, filters, ingestion pipeline and monitoring.

### 6. Upgrade

Build a second index, backfill, compare, switch and remove the old one.

### 7. Access

Permissions not applied in retrieval. Filter by the user's rights and test it.

## Quick recall

- Same model for both sides.
- Recall is tunable.
- Hybrid helps exact terms.
- Filter for permissions.
- Re-embed on model change.

Review these after 1, 3, 7, 21 and 60 days:

1. Define recall at k.
2. IVF or HNSW?
3. What does quantisation trade?
4. Why can filtering hurt?
5. What must be stored with vectors?

## Wrapping up and further reading

Judge a search system by real queries and measured recall, not by how modern the index is.

Further reading:

- [HNSW paper](https://arxiv.org/abs/1603.09320)
- [FAISS wiki: indexes](https://github.com/facebookresearch/faiss/wiki/Faiss-indexes)
- [pgvector](https://github.com/pgvector/pgvector)
