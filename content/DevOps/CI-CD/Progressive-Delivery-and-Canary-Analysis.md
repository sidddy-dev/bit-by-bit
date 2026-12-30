---
title: "Progressive delivery and automated canary analysis"
date: 2026-12-29
tags: ci-cd, canary, argo-rollouts, reliability, interview
---

The canary shows an error rate of 1.2% against 1.0% for the old version. Is the new release worse, or is that noise? A person guessing at 5 p.m. is not a reliable answer.

The short answer: **progressive delivery** increases traffic in steps and lets **measurements** decide whether to continue. That needs a live baseline, enough samples, clear thresholds and an automatic abort.

## Why it matters

It is how large organisations release often without large outages. Interviewers probe how the decision is made and where it fails.

This builds on [deployment strategies](Deployment-Strategies-and-Rollback.md) and [the deployment platform design](../../Software%20Engineering/System%20Design/Design-a-Deployment-Platform.md).

## The pieces involved

```mermaid
flowchart LR
    S1["5%"] --> A{"Analysis"}
    A -->|pass| S2["25%"] --> B{"Analysis"}
    B -->|pass| S3["100%"]
    A -->|fail| R["Abort, route to stable"]
    B -->|fail| R
```

| Tool | Approach |
|---|---|
| Argo Rollouts | A `Rollout` resource with steps and analysis |
| Flagger | Adds progressive delivery around a Deployment |

Both can shift traffic through a supported ingress or service mesh and query a metrics system.

```yaml
strategy:
  canary:
    steps:
      - setWeight: 5
      - pause: {duration: 10m}
      - analysis:
          templates:
            - templateName: error-rate
      - setWeight: 25
      - pause: {duration: 10m}
```

This is an illustration of an Argo Rollouts strategy, not a complete manifest. Without a traffic router, weights are only approximated by pod counts.

## Judging a canary

- Compare with a **baseline running at the same time**, ideally one freshly started like the canary.
- Use **error rate, latency percentiles, saturation** and one or two business signals.
- Require a minimum number of requests.
- Treat **no data as failure**.
- Include an absolute limit, so a bad baseline does not excuse a bad canary.

### Noise

With few requests, a difference can be chance. A statistical test estimates whether it is larger than expected. Low traffic services need longer windows or synthetic traffic.

Checking many metrics repeatedly also raises the chance of a false alarm. Keep the set small.

## What canaries miss

Slow memory leaks, problems at peak only, rare code paths, data corruption that looks like success and effects on users outside the canary. Add soak time, staged regions and alerts after completion.

## Hands-on lab

Goal: see how sample size changes a decision.

You need Python 3. The test compares two error proportions.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > analyse.py <<'EOF'
from math import erfc, sqrt

def p_value(errors_new, n_new, errors_old, n_old):
    p_new, p_old = errors_new / n_new, errors_old / n_old
    pooled = (errors_new + errors_old) / (n_new + n_old)
    spread = sqrt(pooled * (1 - pooled) * (1 / n_new + 1 / n_old))
    if spread == 0:
        return 1.0
    return 0.5 * erfc((p_new - p_old) / spread / sqrt(2))

for n in (500, 5_000, 50_000):
    new, old = round(n * 0.012), round(n * 0.010)
    p = p_value(new, n, old, n)
    print(f"{n:6} requests each, 1.2% vs 1.0%: p = {p:.4f} -> {'worse' if p < 0.01 else 'cannot tell'}")

p = p_value(40, 500, 5, 500)
print(f"   500 requests each, 8.0% vs 1.0%: p = {p:.4f} -> {'worse' if p < 0.01 else 'cannot tell'}")
EOF
python3 analyse.py
```

Expected: a small difference cannot be distinguished from chance with 500 or 5,000 requests, and can with 50,000. A large difference is clear even with 500.

### Break it

- Find roughly how many requests are needed to detect 1.1% against 1.0%.
- Run the test every minute on random data with no real difference and count false alarms.
- Change the threshold to 0.05 and weigh more false alarms against faster detection.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Frequent false aborts | Little traffic, noisy metric | Longer window, fewer metrics |
| Bad release passes | Metric does not see the fault | Add user-facing signals |
| Analysis errors | Query or metrics system | Fail safe and alert |
| Weights inaccurate | No traffic router | Configure one |
| Canary always slower | Cold caches | Warm up, fresh baseline |

## Production notes

- Label metrics with the version.
- Let a person pause and abort.
- Record why each rollout stopped.
- Review thresholds after incidents.
- Start with one service and simple rules.

## Interview questions

### Basic

1. What is progressive delivery?
2. What is a baseline?

### Intermediate

3. Which metrics judge a canary?
4. Why require a minimum sample?

### Senior and staff

5. How do you canary a service with little traffic?
6. How would you introduce automated analysis to many teams?

### Scenario

7. Canaries pass but incidents still follow releases. Why?

## Answer outlines

### 1. Progressive delivery

Staged exposure with automated decisions.

### 2. Baseline

The current version measured under the same conditions.

### 3. Metrics

Errors, latency, saturation and business outcomes.

### 4. Sample

Otherwise noise drives the decision.

### 5. Little traffic

Longer windows, synthetic tests, mirrored traffic or larger steps with close watching.

### 6. Adoption

Default metrics from the platform, observe-only mode first, then enforce, with team-specific checks.

### 7. Incidents

Wrong signals, too short, not representative, slow failures or changes not covered such as configuration.

## Quick recall

- Steps with gates.
- Live baseline.
- Enough samples.
- No data means stop.
- Canaries miss slow faults.

Review these after 1, 3, 7, 21 and 60 days:

1. Why a concurrent baseline?
2. What makes a decision noisy?
3. Two faults a canary misses?
4. What does an abort do?
5. Why keep the metric set small?

## Wrapping up and further reading

Automate the decision only after you can explain how a good engineer would make it.

Further reading:

- [Argo Rollouts: analysis and progressive delivery](https://argo-rollouts.readthedocs.io/en/stable/features/analysis/)
- [Flagger: how it works](https://docs.flagger.app/usage/how-it-works)
- [Google SRE workbook: canarying releases](https://sre.google/workbook/canarying-releases/)
