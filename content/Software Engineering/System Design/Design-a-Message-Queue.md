---
title: "Design a distributed message queue"
date: 2027-01-02
tags: system-design, kafka, messaging, interview
---

An order service must tell billing, shipping and analytics about each order, without waiting for any of them and without losing messages when one is down. How do you build a queue that can do that at high volume?

The short answer: store messages in an append-only log split into partitions, replicate each partition, and let each group of consumers keep its own position in the log. That is the design behind Apache Kafka.

## Why it matters

Queues appear in most system designs, and interviewers ask how yours delivers, orders and scales. This note designs the queue itself. For using one, read [queues, streams and delivery semantics](../Distributed%20Systems/Queues-Streams-and-Delivery-Semantics.md).

## Requirements

Ask, then state your assumptions:

- **Publish and subscribe** by topic, with several independent groups of consumers.
- **Order** within one key, not across everything.
- **Delivery:** at least once. Duplicates are possible.
- **Retention:** three days, and consumers can replay.
- **Load:** say 1 million messages a second of 1 KB each.

### Estimate

That is 1 GB a second coming in. Three days is about 260 TB, and three copies make about 780 TB. Say 20 TB of usable disk per machine, and you need about 40 brokers before headroom.

## API

```text
produce(topic, key, value) -> partition, offset
poll(group, topic)         -> batch of messages with offsets
commit(group, partition, offset)
```

## The high-level design

```mermaid
flowchart LR
    P["Producers"] --> B1["Broker 1: leader for partition 0"]
    P --> B2["Broker 2: leader for partition 1"]
    B1 -->|copy| B2
    B2 -->|copy| B1
    B1 --> G1["Billing group"]
    B2 --> G1
    B1 --> G2["Analytics group"]
    B2 --> G2
    Co["Controller quorum"] --- B1
    Co --- B2
```

- A topic is split into partitions. Each partition is an ordered log on disk.
- A broker is a server holding partitions. One replica of each partition leads and the others follow.
- An offset is a message's position in its partition.
- A consumer group shares the partitions among its members. Another group reads the same data independently.
- A small controller quorum tracks brokers and leaders. Kafka does this with its own Raft-based mode, called KRaft.

## Deep dive 1: partitions and order

`partition = hash(key) % partitions`. All events for one order share a key, so they stay in order.

The partition count limits how many consumers in a group can work at once. More partitions give more parallelism and more overhead. Adding partitions later changes where keys go, which breaks ordering across the change, so choose with growth in mind.

## Deep dive 2: not losing messages

| Setting | Meaning |
|---|---|
| `acks=0` | Do not wait |
| `acks=1` | The leader has it; lost if the leader dies first |
| `acks=all` | All in-sync replicas have it |

The in-sync replicas are those that are caught up. Use three replicas, `min.insync.replicas=2` and `acks=all`: then a write fails rather than being kept on only one machine. Do not let an out-of-date replica become leader if losing data is unacceptable.

## Deep dive 3: delivery

When the consumer commits its offset decides what a crash costs.

| Order | A crash in between | Result |
|---|---|---|
| Commit, then process | The message is skipped | At most once |
| Process, then commit | The message is read again | At least once |

Choose at least once and make processing safe to repeat, for example by recording the message ID. An idempotent producer avoids duplicates from its own retries. Kafka transactions can make a read, process and write within Kafka happen once, but not a call to an outside system.

## Why a log is fast

Writes are appended in order, reads follow them, the operating system caches recent data, and messages are sent and compressed in batches. Consumers pull at their own speed.

## When things go wrong

| Problem | Sign | Response |
|---|---|---|
| Consumers too slow | Lag grows | Add consumers up to the partition count, speed up processing |
| One key very popular | One partition hot | Change the key, or split it and give up order for it |
| A bad message | The same offset fails again and again | Retry a few times, then move it to a dead letter queue |
| Broker dies | Leaders move | Replicas take over; watch under-replicated partitions |
| Disk full | Writes fail | Retention by time and size, alert early |
| Constant rebalancing | Consumption stops and starts | Check processing time and heartbeat settings |

## A real incident: Slack's job queue

