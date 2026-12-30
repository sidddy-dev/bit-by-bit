---
title: "Design a multi-region active-active system"
date: 2026-12-29
tags: system-design, multi-region, consistency, reliability, interview
---

Users in India and the United States should both get fast responses, and losing a region should barely be noticed. So you run the service in both and let both accept writes. Then two people change the same record at the same moment. Which change survives?

The short answer: active-active is easy for stateless services and hard for data. Decide, **for each kind of data**, whether it has a single home, needs agreement across regions or can accept concurrent writes with a merge rule.

## Why it matters

It is a favourite senior design question because every choice has a cost. Saying "replicate the database" is where the question starts.

This builds on [high availability and disaster recovery](../../AWS/Reliability/High-Availability-and-Disaster-Recovery.md) and [scalability building blocks](Scalability-Building-Blocks.md).

## Requirements

- Why multiple regions: latency, availability or data residency?
- Which operations must be strongly consistent?
- What is the RPO and RTO?
- May data about some users leave their region?

A round trip between distant regions costs on the order of 100 to 250 ms. Any write that waits for another continent pays it.

## The high-level design

```mermaid
flowchart LR
    U1["Users, Asia"] --> GT["Global traffic routing"]
    U2["Users, America"] --> GT
    GT --> R1["Region A: full stack"]
    GT --> R2["Region B: full stack"]
    R1 <-->|replication| R2
```

Traffic is routed by DNS or anycast to a nearby healthy region. Each region has its own services, caches and queues, and avoids calling the other on the request path.

## The deep part: data

| Strategy | How | Fits | Cost |
|---|---|---|---|
| Home region per user | Writes go to the user's home | Accounts, orders | Remote writes for travellers, failover needed |
| Synchronous consensus | A majority of regions agree | Money, uniqueness | Every write is slower |
| Multi-leader, merge later | Each region writes, replicate | Carts, likes, presence | Conflicts |
| Read local, write global | One writer region | Read heavy data | Write latency, failover |

### Conflicts

- **Last write wins:** simple, silently loses updates and depends on clocks.
- **Version vectors:** detect that writes were concurrent.
- **CRDTs:** data types that merge in any order, such as counters and sets.
- **Application rules:** merge carts, or ask the user.

Some invariants cannot be merged. "Only one person gets this username" needs a single decider.

### Failover

With two regions, neither can tell whether the other has failed or the link has. A majority needs **three** places. When moving a user's home, stop writes in the old one (fence it) before accepting them in the new one, and expect to reconcile what had not replicated.

### Capacity and operations

Each region must absorb the other's traffic. Deploy region by region, so one bad change does not take both.

## Hands-on lab

Goal: lose an update with last write wins, and keep it with a mergeable counter.

You need Python 3.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > regions.py <<'EOF'
def last_write_wins(a, b):
    return max(a, b)          # (timestamp, value)

# both regions start at 100 and add likes at about the same time
asia = (1000.000 + 0.5, 100 + 7)      # this clock runs 0.5 s fast
america = (1000.200, 100 + 3)         # really written later
print("last write wins:", last_write_wins(asia, america)[1], "likes, should be", 100 + 7 + 3)

def increment(counter, region, n):
    counter = dict(counter)
    counter[region] = counter.get(region, 0) + n
    return counter

def merge(a, b):
    return {r: max(a.get(r, 0), b.get(r, 0)) for r in a.keys() | b.keys()}

base = {"seed": 100}
a = increment(base, "asia", 7)
b = increment(base, "america", 3)
for label, state in (("A then B", merge(a, b)), ("B then A", merge(b, a)), ("merged twice", merge(merge(a, b), b))):
    print(f"counter, {label:12}: {sum(state.values())}")

stock = 1
sold = [region for region in ("asia", "america") if stock >= 1]
print("last item sold in:", sold)
EOF
python3 regions.py
```

Expected: last write wins shows 107 and loses three likes, choosing the write that only looked later. The counter gives 110 in any order, even when merged twice. The last item is sold twice because each region checked its own copy.

### Break it

- Give the counter a decrement and find why one map is not enough.
- Fix the double sale with a single owner for the item.
- Calculate the added latency if a write needs two round trips between regions.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Failure handling

| Failure | Effect | Answer |
|---|---|---|
| Region lost | Its users move | Spare capacity, tested failover |
| Link between regions lost | Data diverges or writes stop | Chosen per data type in advance |
| Replication lag | Stale reads | Stick users to a region, show pending state |
| Global component fails | All regions affected | Minimise shared parts |

Watch replication lag, per-region errors and conflicts detected.

## Interview questions

### Basic

1. Active-active or active-passive?
2. Why is data the hard part?

### Intermediate

3. What is wrong with last write wins?
4. How do you route users?

### Senior and staff

5. Design a globally available shopping cart and checkout.
6. How do you handle a network split between two regions?

### Scenario

7. After failover, some recent orders are missing. Explain and respond.

## Answer outlines

### 1. Difference

All regions serve traffic against one waiting.

### 2. Data

Distance makes agreement slow, and independence creates conflicts.

### 3. Last write wins

Concurrent updates are dropped and clock skew picks winners.

### 4. Routing

Latency or geography based DNS or anycast with health checks, plus affinity.

### 5. Cart and checkout

Cart merges across regions; stock and payment have a single owner or consensus, with idempotency.

### 6. Split

For strict data, only the majority side writes; for mergeable data, continue and reconcile.

### 7. Missing

Asynchronous replication had not copied them. Recover from the old region when it returns, reconcile carefully and state the RPO.

## Quick recall

- Decide per data type.
- Distance costs latency.
- Last write wins loses data.
- Majority needs three.
- Capacity for failover.

Review these after 1, 3, 7, 21 and 60 days:

1. Four data strategies?
2. What can a CRDT counter do?
3. Which invariant cannot be merged?
4. Why fence on failover?
5. What limits RPO?

## Wrapping up and further reading

List the data, and for each say who may write it. Once that is clear, the rest of the design is manageable.

Further reading:

- [AWS: multi-region fundamentals](https://docs.aws.amazon.com/prescriptive-guidance/latest/aws-multi-region-fundamentals/introduction.html)
- [CRDT resources](https://crdt.tech)
- [Google Spanner paper (OSDI 2012)](https://research.google/pubs/spanner-googles-globally-distributed-database-2/)
