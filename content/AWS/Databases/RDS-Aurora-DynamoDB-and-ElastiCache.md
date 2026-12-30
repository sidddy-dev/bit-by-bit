---
title: "AWS databases: RDS, Aurora, DynamoDB and ElastiCache"
date: 2026-12-29
tags: aws, database, dynamodb, rds, interview
---

A new service needs to store orders. Someone says "use DynamoDB, it scales". Three months later the business wants a report nobody planned for, and it means reading the whole table. How should you have chosen?

The short answer: write down how the data will be **read and written** first. Relational databases (RDS, Aurora) suit flexible queries and transactions across related data. DynamoDB suits known access patterns at any scale. ElastiCache holds copies for speed.

## Why it matters

Choosing a data store is central to design interviews, and it is costly to change. Interviewers want reasons tied to access patterns, consistency and failure, not brand preference.

This builds on [storage](../Storage/S3-EBS-EFS-and-Lifecycle.md) and [the distributed cache design](../../Software%20Engineering/System%20Design/Design-a-Distributed-Cache.md).

## The pieces involved

| Service | Model | Strength | Watch for |
|---|---|---|---|
| RDS | Managed PostgreSQL, MySQL and others | Familiar SQL | Writes limited by one primary |
| Aurora | MySQL and PostgreSQL compatible, shared storage | Faster failover, many replicas | Still one writer in the usual setup |
| DynamoDB | Key value and document | Scales horizontally, no servers | Queries must be designed in advance |
| ElastiCache | In memory: Valkey, Redis OSS, Memcached | Very fast reads | Not your source of truth |

```mermaid
flowchart TD
    A{"Are the access patterns known and simple?"} -->|No| R["RDS or Aurora"]
    A -->|Yes| B{"Need joins or ad hoc queries?"}
    B -->|Yes| R
    B -->|No| D["DynamoDB"]
```

## RDS and Aurora

- **Multi-AZ** is for availability: a synchronous standby takes over on failure. A classic Multi-AZ instance standby cannot serve reads; the Multi-AZ cluster option has readable standbys.
- **Read replicas** scale reads and are asynchronous, so they can lag.
- **Aurora** keeps six copies of data across three zones, and replicas share that storage.
- **Backups:** automated backups allow point in time restore into a **new** instance.
- **Connections** are limited and costly. Many short lived clients need a pool, such as RDS Proxy.

A failover changes where the writer is. Applications must reconnect and not cache the old address for long.

## DynamoDB

- Every item has a **partition key** and optionally a **sort key**. The partition key is hashed to choose where it lives.
- `Query` reads one partition efficiently. `Scan` reads everything.
- A **global secondary index** offers another key. Its reads are eventually consistent.
- **Conditional writes** and **transactions** prevent lost updates.
- Capacity is **on demand** or **provisioned**.
- An item is at most 400 KB.

A **hot partition** happens when one key takes most traffic. Each partition has its own throughput limit, so choose keys that spread load.

Global tables replicate to several regions. Understand how conflicting writes are resolved in the mode you choose.

## ElastiCache

Put it in front of a database for repeated reads, sessions or counters. Plan for it being empty, and decide how entries are invalidated.

## Hands-on lab

Goal: see a query, the cost of a scan and a conditional write.

