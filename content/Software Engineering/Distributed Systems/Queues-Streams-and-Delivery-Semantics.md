---
title: "Queues, streams and delivery semantics"
date: 2026-12-29
tags: distributed-systems, kafka, messaging, interview
---

Order events arrive as "paid" before "created" for some customers, a restart processes yesterday's events again and one slow consumer is hours behind. What do you have to understand to fix each?

The short answer: a **queue** hands each message to one worker and removes it; a **stream** keeps an ordered **log** that many consumers read at their own pace. Ordering holds only **within a partition**, and delivery is usually **at least once**, so consumers must be idempotent.

## Why it matters

Messaging is in most designs. Interviewers ask about ordering, duplicates, replay, lag and what "exactly once" really covers.

This builds on [fundamentals](Distributed-Systems-Fundamentals.md) and [SQS and Lambda](../../AWS/Serverless/Lambda-API-Gateway-SQS-SNS-and-EventBridge.md).

## The pieces involved

```mermaid
flowchart LR
    P["Producers"] -->|key chooses partition| T0["Partition 0"]
    P --> T1["Partition 1"]
    P --> T2["Partition 2"]
    T0 --> C1["Consumer 1"]
    T1 --> C1
    T2 --> C2["Consumer 2"]
```

| Term (Kafka) | Meaning |
|---|---|
| Topic, partition | A named log, split for scale |
| Offset | Position in a partition |
| Consumer group | Consumers sharing the partitions of a topic |
| Lag | How far a group is behind |
| Retention | How long messages are kept, read or not |

A partition is read by one consumer in a group, so partitions limit parallelism.

## Delivery

| Semantics | Commit offset | Failure result |
|---|---|---|
| At most once | Before processing | Lost messages |
| At least once | After processing | Repeats |
| Exactly once | With the output, atomically | Effect once, within limits |

Kafka's idempotent producer and transactions give exactly once processing from Kafka to Kafka. Once you call an outside system, you need idempotency there.

## Durability and order

Replicate partitions and require acknowledgement from all in-sync replicas (`acks=all` with a sensible minimum). The same key goes to the same partition, which keeps one customer's events in order. Adding partitions changes that mapping.

## Back pressure and bad messages

Consumers pull, so lag grows instead of overwhelming them. Watch lag against retention: data can expire unread. Send messages that keep failing to a dead letter topic, knowing this breaks order for that key.

To publish an event and change a database together, write both in one transaction using an **outbox** table.

## Hands-on lab

Goal: see partitions, lag and replay.

You need Docker and about 1 GB of memory.

```bash
docker run -d --name lab-kafka apache/kafka:4.1.0 >/dev/null
kf() { local tool=$1; shift; docker exec -i lab-kafka /opt/kafka/bin/$tool.sh --bootstrap-server localhost:9092 "$@"; }
until kf kafka-topics --list >/dev/null 2>&1; do sleep 2; done

kf kafka-topics --create --topic orders --partitions 3
send() { printf '%s\n' "$@" | kf kafka-console-producer --topic orders --property parse.key=true --property key.separator=:; }
read_group() { kf kafka-console-consumer --topic orders --group "$1" --from-beginning --timeout-ms 8000 \
  --property print.key=true --property print.partition=true 2>/dev/null; }
lag() { kf kafka-consumer-groups --describe --group billing 2>/dev/null | awk '$2 == "orders" { total += $6 } END { print "billing lag:", total }'; }

send asha:created ben:created asha:paid ben:cancelled asha:shipped
echo "--- billing reads"; read_group billing
lag
send asha:returned ben:reopened
lag
echo "--- billing continues from its offset"; read_group billing
echo "--- a new group reads everything"; read_group audit | wc -l | tr -d ' '
echo "--- rewind billing and replay"
kf kafka-consumer-groups --group billing --topic orders --reset-offsets --to-earliest --execute >/dev/null
read_group billing | wc -l | tr -d ' '
```

Expected: all of one customer's events share a partition and appear in order. After two more messages the lag is 2, and billing receives only those. The new group and the rewound group each get all 7, because reading does not remove messages.

### Break it

- Send without keys and check whether one customer's events stay ordered.
- Start two consumers in one group and watch partitions split between them.
- Start four and see one sit idle.

### Clean up

```bash
docker rm -f -v lab-kafka
```

## Troubleshooting

| Symptom | Likely cause | Check |
|---|---|---|
| Lag grows | Slow consumer, too few partitions, hot key | Lag per partition |
| Repeated messages | Commit after crash, rebalance | Idempotency |
| Frequent rebalances | Processing exceeds poll limits | Consumer settings |
| Out of order | Several partitions or retries | Keys and producer settings |
| Data gone | Retention passed | Retention against lag |

## Production notes

- Alarm on lag in time.
- Choose partition count with growth in mind.
- Version message schemas compatibly.
- Secure brokers and topics.

## Interview questions

### Basic

1. Queue or stream?
2. What is a consumer group?

### Intermediate

3. How do you keep events in order?
4. At least once or at most once?

### Senior and staff

5. What does exactly once really give you?
6. How do you update a database and publish reliably?

### Scenario

7. One partition has a huge lag. Why, and what do you do?

## Answer outlines

### 1. Difference

Consume and remove against a retained log with offsets.

### 2. Group

Consumers that divide partitions among themselves.

### 3. Order

A key per entity, one partition, and care with retries and repartitioning.

### 4. Choice

Usually at least once with idempotent handling.

### 5. Exactly once

Atomic read, process and write inside Kafka; external effects still need idempotency.

### 6. Outbox

Write the event to a table in the same transaction and publish it afterwards.

### 7. Hot partition

A dominant key or a stuck message. Inspect, speed up or isolate that key, dead letter poison and rethink the key.

## Quick recall

- Order per partition.
- Groups share partitions.
- Commit after work.
- Replay is possible.
- Outbox for two writes.

Review these after 1, 3, 7, 21 and 60 days:

1. What limits consumer parallelism?
2. What is lag?
3. Why does a key matter?
4. What does `acks=all` wait for?
5. When can data be lost unread?

## Wrapping up and further reading

State the ordering and delivery guarantee you need before choosing a tool.

Further reading:

- [Apache Kafka: design](https://kafka.apache.org/documentation/#design)
- [Apache Kafka: semantics](https://kafka.apache.org/documentation/#semantics)
- [Transactional outbox pattern](https://microservices.io/patterns/data/transactional-outbox.html)
