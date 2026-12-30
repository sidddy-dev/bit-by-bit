---
title: "SQL vs NoSQL: choosing a data model"
date: 2026-12-29
tags: databases, nosql, data-modelling, interview
---

"We need NoSQL because it scales." Then someone asks for every order containing a product, across all customers, and the answer is a full scan. What should have been asked first?

The short answer: choose by the **questions you must answer** and the **guarantees you need**. Relational databases store data once and join it at read time. Most NoSQL models arrange data around known queries, trading flexibility for scale or simplicity.

## Why it matters

Interviewers push back on slogans. A good answer names the access patterns, consistency needs and cost of change.

This builds on [indexing](Storage-Engines-and-Indexing.md), [transactions](Transactions-and-Isolation-Levels.md) and [sharding](Partitioning-and-Sharding.md). For AWS services, see [AWS databases](../AWS/Databases/RDS-Aurora-DynamoDB-and-ElastiCache.md).

## The pieces involved

| Model | Shape | Good at | Weak at |
|---|---|---|---|
| Relational | Tables with keys | Flexible queries, transactions | Scaling writes across servers |
| Document | Nested documents | Reading a whole object, evolving fields | Relations across documents |
| Key value | Key to blob | Very fast lookups | Anything but the key |
| Wide column | Rows in partitions, sorted | Huge write volumes, time series | Ad hoc queries |
| Graph | Nodes and edges | Traversing relationships | Bulk aggregation |
| Search | Inverted index | Text search | Being the source of truth |

```mermaid
flowchart TD
    Q["What must be asked of the data?"] --> A["Varied and unknown: relational"]
    Q --> B["Fetch by key at huge scale: key value"]
    Q --> C["Whole object at once: document"]
    Q --> D["Connections between things: graph"]
```

### Normalise or denormalise

**Normalised** data stores each fact once: updates are easy, reads need joins. **Denormalised** data copies facts where they are read: reads are fast, and every copy must be kept up to date.

### The lines are blurring

Relational databases store JSON; many NoSQL databases offer transactions; distributed SQL databases scale horizontally. Judge the specific product.

### Using several

Keep one **source of truth** and feed others, such as search or cache, from its change stream. Writing to two systems directly risks them disagreeing.

## Hands-on lab

Goal: answer the same questions from two models.

You need Python 3, which includes SQLite.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > models.py <<'EOF'
import json, sqlite3

db = sqlite3.connect(":memory:")
db.executescript("""
create table product (id integer primary key, name text);
create table orders (id integer primary key, customer text);
create table line (order_id int, product_id int);
create index line_product on line(product_id);
insert into product values (1,'Keyboard'), (2,'Mouse');
insert into orders values (10,'asha'), (11,'ben'), (12,'asha');
insert into line values (10,1), (10,2), (11,1), (12,2);
""")

documents = {}
for order_id, customer in db.execute("select id, customer from orders"):
    names = [r[0] for r in db.execute(
        "select name from line join product on product.id = product_id where order_id = ?", (order_id,))]
    documents.setdefault(customer, []).append({"id": order_id, "items": names})

print("asha's orders (documents): one lookup ->", json.dumps(documents["asha"]))

examined, buyers = 0, set()
for customer, orders in documents.items():
    for order in orders:
        examined += 1
        if "Keyboard" in order["items"]:
            buyers.add(customer)
print(f"who bought a keyboard (documents): {sorted(buyers)}, examined {examined} orders")
rows = db.execute("""select distinct customer from orders join line on order_id = orders.id
                     where product_id = 1 order by customer""").fetchall()
print("who bought a keyboard (SQL):     ", [r[0] for r in rows])

db.execute("update product set name = 'Mech Keyboard' where id = 1")
stale = sum("Keyboard" in o["items"] for orders in documents.values() for o in orders)
print("after rename, documents still holding the old name:", stale)
EOF
python3 models.py
```

Expected: the document model returns a customer's orders in one lookup. The product question examines every order. Renaming the product leaves two copies with the old name. Sometimes that is right: an invoice should show the name at purchase time.

### Break it

- Add a second document collection keyed by product and keep both updated.
- Make the second update fail and describe what readers see.
- Add a question you did not plan for and answer it in both.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| New feature needs full scans | Model built for other queries | Add an index or a view |
| Copies disagree | Dual writes | Change stream from one source |
| Documents grow without limit | Unbounded embedded lists | Separate collection |
| Slow joins at scale | Missing indexes, huge tables | Index, partition, denormalise hot paths |

## Production notes

- Start relational unless a clear need says otherwise.
- Version your document shapes.
- Consider operational skill, backup and recovery.
- Test migrations.

## Interview questions

### Basic

1. What is normalisation?
2. Name four NoSQL types.

### Intermediate

3. When would you choose a document database?
4. What is denormalisation's cost?

### Senior and staff

5. Choose stores for an online shop.
6. How do you keep a search index consistent with the database?

### Scenario

7. A team wants to move from PostgreSQL to a key value store for speed. How do you respond?

## Answer outlines

### 1. Normalisation

Organising data so each fact is stored once.

### 2. Types

Document, key value, wide column, graph.

### 3. Document

Self-contained objects read and written together with varying fields.

### 4. Cost

Keeping copies correct.

### 5. Shop

Relational for orders and stock, cache for hot reads, search for catalogue, object storage for images, fed from the source of truth.

### 6. Search

Outbox or change data capture, idempotent indexing, rebuild ability and monitoring of lag.

### 7. Migration

Ask what is slow, measure, try indexes and caching and weigh lost queries and transactions before moving a narrow use case.

## Quick recall

- Queries first.
- Store once or copy.
- One source of truth.
- Scale needs a key.
- Measure before migrating.

Review these after 1, 3, 7, 21 and 60 days:

1. Which model for traversing friendships?
2. When is a copied value correct?
3. Why avoid dual writes?
4. What makes a document too large?
5. What do you ask before choosing?

## Wrapping up and further reading

List the reads and writes with their guarantees. The model follows from the list.

Further reading:

- [MongoDB: data modelling](https://www.mongodb.com/docs/manual/data-modeling/)
- [Apache Cassandra: data modelling](https://cassandra.apache.org/doc/latest/cassandra/developing/data-modeling/index.html)
- [PostgreSQL: JSON types](https://www.postgresql.org/docs/current/datatype-json.html)