You need Python 3 and access to install packages. Everything runs in memory with [moto](https://docs.getmoto.org); no AWS account is used.

```bash
LAB=$(mktemp -d)
cd "$LAB"
python3 -m venv venv
./venv/bin/pip install -q moto boto3
cat > ddb.py <<'EOF'
import os
os.environ.update(AWS_ACCESS_KEY_ID="test", AWS_SECRET_ACCESS_KEY="test", AWS_DEFAULT_REGION="us-east-1")

import boto3
from boto3.dynamodb.conditions import Attr, Key
from botocore.exceptions import ClientError
from moto import mock_aws

with mock_aws():
    table = boto3.resource("dynamodb").create_table(
        TableName="orders",
        KeySchema=[{"AttributeName": "customer", "KeyType": "HASH"},
                   {"AttributeName": "order_date", "KeyType": "RANGE"}],
        AttributeDefinitions=[{"AttributeName": "customer", "AttributeType": "S"},
                              {"AttributeName": "order_date", "AttributeType": "S"}],
        BillingMode="PAY_PER_REQUEST",
    )
    with table.batch_writer() as batch:
        for c in range(100):
            for d in range(1, 11):
                batch.put_item(Item={"customer": f"c{c}", "order_date": f"2026-12-{d:02d}",
                                     "status": "late" if (c, d) == (7, 3) else "ok", "version": 1})

    result = table.query(KeyConditionExpression=Key("customer").eq("c7"),
                         ScanIndexForward=False, Limit=3)
    print("latest 3 for c7:", [i["order_date"] for i in result["Items"]])

    result = table.scan(FilterExpression=Attr("status").eq("late"))
    print("late orders: returned", result["Count"], "after reading", result["ScannedCount"])

    key = {"customer": "c7", "order_date": "2026-12-03"}
    for worker in ("A", "B"):
        try:
            table.update_item(
                Key=key,
                UpdateExpression="SET #s = :s, version = :new",
                ConditionExpression="version = :seen",
                ExpressionAttributeNames={"#s": "status"},
                ExpressionAttributeValues={":s": f"handled by {worker}", ":new": 2, ":seen": 1},
            )
            print("worker", worker, "updated")
        except ClientError as error:
            print("worker", worker, "refused:", error.response["Error"]["Code"])
EOF
./venv/bin/python ddb.py
```

Expected: the query returns the three newest dates for one customer. The scan reads all 1,000 items to return one. Worker A updates; worker B, holding the old version, gets `ConditionalCheckFailedException`.

### Break it

- Add a global secondary index on `status` and replace the scan with a query.
- Remove the condition and see whose write wins.
- Make every item use the same partition key and describe the effect at scale.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Troubleshooting

| Symptom | Likely cause | Check |
|---|---|---|
| Throttled DynamoDB requests | Capacity or a hot key | Metrics, Contributor Insights |
| Too many connections | No pooling | Connection count, proxy |
| Stale reads | Replica or index lag | Replica lag, read the primary |
| Slow queries | Missing index, bad plan | Performance Insights, `EXPLAIN` |
| Errors after failover | Cached address or dead connections | Client retry and DNS settings |

## Production notes

- Test restore and failover, and measure the time.
- Put databases in private subnets with encryption.
- Keep credentials in a secrets store and rotate them.
- Alarm on storage, connections, lag and throttling.
- Change schemas in steps that old code can tolerate.

## Interview questions

### Basic

1. Relational or key value?
2. Multi-AZ or read replica?

### Intermediate

3. Query or scan?
4. How do you avoid lost updates?

### Senior and staff

5. Model orders for a shop in DynamoDB.
6. How would you move from one RDS instance to a sharded or multi-region design?

### Scenario

7. The database CPU is at 100%. What do you do?

## Answer outlines

### 1. Choice

Decide by access patterns, transactions, query flexibility, scale and team skill.

### 2. Difference

Availability against read scaling.

### 3. Query

A query uses the key; a scan examines every item.

### 4. Lost updates

Conditional writes or version columns, or transactions with appropriate locking.

### 5. Orders

List the reads first, choose a partition key with many values, use the sort key for time, add an index for other lookups and handle reporting by exporting elsewhere.

### 6. Scale

Fix queries and indexes, cache, add replicas, grow the instance, split by domain and shard only when needed, with a migration that runs both and verifies.

### 7. CPU

Find the top queries and what changed, stop runaway work, add an index or cache, and scale up as a short term relief.

## Quick recall

- Access patterns first.
- Multi-AZ for failure, replicas for reads.
- Scan reads everything.
- Spread partition keys.
- Cache is a copy.

Review these after 1, 3, 7, 21 and 60 days:

1. Which index reads are only eventually consistent?
2. Why pool connections?
3. What is a hot partition?
4. How does a version check work?
5. Where does a point in time restore go?

## Wrapping up and further reading

Say the queries out loud before naming a database. The right choice usually follows.

Further reading:

- [AWS: RDS Multi-AZ deployments](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/Concepts.MultiAZ.html)
- [AWS: Aurora storage](https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/Aurora.Overview.StorageReliability.html)
- [AWS: DynamoDB partition key design](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/bp-partition-key-design.html)
- [The Dynamo paper](https://www.allthingsdistributed.com/files/amazon-dynamo-sosp2007.pdf)