Slack describes an outage of its earlier job queue, which stored jobs in Redis. Slow database work meant jobs ran slowly, until Redis reached its memory limit. Then nothing could be added. Removing a job also needed a little free memory, so the queue stayed locked after the database recovered and needed manual work. Slack then put Kafka, a durable log, in front.

The lesson: ask what your queue does when it is full, and make sure draining it never needs the resource that ran out.

## Hands-on lab

Goal: see how commit order decides between losing and repeating messages.

You need Python 3.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > log.py <<'EOF'
import zlib

class Topic:
    def __init__(self, partitions):
        self.partitions = [[] for _ in range(partitions)]
    def produce(self, key, value):
        p = zlib.crc32(key.encode()) % len(self.partitions)
        self.partitions[p].append((key, value))
        return p

def consume(log, offsets, handled, commit_first, crash_at=None):
    for p, messages in enumerate(log.partitions):
        while offsets[p] < len(messages):
            offset = offsets[p]
            value = messages[offset][1]
            if commit_first:
                offsets[p] = offset + 1
            if value == crash_at and commit_first:
                return "crashed"
            handled.append(value)
            if value == crash_at and not commit_first:
                return "crashed"
            offsets[p] = offset + 1
    return "done"

log = Topic(3)
for n in range(1, 11):
    log.produce(f"order-{n % 4}", n)

for commit_first in (True, False):
    offsets, handled = [0, 0, 0], []
    consume(log, offsets, handled, commit_first, crash_at=6)
    consume(log, offsets, handled, commit_first)
    missing = sorted(set(range(1, 11)) - set(handled))
    repeated = sorted({v for v in handled if handled.count(v) > 1})
    name = "commit then process" if commit_first else "process then commit"
    print(f"{name}: missing {missing}, repeated {repeated}")

hot = Topic(3)
for n in range(100):
    hot.produce("big-customer" if n % 10 else f"other-{n}", n)
print("messages per partition:", [len(p) for p in hot.partitions])
EOF
python3 log.py
```

Expected: committing first loses message 6. Processing first handles message 6 twice. One busy key puts most messages in one partition.

### Break it

- Keep a set of handled message IDs and make the second case count 6 once.
- Change the number of partitions and see which keys move.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Running it

Watch consumer lag, under-replicated partitions, request latency, disk use and rebalances. Encrypt connections and give each application access to only its topics.

## Interview questions

### Basic

1. Queue or log: what is the difference?
2. What is a consumer group?

### Intermediate

3. How is order kept?
4. What does `acks=all` give you?

### Senior and staff

5. Can you deliver exactly once?
6. How do you choose the partition count?

### Scenario

7. Lag is growing and you already have as many consumers as partitions. What do you do?

## Answer outlines

### 1. Queue or log

A classic queue removes a message once handled. A log keeps it, and each group tracks its own position.

### 2. Group

Consumers that share a topic's partitions, each partition read by one of them.

### 3. Order

Only within a partition, so give related messages the same key.

### 4. acks=all

The write is on all in-sync replicas. Pair it with a minimum of two.

### 5. Exactly once

Within Kafka using transactions. Across outside systems, use at least once with idempotent processing.

### 6. Partitions

Target throughput divided by what one consumer can do, plus room to grow.

### 7. Lag

Speed up processing, batch, parallelise safely within a partition, or move to a new topic with more partitions.

## Quick recall

- Partitioned, replicated, append-only log.
- Order per key.
- Commit after processing.
- `acks=all` with `min.insync.replicas=2`.
- Plan for a full disk.

Review after 1, 3, 7, 21 and 60 days:

1. Why can adding partitions break order?
2. What causes at most once?
3. What is a dead letter queue?

## Wrapping up and further reading

A queue moves a problem in time. Say what happens while messages pile up, and what happens when one is delivered twice.

Further reading:

- [Apache Kafka: design](https://kafka.apache.org/42/design/design/)
- [Apache Kafka: KRaft](https://kafka.apache.org/42/operations/kraft/)
- [Slack: scaling the job queue](https://slack.engineering/scaling-slacks-job-queue/)
