---
title: "AWS serverless and messaging: Lambda, SQS, SNS and EventBridge"
date: 2026-12-29
tags: aws, serverless, messaging, lambda, sqs, interview
---

A user uploads a file, and your API processes it before answering. It takes 40 seconds, the request times out, the user retries and now it is processed twice. How should this have been built?

The short answer: accept the request quickly, put the work on a **queue**, process it separately and make processing **idempotent**, because messages can arrive more than once. Messages that keep failing go to a **dead letter queue**.

## Why it matters

Asynchronous design appears in most system design interviews. Interviewers probe retries, ordering, duplicates and what happens when a consumer falls behind.

This builds on [compute](../Compute/EC2-Auto-Scaling-Spot-and-Graviton.md), [databases](../Databases/RDS-Aurora-DynamoDB-and-ElastiCache.md) and [retries with backoff](../../Software%20Engineering/Algorithms/Rate-Limiting-and-Retry-with-Backoff.md).

## The pieces involved

```mermaid
flowchart LR
    C["Client"] --> G["API Gateway"]
    G --> F1["Lambda: accept"]
    F1 --> Q[("SQS queue")]
    Q --> F2["Lambda: process"]
    Q -->|after repeated failure| D[("Dead letter queue")]
```

| Service | Shape | Use it to |
|---|---|---|
| SQS | Queue: each message handled by one consumer | Buffer work |
| SNS | Publish to many subscribers | Fan out |
| EventBridge | Route events by their content, and on schedules | Connect services |
| Kinesis Data Streams | Ordered, replayable stream | High volume events |

A common pattern is SNS or EventBridge sending to **one queue per consumer**, so each can fail and retry on its own.

## Lambda

Lambda runs a function per event and scales by running more copies.

- **Limits:** up to 15 minutes, and memory also sets the CPU share.
- **Cold start:** a new copy takes extra time to initialise. Smaller packages help; provisioned concurrency or SnapStart can reduce it for supported cases.
- **Concurrency:** there is an account and region limit. **Reserved concurrency** caps a function and guarantees it a share. It also protects a database from too many connections.
- **No lasting local state.** Temporary disk may or may not survive to the next call.
- **Retries** depend on how it was invoked: a synchronous caller handles them, asynchronous events are retried by Lambda, and queue messages return to the queue.

API Gateway has a short integration timeout by default, about 29 seconds, so long work belongs behind a queue. Return `202 Accepted` with a way to check status.

## SQS

1. A consumer **receives** a message, which becomes hidden for the **visibility timeout**.
2. It processes it and **deletes** it.
3. If it does not delete it in time, the message appears again.

| | Standard | FIFO |
|---|---|---|
| Delivery | At least once | Duplicates suppressed within a window |
| Order | Best effort | Per message group |
| Throughput | Very high | Limited, higher with many groups |

Set the visibility timeout longer than processing takes. With a Lambda consumer, AWS suggests at least six times the function timeout, and reporting **partial batch failures** so that good messages are not repeated.

Even with FIFO, make the effect idempotent: your code can succeed and then fail to delete.

## Hands-on lab

Goal: see redelivery, stop a duplicate effect and catch a poison message.

