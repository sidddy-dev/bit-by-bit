---
title: "Storage engines and indexing"
date: 2026-12-29
tags: databases, indexing, postgresql, interview
---

A query that took 5 ms now takes 4 seconds. The code did not change; the table grew. You add an index, and writes get slower. What is a database actually doing when it looks for a row?

The short answer: without an index the database reads **every row**. An index is a separate sorted structure that leads to matching rows. It speeds reads and costs space and extra work on writes. How the engine stores data, usually a **B-tree** or an **LSM tree**, decides which is cheaper.

## Why it matters

Slow queries are a common cause of incidents, and interviewers ask how indexes work and how you read a query plan.

This builds on [filesystems and the page cache](../Linux/Filesystems-Inodes-and-the-Page-Cache.md).

## The pieces involved

```mermaid
flowchart TD
    R["Root page"] --> A["Keys below 5000"]
    R --> B["Keys 5000 and above"]
    A --> L1["Leaf: keys and row locations"]
    B --> L2["Leaf: keys and row locations"]
```

### B-tree

A balanced, shallow tree of fixed-size pages. Finding one key reads a few pages, even among millions, and neighbouring keys sit together, so ranges are efficient. Updates modify pages in place, protected by a **write-ahead log**.

### LSM tree

Writes go to memory and a log, then are flushed as sorted immutable files that are **compacted** later. Writes are cheap and sequential; reads may check several files, helped by Bloom filters.

| | B-tree | LSM tree |
|---|---|---|
| Writes | Random page updates | Sequential, high throughput |
| Reads | Predictable | May check several levels |
| Overhead | Page splits, bloat | Compaction work |
| Seen in | PostgreSQL, MySQL InnoDB | Cassandra, RocksDB |

## Indexes in practice

- **Composite** index `(a, b)`: helps `a`, and `a` with `b`. Filtering only on `b` usually cannot use it well.
- **Covering** index: holds all needed columns, so the table may not be read.
- **Selectivity:** an index helps when it narrows the rows a lot.
- A function on a column, such as `lower(email)`, needs an index on that expression.

### Reading a plan

`EXPLAIN` shows the chosen plan; `EXPLAIN ANALYZE` **runs** the query and shows real times and row counts, so take care with statements that change data. Look for sequential scans of large tables and estimates far from actual rows, which suggest stale statistics.

## Hands-on lab

Goal: see an index change a plan, and two cases where it cannot be used.

You need Docker.

```bash
docker run -d --name lab-pg -e POSTGRES_PASSWORD=lab postgres:17-alpine >/dev/null
sql() { docker exec -i lab-pg psql -U postgres -qAt -v ON_ERROR_STOP=1 "$@"; }
until docker exec lab-pg pg_isready -h 127.0.0.1 -U postgres >/dev/null 2>&1; do sleep 1; done

sql <<'EOF'
create table users (id serial primary key, country text, email text, created date);
insert into users (country, email, created)
select (array['IN','US','DE','BR'])[1 + i % 4], 'User' || i || '@example.com', date '2026-01-01' + (i % 365)
from generate_series(1, 300000) i;
analyze users;
EOF

plan() {
  echo "--- $1"
  sql -c "explain (analyze, costs off, timing off, summary on, buffers off) $2" | grep -E 'Scan|Execution'
}

plan "no index" "select * from users where email = 'User999@example.com'"
sql -c "create index on users (email)"
plan "with index" "select * from users where email = 'User999@example.com'"
plan "function on the column" "select * from users where lower(email) = 'user999@example.com'"

sql -c "create index on users (country, created)"
plan "both columns" "select * from users where country = 'IN' and created = date '2026-03-01'"
plan "first column only" "select count(*) from users where country = 'IN'"
plan "second column only" "select * from users where created = date '2026-03-01'"
```

Expected: the first query scans the whole table; with an index it uses it and runs far faster. Wrapping the column in `lower` returns to a sequential scan. The two column filter uses the composite index. Filtering on the date alone may still show that index, but it has to search all of it instead of jumping to one place, which is why it is slower than the two column query. A plan naming an index does not mean the index fits the query well.

### Break it

- Create an index on `lower(email)` and run the function query again.
- Time the insert of 300,000 rows with no index and with three.
- Run `select` for `country = 'IN'` returning all columns and see whether an index is chosen.

### Clean up

```bash
docker rm -f -v lab-pg
```

## Troubleshooting

| Symptom | Likely cause | Check |
|---|---|---|
| Index ignored | Low selectivity, function, type mismatch | The plan |
| Estimates far off | Stale statistics | `ANALYZE` |
| Writes slow | Too many indexes | Unused index statistics |
| Table much larger than data | Dead rows and bloat | Vacuum activity |

## Production notes

- Create indexes on large live tables without blocking writes (`CREATE INDEX CONCURRENTLY` in PostgreSQL).
- Remove unused and duplicate indexes.
- Monitor slow queries.
- Test on realistic data sizes.

## Interview questions

### Basic

1. What is an index?
2. Why not index everything?

### Intermediate

3. How does a composite index work?
4. B-tree or LSM tree?

### Senior and staff

5. How do you find and fix a slow query in production?
6. How would you add an index to a huge table safely?

### Scenario

7. A query became slow overnight with no release. Why?

## Answer outlines

### 1. Index

A structure that finds rows without reading them all.

### 2. Cost

Space, slower writes and maintenance.

### 3. Composite

Sorted by the first column, then the second, so leading columns matter.

### 4. Engines

Read predictability against write throughput.

### 5. Slow query

Find it from statistics, read the real plan, compare rows, fix the index, query or statistics and verify.

### 6. Safely

Build concurrently, watch load and locks, and handle a failed build that leaves an invalid index.

### 7. Overnight

Data growth, stale statistics changing the plan, bloat, locks or a different parameter value.

## Quick recall

- No index, read all.
- Leading column first.
- Functions hide columns.
- Indexes cost writes.
- Read the real plan.

Review these after 1, 3, 7, 21 and 60 days:

1. Why is a B-tree shallow?
2. What does compaction do?
3. What is a covering index?
4. What does `EXPLAIN ANALYZE` execute?
5. Why might a planner skip an index?

## Wrapping up and further reading

Look at the plan before changing anything. The database will tell you what it is doing.

Further reading:

- [PostgreSQL: indexes](https://www.postgresql.org/docs/current/indexes.html)
- [PostgreSQL: using EXPLAIN](https://www.postgresql.org/docs/current/using-explain.html)
- [Use The Index, Luke](https://use-the-index-luke.com)
- [RocksDB wiki: compaction](https://github.com/facebook/rocksdb/wiki/Compaction)
