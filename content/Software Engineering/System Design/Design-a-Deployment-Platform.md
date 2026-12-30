---
title: "Design a deployment platform"
date: 2026-12-29
tags: system-design, deployment, devops, platform, interview
---

Three hundred services, each deployed by its own script. A bad release reaches every region before anyone notices, and rolling back means finding the person who knows how. How would you design one platform that makes deploying safe and boring?

The short answer: a **control plane** records what should run where, **agents or controllers** in each environment make it so, releases go out in **waves**, automated **health checks** decide whether to continue and rolling back means pointing at the previous artifact.

## Why it matters

A platform design tests whether you can combine safety, usability and scale. It is very close to real DevOps work.

This builds on [artifacts and promotion](../../DevOps/CI-CD/Artifacts-Versioning-and-Promotion.md), [the CI system](Design-a-CI-System.md) and [job scheduling](Design-a-Distributed-Job-Scheduler.md).

## Requirements

- Deploy any service to many environments and regions.
- Progressive rollout with automatic stop and rollback.
- Show what is running, who changed it and when.
- Approvals and freezes where required.
- A platform outage must not stop running services.

Ask about database changes, how many deploys a day and how fast a rollback must be.

## The high-level design

```mermaid
flowchart LR
    U["Engineer or CI"] --> API["Release API"]
    API --> DB[("Desired state and history")]
    DB --> O["Rollout orchestrator"]
    O --> A1["Agent in cluster, region 1"]
    O --> A2["Agent in cluster, region 2"]
    M["Metrics"] --> O
    A1 --> S1["Services"]
    A2 --> S2["Services"]
```

| Part | Job |
|---|---|
| Release API | Accept intent: service, artifact, target |
| State store | Desired version and audit history |
| Orchestrator | Run waves, check health, pause or roll back |
| Agent | Pull desired state, apply it, report back |
| Health analysis | Compare new and old against thresholds |

## The deep parts

### Rollout state

```text
pending -> canary -> wave 1 -> wave 2 -> done
              \         \         \-> rolled back
```

Persist each step so that the orchestrator can restart and continue. Allow one active rollout per service and environment.

### Health

Compare the new version with the old one **running at the same time**, on error rate, latency and saturation, plus service-specific signals. Require enough traffic and time before judging. If data is missing, **stop**, do not continue.

### Blast radius

One canary, then one zone, one region and the rest, with a wait between. Never all regions together.

### Rollback and data

Rollback redeploys the previous artifact and configuration. It does not undo database changes, so require **backward compatible** changes: add, migrate, then remove in a later release.

### Push or pull

Agents that pull need no inbound access and keep reconciling if the control plane is away. Push gives immediate feedback but needs credentials to every target in one place.

### Making it usable

One simple default pipeline, a few knobs, clear reasons when it stops and an audited emergency path.

## Hands-on lab

Goal: build a rollout controller that stops a bad version.

You need Python 3.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > rollout.py <<'EOF'
import random

WAVES = [("canary", 1), ("zone", 10), ("region", 50), ("all", 100)]

def requests_failed(rate, n=2000):
    return sum(random.random() < rate for _ in range(n)) / n

def rollout(name, new_error_rate, old_error_rate=0.01):
    random.seed(7)
    print(name)
    for wave, percent in WAVES:
        new, old = requests_failed(new_error_rate), requests_failed(old_error_rate)
        healthy = new <= max(old * 2, 0.005)
        print(f"  {wave:6} {percent:3}%  new={new:.2%} old={old:.2%}  {'ok' if healthy else 'STOP'}")
        if not healthy:
            print(f"  rolled back with {percent}% of traffic exposed")
            return
    print("  complete")

rollout("good release", 0.011)
rollout("bad release", 0.08)
rollout("slightly worse release", 0.015)
EOF
python3 rollout.py
```

Expected: the good release completes. The bad one stops at the canary with 1% exposed. The slightly worse one passes this threshold although its error rate is clearly higher than before: a loose rule lets small regressions through.

### Break it

- Tighten the threshold until the slightly worse release stops, then check that the good one still passes over several seeds.
- Lower the sample size to 50 and watch the decisions become random.
- Make the metrics function return nothing and decide what the controller must do.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Failure handling

| Failure | Effect | Answer |
|---|---|---|
| Orchestrator crashes | Rollout paused | Persisted state, resume |
| Agent offline | Target stays on old version | Report as stale, alert |
| Metrics unavailable | Cannot judge | Pause |
| Bad change to the platform itself | Everything at risk | Deploy it in waves too, keep a manual path |
| Concurrent releases | Confused results | Lock per service and environment |

## Interview questions

### Basic

1. What is a canary?
2. Why record desired state?

### Intermediate

3. How do you decide a release is healthy?
4. How do you roll back?

### Senior and staff

5. How do you handle database changes?
6. How would you get 300 services onto the platform?

### Scenario

7. A bad release passed the canary and broke production. Why might that happen?

## Answer outlines

### 1. Canary

A small first share of traffic on the new version.

### 2. Desired state

It gives audit, repeatability and automatic repair.

### 3. Healthy

Compare against the baseline with enough samples, over enough time, on user-facing signals.

### 4. Rollback

Redeploy the previous artifact and configuration; keep it available and test the path.

### 5. Data

Expand, migrate and contract, with each step compatible with the previous version.

### 6. Adoption

Make it easier than the old way, migrate willing teams first, provide tooling and set a date for the rest.

### 7. Escape

Too little traffic, wrong metrics, slow leak, problem only at scale or in one region, or a dependency effect.

## Quick recall

- Desired state plus reconcile.
- Waves with health gates.
- Missing data means stop.
- Compatible data changes.
- Platform deploys carefully too.

Review these after 1, 3, 7, 21 and 60 days:

1. The rollout states?
2. Why compare with a live baseline?
3. What does rollback not undo?
4. Pull agent advantages?
5. Why lock per service?

## Wrapping up and further reading

Design the failure path first. A platform is judged by what happens on the bad day.

Further reading:

- [Google SRE book: release engineering](https://sre.google/sre-book/release-engineering/)
- [Google SRE workbook: canarying releases](https://sre.google/workbook/canarying-releases/)
- [AWS Builders' Library: automating safe deployments](https://aws.amazon.com/builders-library/automating-safe-hands-off-deployments/)