You need Python 3 and access to install packages. Everything runs in memory with [moto](https://docs.getmoto.org); no AWS account is used.

```bash
LAB=$(mktemp -d)
cd "$LAB"
python3 -m venv venv
./venv/bin/pip install -q moto boto3
cat > queue_lab.py <<'EOF'
import json, os, time
os.environ.update(AWS_ACCESS_KEY_ID="test", AWS_SECRET_ACCESS_KEY="test", AWS_DEFAULT_REGION="us-east-1")

import boto3
from moto import mock_aws

with mock_aws():
    sqs = boto3.client("sqs")
    dead = sqs.create_queue(QueueName="dead")["QueueUrl"]
    dead_arn = sqs.get_queue_attributes(QueueUrl=dead, AttributeNames=["QueueArn"])["Attributes"]["QueueArn"]
    work = sqs.create_queue(QueueName="work", Attributes={
        "VisibilityTimeout": "1",
        "RedrivePolicy": json.dumps({"deadLetterTargetArn": dead_arn, "maxReceiveCount": "3"}),
    })["QueueUrl"]

    for body in ("order-1", "poison"):
        sqs.send_message(QueueUrl=work, MessageBody=body)

    charged, seen, crashed = [], set(), False
    for _ in range(6):
        messages = sqs.receive_message(QueueUrl=work, MaxNumberOfMessages=10).get("Messages", [])
        for m in messages:
            body = m["Body"]
            if body == "poison":
                print("cannot process poison")
                continue
            if body in seen:
                print("already charged", body, "- skipping")
            else:
                charged.append(body)
                seen.add(body)
                print("charged", body)
            if not crashed:
                crashed = True
                print("crashed before deleting", body)
                continue
            sqs.delete_message(QueueUrl=work, ReceiptHandle=m["ReceiptHandle"])
        time.sleep(1.2)

    print("charges:", charged)
    leftovers = sqs.receive_message(QueueUrl=dead).get("Messages", [])
    print("dead letter queue:", [m["Body"] for m in leftovers])
EOF
./venv/bin/python queue_lab.py
```

Expected: `order-1` is charged once, delivered again after the simulated crash and skipped. The poison message fails three times and ends up in the dead letter queue.

The `seen` set only survives while the script runs. In a real system, record the ID in a database with a conditional write.

### Break it

- Remove the `seen` check and count the charges.
- Remove the redrive policy and see how often the poison message returns.
- Set the visibility timeout to 30 and watch the retry disappear from the run.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Troubleshooting

| Symptom | Likely cause | Check |
|---|---|---|
| Messages processed twice | Visibility timeout too short, no idempotency | Duration against timeout |
| Queue age keeps rising | Consumers slow or throttled | Oldest message age, concurrency |
| Lambda throttled | Concurrency limit | Throttle metric |
| Database overloaded | Too many function copies | Reserved concurrency, proxy |
| Events never arrive | Rule pattern or permissions | Rule metrics, target policy |

## Production notes

- Alarm on the age of the oldest message and anything in a dead letter queue.
- Have a tested way to replay dead letters after a fix.
- Keep messages small and put large data in S3.
- Carry a correlation ID through every step.
- Watch cost per request at high volume, where containers may be cheaper.

## Interview questions

### Basic

1. Queue or publish and subscribe?
2. What is a cold start?

### Intermediate

3. What is the visibility timeout?
4. What is a dead letter queue for?

### Senior and staff

5. How do you get the effect of exactly once?
6. Lambda or containers?

### Scenario

7. The queue holds a million messages and grows. What do you do?

## Answer outlines

### 1. Difference

One consumer takes each message against every subscriber getting a copy.

### 2. Cold start

The delay while a new execution environment starts and initialises.

### 3. Visibility

The period a received message is hidden from others.

### 4. Dead letters

Sets aside messages that keep failing, for inspection and replay.

### 5. Exactly once

At least once delivery plus idempotent processing with a stored key.

### 6. Choice

Lambda suits spiky, short, event driven work with little operation; containers suit steady load, long tasks and more control.

### 7. Backlog

Find whether consumers fail or are merely slow, check downstream limits, scale within them, shed or prioritise, and watch the age against retention so nothing expires unseen.

## Quick recall

- Accept fast, work later.
- At least once, so be idempotent.
- Timeout longer than the work.
- Dead letter the poison.
- Concurrency protects downstreams.

Review these after 1, 3, 7, 21 and 60 days:

1. What makes a message reappear?
2. SNS or SQS?
3. How does FIFO order messages?
4. Why cap Lambda concurrency?
5. What do you alarm on?

## Wrapping up and further reading

For each step in an asynchronous design, ask what happens if it runs twice and what happens if it never succeeds.

Further reading:

- [AWS: SQS visibility timeout](https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/sqs-visibility-timeout.html)
- [AWS: using Lambda with SQS](https://docs.aws.amazon.com/lambda/latest/dg/with-sqs.html)
- [AWS: Lambda concurrency](https://docs.aws.amazon.com/lambda/latest/dg/lambda-concurrency.html)
- [AWS: what is Amazon EventBridge](https://docs.aws.amazon.com/eventbridge/latest/userguide/eb-what-is.html)
