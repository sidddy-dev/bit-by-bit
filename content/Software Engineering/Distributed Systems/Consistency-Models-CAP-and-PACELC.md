---
title: "Consistency models, CAP and PACELC"
date: 2026-12-29
tags: distributed-systems, consistency, cap, interview
---

Someone says, "our database is AP, so consistency does not matter here." What exactly did they give up, and when?

The short answer: a **consistency model** is a promise about which values a read may return. **CAP** says that during a network **partition** a system must choose between linearizable consistency and availability for every request. **PACELC** adds that **else**, when all is well, you still trade latency against consistency.

## Why it matters

These terms are often used loosely. Interviewers reward precise statements tied to what a user would see.

This builds on [fundamentals](Distributed-Systems-Fundamentals.md) and [replication](../../Databases/Replication.md).

## The pieces involved

| Model, strongest first | Promise |
|---|---|
| Linearizable | Behaves like one copy; a completed write is seen by all later reads |
| Sequential | One order for all, respecting each client's order |
| Causal | Causes are seen before effects |
| Read your writes, monotonic reads | Per client guarantees |
| Eventual | Replicas converge if writes stop |

Do not confuse these with **serializability**, which is about transactions over many objects.

```mermaid
flowchart TD
    P{"Network partition?"} -->|Yes| C["Choose: consistency or availability"]
    P -->|No| E["Else: latency or consistency"]
```

## CAP, stated carefully

- **C:** linearizability.
- **A:** every request to a working node gets a non-error answer.
- **P:** the network may lose messages between nodes.

Partitions happen, so you do not "choose P". You choose what to do **when** one occurs, possibly differently per operation.

A **CP** system refuses some requests on the minority side. An **AP** system answers, and may return old data or accept conflicting writes.

## Choosing per operation

| Data | Usually needs |
|---|---|
| Account balance, stock, unique names | Linearizable |
| Comments and replies | Causal |
| Your own profile edits | Read your writes |
| Like counts, view counts | Eventual |

Stronger consistency costs coordination, which costs latency and availability.

## Hands-on lab

Goal: partition two replicas and compare the two choices.

You need Python 3.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > cap.py <<'EOF'
class Cluster:
    def __init__(self, mode):
        self.mode, self.replicas, self.partitioned = mode, [{}, {}, {}], set()

    def reachable(self, node):
        side = node in self.partitioned
        return [i for i in range(3) if (i in self.partitioned) == side]

    def write(self, node, key, value):
        group = self.reachable(node)
        if self.mode == "CP" and len(group) < 2:
            return "refused"
        for i in group:
            self.replicas[i][key] = value
        return "ok"

    def read(self, node, key):
        if self.mode == "CP" and len(self.reachable(node)) < 2:
            return "refused"
        return self.replicas[node].get(key)

for mode in ("CP", "AP"):
    c = Cluster(mode)
    c.write(0, "seats", 1)
    c.partitioned = {2}
    print(mode, "| write on majority side:", c.write(0, "seats", 0),
          "| read on cut-off node:", c.read(2, "seats"),
          "| write there:", c.write(2, "seats", 5))
    c.partitioned = set()
    print(mode, "| after healing, replicas see:", [r.get("seats") for r in c.replicas])
EOF
python3 cap.py
```

Expected: CP refuses on the cut-off node and, after healing, two replicas have the new value while the third still needs to catch up. AP answers with the old value, accepts a conflicting write and leaves replicas disagreeing.

The model omits catch up and conflict resolution, which real systems must have.

### Break it

- Add a repair step after healing for each mode. Which value should win in AP?
- Partition so that no side has a majority, using five nodes in three groups.
- Make reads in CP skip the majority check and find the stale read.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Old data after write | Reading a replica | Stronger read or session guarantee |
| Writes fail in an outage | No majority | Expected for CP; check placement |
| Conflicting values | Concurrent writes | Merge rule or single writer |
| "Consistent" setting still stale | Meaning differs by product | Read the documentation |

## Production notes

- Write down the guarantee each operation needs.
- Test behaviour under partitions.
- Expose staleness where users care.

## Interview questions

### Basic

1. What does CAP say?
2. What is eventual consistency?

### Intermediate

3. Linearizable or serializable?
4. What does PACELC add?

### Senior and staff

5. Pick guarantees for a ticket booking system.
6. How do you give read your writes with replicas?

### Scenario

7. Users see replies before the comment. What guarantee is missing?

## Answer outlines

### 1. CAP

During a partition, linearizability and full availability cannot both hold.

### 2. Eventual

Copies converge once updates stop, with no promise about when.

### 3. Difference

Real time order on single objects against an equivalent serial order of transactions. Both together is strict serializability.

### 4. PACELC

The latency cost of consistency when nothing is broken.

### 5. Tickets

Linearizable seat allocation, eventual browsing and availability counts, and clear handling of stale views.

### 6. Read your writes

Route to the leader after writing or wait for a replica to reach the write's position.

### 7. Replies

Causal consistency.

## Quick recall

- CAP is about partitions.
- Choose per operation.
- Else: latency.
- Linearizable means one copy.
- Eventual has no deadline.

Review these after 1, 3, 7, 21 and 60 days:

1. Define A in CAP.
2. Order the models.
3. Which data needs linearizability?
4. What is causal consistency?
5. Why does PACELC matter daily?

## Wrapping up and further reading

Replace "consistent" with a sentence: after this write, who is guaranteed to see it, and when?

Further reading:

- [Jepsen: consistency models](https://jepsen.io/consistency)
- [Martin Kleppmann: please stop calling databases CP or AP](https://martin.kleppmann.com/2015/05/11/please-stop-calling-databases-cp-or-ap.html)
- [Daniel Abadi: consistency tradeoffs (PACELC)](https://www.cs.umd.edu/~abadi/papers/abadi-pacelc.pdf)
