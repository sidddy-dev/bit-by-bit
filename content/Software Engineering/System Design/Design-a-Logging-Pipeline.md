---
title: "Design a logging pipeline"
date: 2026-12-29
tags: system-design, logging, observability, streaming, interview
---

Thousands of servers write logs. During an incident the volume jumps tenfold, exactly when people most need to search them. A pipeline that falls behind or drops data then is not much use. How do you build one that holds?

The short answer: collect logs with a small **agent** on every node, put a **durable buffer** between collection and processing, and store them in tiers according to how they will be searched and how long they must be kept.

## Why it matters

Logging is a common design question for platform roles. It tests back pressure, delivery guarantees, cost and the handling of sensitive data.

This builds on [monitoring design](Design-a-Metrics-and-Monitoring-System.md) and [estimation](Back-of-the-Envelope-Estimation.md).

## Requirements

- Collect from applications, nodes and infrastructure.
- Search recent logs within about a minute of being written.
- Keep 30 days searchable and a year archived.
- Survive bursts and outages of the storage system.
- Control access and remove sensitive values.

Ask which logs must never be lost. **Audit logs** usually need a stricter path than debug messages.

### Estimate

5,000 servers × 200 lines a second × 500 bytes = **500 MB a second**, about 43 TB a day before compression. At that size, what you choose not to keep matters as much as how you store it.

## The high-level design

```mermaid
flowchart LR
    A["Apps"] --> G["Agent on each node"]
    G --> Q[("Durable log or queue")]
    Q --> P["Processors: parse, enrich, redact"]
    P --> H[("Search store: recent")]
    P --> O[("Object storage: archive")]
    H --> U["Query API and UI"]
    O --> U
```

| Part | Job |
|---|---|
| Agent | Tail files, batch, compress, remember its position |
| Buffer | Absorb bursts, allow replay, decouple |
| Processor | Parse, add metadata, redact, route |
| Search store | Fast queries on recent data |
| Archive | Cheap long retention |

## The deep parts

### Not losing data

- **At most once:** record the position, then send. A crash loses lines.
- **At least once:** send, then record. A crash sends lines again.

Choose at least once and accept or remove duplicates. "Exactly once" across a whole pipeline is very hard.

Agents must handle **log rotation**, and have a bounded disk buffer. Decide what happens when it fills: drop the least important first and **count what was dropped**.

### Back pressure

If storage slows, the queue grows and processors catch up later. Alert on the delay, called consumer lag. Never let logging block the application's main work.

### Indexing choices

| Approach | Search | Cost |
|---|---|---|
| Full text index (Elasticsearch, OpenSearch) | Fast on any word | High storage and memory |
| Index labels only (Loki) | Narrow by label, then scan | Lower |
| Columnar store (ClickHouse) | Fast aggregation on fields | Needs a schema |

Partition by time, so old data is dropped as whole blocks.

### Structure and safety

Log structured records with a timestamp, level, service and request ID. Redact secrets and personal data **as early as possible**, restrict access, and set retention per kind of data.

### Cost

Set levels sensibly, sample very noisy success messages but keep errors, turn repeated events into metrics, give teams quotas and show them their usage.

## Hands-on lab

Goal: see loss and duplication from the order of two steps, then fix duplicates.

You need Python 3.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > ship.py <<'EOF'
import re

lines = [f"id={i} user=person{i}@example.com msg=ok" for i in range(10)]

def ship(order, crash_at=3):
    stored, position, crashed = [], 0, False
    while position < len(lines):
        batch_start, batch = position, lines[position:position + 2]
        crash_now = not crashed and batch_start // 2 == crash_at
        if order == "record then send":
            position += len(batch)
            if crash_now:
                crashed = True
                continue
            stored.extend(batch)
        else:
            stored.extend(batch)
            if crash_now:
                crashed = True
                continue
            position += len(batch)
    return stored

for order in ("record then send", "send then record"):
    stored = ship(order)
    print(f"{order}: {len(stored)} stored, {len(lines) - len(set(stored))} lost, "
          f"{len(stored) - len(set(stored))} duplicated")

seen = {}
for line in ship("send then record"):
    seen[line.split()[0]] = line
print("after removing duplicates by id:", len(seen))

redact = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
print(redact.sub("[email]", seen["id=4"]))
EOF
python3 ship.py
```

Expected: recording first loses two lines, sending first duplicates two, and removing duplicates by ID restores exactly ten. The email address is masked.

### Break it

- Add a token such as `token=abc123` to a line and see that the email rule misses it.
- Make the crash happen twice.
- Keep `position` in a file and restart the script after killing it.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Failure handling

| Failure | Effect | Design answer |
|---|---|---|
| Node dies | Unsent lines lost | Small batches, quick shipping |
| Queue unavailable | Agents buffer to disk | Bounded buffer and alert |
| Bad record | Processor stops on it | Send to a dead letter store |
| Log flood from one service | Others delayed | Per-source limits |
| Search store down | No recent search | Replay from the queue |

## Interview questions

### Basic

1. Why put a queue in the middle?
2. What are structured logs?

### Intermediate

3. At least once or at most once?
4. How do you keep cost under control?

### Senior and staff

5. How would you make the pipeline multi-tenant?
6. Full text index or label index?

### Scenario

7. Logs are arriving 40 minutes late during an incident. What do you do?

## Answer outlines

### 1. Queue

Absorbs bursts, allows replay and lets each side fail on its own.

### 2. Structured

Records with named fields that machines can filter.

### 3. Delivery

Usually at least once with duplicate handling; say which data justifies stronger rules.

### 4. Cost

Drop and sample at source, tier storage, limit indexing, set quotas and remove unused data.

### 5. Tenants

Separate streams and indexes, quotas, access control and limits on query cost.

### 6. Index

Depends on query patterns and budget.

### 7. Late

Find where lag builds, scale processors and partitions, give important logs priority, drop debug temporarily and replay the archive later.

## Quick recall

- Agent, buffer, process, store.
- Send, then record.
- Redact early.
- Partition by time.
- Count what you drop.

Review these after 1, 3, 7, 21 and 60 days:

1. Bytes per day in the estimate?
2. Which order duplicates?
3. What is consumer lag?
4. Why keep audit logs separate?
5. Two ways to cut log cost?

## Wrapping up and further reading

State what may be lost and what may not before drawing anything. The rest of the design follows from that.

Further reading:

- [Kubernetes: logging architecture](https://kubernetes.io/docs/concepts/cluster-administration/logging/)
- [Apache Kafka documentation](https://kafka.apache.org/documentation/)
- [Grafana Loki architecture](https://grafana.com/docs/loki/latest/get-started/architecture/)
- [OWASP logging cheat sheet](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html)
