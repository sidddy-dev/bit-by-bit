---
title: "AWS cost optimization"
date: 2026-12-29
tags: aws, cost, finops, interview
---

The monthly bill rose by 30% and nobody can say why. The first idea is to buy a long discount commitment. Why might that make things worse?

The short answer: first **see** who spends what, then **stop waste**, then **resize**, and only then **commit** to the steady part that remains. Committing first locks in the waste.

## Why it matters

Senior engineers are expected to treat cost as a design property. Interviewers ask where money goes and what you would trade to save it.

This builds on [compute](../Compute/EC2-Auto-Scaling-Spot-and-Graviton.md), [storage](../Storage/S3-EBS-EFS-and-Lifecycle.md) and [VPC networking](../Networking/VPC-Networking-Subnets-Routing-and-Security.md).

## The pieces involved

```mermaid
flowchart LR
    V["See: tags, accounts, reports"] --> W["Remove waste"]
    W --> R["Right-size and scale"]
    R --> C["Commit to the baseline"]
    C --> M["Monitor and repeat"]
    M --> V
```

| Where money often goes | Look for |
|---|---|
| Compute | Idle or oversized instances, no scaling |
| Storage | Unattached volumes, old snapshots, object versions |
| Data transfer | NAT processing, traffic between zones and regions |
| Databases | Oversized or forgotten instances |
| Observability | Logs and high cardinality metrics |

## Pricing choices

| Option | Commitment | Flexibility |
|---|---|---|
| On-Demand | None | Full |
| Compute Savings Plan | Spend per hour, 1 or 3 years | Across families and regions, includes Fargate and Lambda |
| EC2 Instance Savings Plan | Same | One family in one region, larger discount |
| Reserved Instances | A configuration or capacity | Service specific |
| Spot | None | Can be interrupted |

A commitment is paid **whether you use it or not**. Cover the floor of your usage, not the peak.

## Visibility

- Separate accounts per environment or team.
- Consistent tags, enforced when resources are created.
- Cost Explorer, detailed billing exports, budgets and anomaly detection.
- Compute Optimizer for sizing suggestions.

Show teams their own cost. Better still, use a **unit cost**, such as cost per thousand requests, so growth is not mistaken for waste.

## Savings in practice

1. Delete what nothing uses, after checking with an owner.
2. Schedule non-production to stop at night.
3. Right-size from at least a few weeks of data, including peaks.
4. Add autoscaling.
5. Try Graviton and Spot where safe.
6. Use gateway endpoints and keep chatty traffic close.
7. Set lifecycle and retention rules.
8. Then commit.

Every saving has a risk. Smaller instances reduce headroom, one zone reduces transfer cost and also resilience. Say the trade.

## Hands-on lab

Goal: find the commitment level that costs least for a daily usage pattern.

You need Python 3. The prices are invented to show the method.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > commit.py <<'EOF'
on_demand = 1.00      # per instance hour
committed = 0.70      # per instance hour, paid even when idle
usage = [4] * 8 + [10] * 10 + [4] * 6   # instances in each hour of a day

def daily_cost(commitment):
    return sum(commitment * committed + max(0, u - commitment) * on_demand for u in usage)

for level in (0, 4, 7, 10):
    print(f"commit {level:2}: {daily_cost(level):6.1f}")
best = min(range(11), key=daily_cost)
print("cheapest commitment:", best)

idle = [u - 2 for u in usage]
print(f"after removing 2 idle instances, keeping the old commitment: {sum(best * committed + max(0, u - best) * on_demand for u in idle):.1f}")
usage = idle
print("new cheapest commitment:", min(range(11), key=daily_cost))
EOF
python3 commit.py
```

Expected: committing to the floor of 4 is cheapest, and committing to the peak of 10 costs more than committing nothing at all. After removing waste, the old commitment is too large and the best level drops. This is why cleanup comes first.

### Break it

- Change the discount to 40% and see whether the best level moves.
- Make the busy period 20 hours and repeat.
- Add a weekend with low usage.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Troubleshooting

| Symptom | Likely cause | Check |
|---|---|---|
| Sudden rise | New resource, loop, traffic change | Group by service, usage type and tag |
| High data transfer | NAT, cross zone or region | Flow logs, usage types |
| Commitment unused | Workload moved or shrank | Utilisation report |
| Much spend unallocated | Missing tags | Tag coverage |
| Savings vanished | No owner or automation | Policy and regular review |

## Production notes

- Alarm on spending anomalies.
- Make cost visible in design reviews.
- Automate cleanup of temporary environments.
- Review commitments before they expire.
- Do not remove resilience to save money without agreement.

## Interview questions

### Basic

1. Savings Plan or Spot?
2. Why tag resources?

### Intermediate

3. How do you right-size safely?
4. Why is data transfer easy to miss?

### Senior and staff

5. Cut a large bill by 30% in one quarter.
6. How do you make teams care about cost?

### Scenario

7. Yesterday's spend tripled. What do you do?

## Answer outlines

### 1. Difference

A commitment for a discount on steady use, against spare capacity that can be taken back.

### 2. Tags

To assign spending to owners and purposes.

### 3. Right-size

Use representative data including peaks, change gradually, watch service indicators and keep rollback easy.

### 4. Transfer

It is spread across services and follows architecture, not any one resource.

### 5. Thirty percent

Break down the bill, take low risk waste first, then sizing and scheduling, then architecture, then commitments; give each item an owner and a measured result.

### 6. Culture

Visibility, unit costs, ownership, guardrails and recognition, not blame.

### 7. Spike

Find service, account and usage type, check for compromise or a runaway loop, stop the source, then add an alert or limit.

## Quick recall

- See, clean, size, commit.
- Commitments are paid regardless.
- Measure unit cost.
- Data transfer hides.
- State the trade.

Review these after 1, 3, 7, 21 and 60 days:

1. The order of the steps?
2. What should a commitment cover?
3. Two hidden costs?
4. What is a unit cost?
5. Why can savings add risk?

## Wrapping up and further reading

Treat a saving like any change: measure before, change carefully, measure after and name the owner.

Further reading:

- [AWS Well-Architected: cost optimization pillar](https://docs.aws.amazon.com/wellarchitected/latest/cost-optimization-pillar/welcome.html)
- [AWS: what are Savings Plans](https://docs.aws.amazon.com/savingsplans/latest/userguide/what-is-savings-plans.html)
- [FinOps Foundation framework](https://www.finops.org/framework/)
