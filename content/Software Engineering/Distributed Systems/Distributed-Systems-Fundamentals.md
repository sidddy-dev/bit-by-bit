---
title: "Distributed systems fundamentals"
date: 2026-12-29
tags: distributed-systems, fundamentals, interview
---

You send a payment request and no reply comes. Did it fail, or succeed and the reply got lost? You cannot tell. Most of distributed systems follows from that one fact.

The short answer: in a distributed system parts **fail independently**, messages can be **delayed, lost, repeated or reordered** and clocks disagree. Design for uncertainty with timeouts, **idempotency**, sequence numbers and agreement where it matters.

## Why it matters

Every system design answer rests on this. Interviewers probe what happens when a call times out.

Next in this series: [consistency and CAP](Consistency-Models-CAP-and-PACELC.md) and [consensus](Consensus-and-Raft.md).

## The pieces involved

```mermaid
sequenceDiagram
    participant C as Client
    participant S as Server
    C->>S: pay 10 (key k1)
    S->>S: charge
    S--xC: reply lost
    C->>S: retry pay 10 (key k1)
    S-->>C: already done
```

| Failure | What you see |
|---|---|
| Crash | No replies |
| Slow process or network | Replies late: looks like a crash |
| Partition | Groups of nodes cannot reach each other |
| Message loss or duplication | Missing or repeated work |
| Byzantine | Wrong or malicious answers |

You cannot reliably tell a slow node from a dead one. A timeout is a guess.

## Idempotency

An operation is idempotent if doing it twice has the effect of doing it once. Give each request a key, record the result with the effect in one transaction and return the stored result on a repeat.

## Time and order

Physical clocks drift and can jump. Do not use them alone to order events across machines.

- **Lamport clock:** a counter that respects cause and effect.
- **Vector clock:** also detects concurrency.
- **Sequence numbers** from one authority give a total order.

Use monotonic clocks to measure durations.

## Useful facts

- "Exactly once" delivery is not achievable in general; **at least once plus idempotency** gives the effect.
- The **two generals problem**: no number of acknowledgements gives certainty over a lossy link.
- More components mean more partial failures.

## Hands-on lab

Goal: see duplicates under retries, and why wall clocks mislead.

You need Python 3.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > unreliable.py <<'EOF'
import random

def run(idempotent):
    random.seed(2)
    charged, seen = [], set()

    def server(key):
        if idempotent and key in seen:
            return "ok"
        seen.add(key)
        charged.append(key)
        return "ok"

    for order in range(100):
        while True:
            if random.random() < 0.2:          # request lost
                continue
            server(order)
            if random.random() < 0.2:          # reply lost
                continue
            break
    name = "with keys" if idempotent else "no keys"
    print(f"{name:9}: 100 orders, {len(charged)} charges")

run(False)
run(True)

# A sends a message; B's clock is 2 s behind
send = {"wall": 100.0, "lamport": 1}
receive = {"wall": 98.5, "lamport": max(0, send["lamport"]) + 1}
for field in ("wall", "lamport"):
    order = "send first" if send[field] < receive[field] else "RECEIVE first"
    print(f"ordering by {field:7}: {order}")
EOF
python3 unreliable.py
```

Expected: without keys there are more charges than orders; with keys exactly 100. Ordering by wall clock says the message arrived before it was sent; the Lamport clock keeps cause before effect.

### Break it

- Forget the seen set between requests, as a restart would, and count again.
- Record the key before charging and crash in between.
- Add a third node and track vector clocks to find concurrent events.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Duplicate effects | Retries without keys | Idempotency |
| Events out of order | Clock skew, parallel paths | Sequence or version numbers |
| False failovers | Timeout too short, pauses | Tune, require several misses |
| Data diverges | Partition with both sides writing | Quorum or merge rules |

## Production notes

- Set timeouts and deadlines everywhere.
- Synchronise clocks and monitor drift.
- Make consumers idempotent.
- Test with injected delay and loss.

## Interview questions

### Basic

1. Why are distributed systems hard?
2. What is idempotency?

### Intermediate

3. A call timed out. What do you know?
4. Why not order events by timestamp?

### Senior and staff

5. Design a payment flow that never double charges.
6. What is a Lamport clock and what can it not tell you?

### Scenario

7. A node paused for 30 seconds and came back thinking it was still leader. What happens?

## Answer outlines

### 1. Hard

Partial failure, unreliable networks and no shared clock.

### 2. Idempotency

Repeating has no further effect.

### 3. Timeout

Only that no reply arrived in time; the work may have happened.

### 4. Timestamps

Skew and jumps reorder events.

### 5. Payment

Client key, unique constraint, atomic record with the effect, status query, and reconciliation with the provider.

### 6. Lamport

It orders causally related events, but a smaller number does not prove that one caused the other.

### 7. Old leader

Its actions must be rejected by term or fencing token.

## Quick recall

- Timeout means unknown.
- Retry needs idempotency.
- Clocks disagree.
- Slow looks dead.
- Fence old leaders.

Review these after 1, 3, 7, 21 and 60 days:

1. The two generals problem?
2. How do you get exactly once effects?
3. Lamport or vector clock?
4. Why monotonic time?
5. What is a partition?

## Wrapping up and further reading

At every arrow ask: what if this is lost, late or repeated?

Further reading:

- [Fallacies of distributed computing](https://en.wikipedia.org/wiki/Fallacies_of_distributed_computing)
- [Lamport: time, clocks and the ordering of events](https://lamport.azurewebsites.net/pubs/time-clocks.pdf)
- [AWS Builders' Library: making retries safe](https://aws.amazon.com/builders-library/making-retries-safe-with-idempotent-APIs/)
- [MIT 6.5840 distributed systems](https://pdos.csail.mit.edu/6.824/)
