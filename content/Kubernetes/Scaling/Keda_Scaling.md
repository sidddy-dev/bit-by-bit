---
title: KEDA (Kubernetes Event-driven Autoscaling)
date: 2026-11-15
---

# KEDA: Kubernetes Event-driven Autoscaling

> **TL;DR:** **KEDA** lets Kubernetes scale workloads on *events* (queue depth, stream lag, Prometheus queries, cloud metrics) instead of only CPU and memory. It can also **scale to zero**. Under the hood it does not replace the HPA: it feeds external metrics *into* a native HPA and handles the 0 ↔ 1 transition itself.

---

## Contents

1. [The Problem with Native HPA](#1-the-problem-with-native-hpa)
2. [What is KEDA?](#2-what-is-keda)
3. [How KEDA Works Under the Hood](#3-how-keda-works-under-the-hood)
4. [Anatomy of a ScaledObject](#4-anatomy-of-a-scaledobject)
5. [What KEDA Creates for You](#5-what-keda-creates-for-you)
6. [Live Walkthrough: `ai-memory-worker-prod`](#6-live-walkthrough-ai-memory-worker-prod)
7. [Native HPA vs. KEDA at a Glance](#7-native-hpa-vs-keda-at-a-glance)
8. [Key Takeaways](#8-key-takeaways)

---

## 1. The Problem with Native HPA

Native HPA only sees metrics from inside the cluster: **CPU** and **Memory**. In modern distributed systems (microservices, asynchronous workers, event-driven pipelines) that is often the wrong signal.

| Limitation | What goes wrong |
|---|---|
| **Queue lag is invisible** | A background worker on an SQS, Kafka, RabbitMQ, Redis, or Temporal queue may sit at 5% CPU while 50,000 jobs pile up. Native HPA never scales it up. |
| **No scale-to-zero** | By default `minReplicas` cannot be 0, so you pay for at least one pod 24/7, even with zero work to do. |
| **No external metrics** | Native HPA cannot query AWS CloudWatch, Datadog, Prometheus queries, or external databases without you building custom metric adapters. |

---

## 2. What is KEDA?

KEDA is an open-source **CNCF project** that acts as an **event-driven metric adapter and activator** for Kubernetes. It introduces two main Custom Resource Definitions (CRDs):

| CRD | Purpose |
|---|---|
| **`ScaledObject`** | Defines *how* a Deployment/StatefulSet scales and *what triggers it* (Redis queue length, Kafka lag, HTTP rate, ...) |
| **`TriggerAuthentication`** | Securely provides credentials (IAM roles, Vault, Secrets) so KEDA can talk to the external system (AWS SQS, Temporal, Datadog, ...) |

---

## 3. How KEDA Works Under the Hood

KEDA has two main components:

| Component | Responsibility |
|---|---|
| **KEDA Operator** (controller) | Handles scaling **0 → 1** and **1 → 0** (the "activator") |
| **KEDA Metrics Server** | Implements the Kubernetes **External Metrics API** so metrics can feed the native HPA |

The key insight: **KEDA owns the 0 ↔ 1 transition, and a plain native HPA owns 1 ↔ N.**

```
[ External Event Source ] (e.g., Temporal / Redis / SQS / Kafka)
           │
           │ 1. KEDA periodically polls the queue depth/metric
           ▼
   ┌───────────────────────────────────────────────┐
   │                 KEDA Operator                 │
   │                                               │
   │  If Queue > 0 and Pods == 0:                  │
   │  --> "Activator" scales Deployment 0 -> 1     │
   │                                               │
   │  If Queue == 0 for idle period:               │
   │  --> Scales Deployment 1 -> 0 (Scale to Zero) │
   └───────────────────────┬───────────────────────┘
                           │
                           │ 2. Exposes metric via External Metrics API
                           ▼
   ┌───────────────────────────────────────────────┐
   │              KEDA Metrics Server              │
   └───────────────────────┬───────────────────────┘
                           │
                           │ 3. Feeds metric (e.g., 20 jobs/pod)
                           ▼
   ┌───────────────────────────────────────────────┐
   │           Native Kubernetes HPA               │
   │          (Named: keda-hpa-...)                │
   │                                               │
   │  Uses standard math to scale from 1 -> 200    │
   └───────────────────────┬───────────────────────┘
                           │
                           │ 4. Scales target pods
                           ▼
            ┌─────────────────────────────┐
            │         Deployment          │
            │   (Worker / Consumer Pods)  │
            └─────────────────────────────┘
```

---

## 4. Anatomy of a ScaledObject

Here is a simplified `ScaledObject`, modeled on the Temporal worker in `ai-memory-worker-prod`:

```yaml
apiVersion: keda.sh/v1alpha1
kind: ScaledObject
metadata:
  name: ai-memory-worker-temporal-worker-scaledobject
  namespace: ai-memory-worker-prod
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: ai-memory-worker-temporal-worker
  minReplicaCount: 1      # Or 0 if scale-to-zero is enabled
  maxReplicaCount: 200    # As seen in your cluster!
  pollingInterval: 15     # Check external trigger every 15s
  cooldownPeriod: 300     # Wait 5 mins after last event before scaling down
  triggers:
  - type: temporal        # Can be redis, aws-sqs, prometheus, kafka, etc.
    metadata:
      endpoint: "temporal.kaas.internal:7233"
      namespace: "ai-memory"
      taskQueue: "memory-tasks"
      targetQueueLength: "20"  # Target 20 jobs per pod
```

**Field guide**

| Field | Meaning |
|---|---|
| `scaleTargetRef` | The workload KEDA scales |
| `minReplicaCount` / `maxReplicaCount` | Bounds. Set min to `0` to enable scale-to-zero |
| `pollingInterval` | How often KEDA checks the external source (seconds) |
| `cooldownPeriod` | How long to wait after the last active event before scaling **to zero**. It only applies to the 1 → 0 step, so it has no effect when `minReplicaCount` is 1 |
| `triggers` | One or more event sources. Each has a `type` and scaler-specific `metadata` |
| `targetQueueLength` | The "jobs per pod" goal that drives the replica math |

> **Note:** this sample is simplified. The real object in section 6 uses `targetQueueSize`, `activationTargetQueueSize`, `queueTypes`, an `authenticationRef`, and custom HPA `behavior`. Trigger metadata field names vary by scaler, so check the scaler's docs.

---

## 5. What KEDA Creates for You

When you apply a ScaledObject, KEDA automatically creates and manages a native HPA named:

```
keda-hpa-ai-memory-worker-temporal-worker-scaledobject
```

with a metric target of `0/20 (avg)`. You never edit this HPA directly. You change the ScaledObject and KEDA reconciles it.

**The replica math** (target of 20 jobs per pod):

| Tasks in queue | Calculation | Result |
|---|---|---|
| 0 | `0 / 20` | Replicas = 1 (the minimum), or 0 if scale-to-zero is enabled |
| 100 | `100 / 20 = 5` | HPA scales to **5 pods** |

---

## 6. Live Walkthrough: `ai-memory-worker-prod`

### 6.1 The generated HPA

```bash
kubectl get hpa -n ai-memory-worker-prod
```

```text
NAME                                                     REFERENCE                                     TARGETS      MINPODS   MAXPODS   REPLICAS   AGE
keda-hpa-ai-memory-worker-temporal-worker-scaledobject   Deployment/ai-memory-worker-temporal-worker   0/20 (avg)   1         200       1          93d
```

`0/20 (avg)` means the queue is empty (0 jobs per pod against a target of 20), and the workload is sitting at its minimum of 1 pod.

### 6.2 The ScaledObject at a glance

```bash
kubectl get scaledobject -n ai-memory-worker-prod
```

```text
NAME                                            SCALETARGETKIND      SCALETARGETNAME                    MIN   MAX   READY   ACTIVE   FALLBACK   PAUSED   TRIGGERS   AUTHENTICATIONS                              AGE
ai-memory-worker-temporal-worker-scaledobject   apps/v1.Deployment   ai-memory-worker-temporal-worker   1     200   True    False    False      False    temporal   ai-memory-worker-temporal-worker-keda-auth   93d
```

| Column | Value | Meaning |
|---|---|---|
| `READY` | True | The ScaledObject is valid and KEDA can act on it |
| `ACTIVE` | False | No trigger is currently firing (the queue is idle) |
| `FALLBACK` | False | No fallback replica count is in effect |
| `PAUSED` | False | Autoscaling has not been paused |
| `AUTHENTICATIONS` | `...-keda-auth` | The credentials object used to reach Temporal |

### 6.3 Full ScaledObject description

```bash
kubectl describe scaledobject -n ai-memory-worker-prod
```

```text
Name:         ai-memory-worker-temporal-worker-scaledobject
Namespace:    ai-memory-worker-prod
Labels:       acquia.io/bu=dc
              acquia.io/consumer=AI-Agentic-Memory
              acquia.io/created_for=system
              acquia.io/expiry=9999-01-01
              acquia.io/fedramp=true
              acquia.io/hipaa=true
              acquia.io/irap=true
              acquia.io/owner=AI-Agentic-Memory
              acquia.io/pci=true
              acquia.io/stage=prod
              app.kubernetes.io/component=temporal-worker
              app.kubernetes.io/instance=ai-memory-worker-prod
              app.kubernetes.io/managed-by=Helm
              app.kubernetes.io/name=ai-memory-worker
              app.kubernetes.io/part-of=ai-agentic-memory
              app.kubernetes.io/version=0.1.0
              cortex.io/tag=acquia.ai-memory-worker
              helm.sh/chart=ai-memory-worker-0.1.0
              scaledobject.keda.sh/name=ai-memory-worker-temporal-worker-scaledobject
Annotations:  argocd.argoproj.io/tracking-id:
                ai-memory-worker-prod:keda.sh/ScaledObject:ai-memory-worker-prod/ai-memory-worker-temporal-worker-scaledobject
API Version:  keda.sh/v1alpha1
Kind:         ScaledObject
Metadata:
  Creation Timestamp:  2026-08-13T15:40:42Z
  Finalizers:
    finalizer.keda.sh
  Generation:        3
  Resource Version:  6823359993
  UID:               5bd2ea07-ca91-4357-bcfb-3213bf662cea
Spec:
  Advanced:
    Horizontal Pod Autoscaler Config:
      Behavior:
        Scale Down:
          Policies:
            Period Seconds:              60
            Type:                        Pods
            Value:                       1
          Stabilization Window Seconds:  300
        Scale Up:
          Policies:
            Period Seconds:              60
            Type:                        Pods
            Value:                       10
          Stabilization Window Seconds:  30
    Scaling Modifiers:
  Cooldown Period:    300
  Max Replica Count:  200
  Min Replica Count:  1
  Polling Interval:   15
  Scale Target Ref:
    Name:  ai-memory-worker-temporal-worker
  Triggers:
    Authentication Ref:
      Name:  ai-memory-worker-temporal-worker-keda-auth
    Metadata:
      Activation Target Queue Size:  0
      Endpoint:                      kaas-temporal.us-east-1.prod.kaas.acquia.io:8443
      Namespace:                     ai-memory-worker
      Queue Types:                   workflow,activity
      Target Queue Size:             20
      Task Queue:                    ai-memory-worker-prod
      Tls Server Name:               temporal-frontend
    Type:                            temporal
Status:
  Authentications Types:  ai-memory-worker-temporal-worker-keda-auth
  Conditions:
    Message:  ScaledObject is defined correctly and is ready for scaling
    Reason:   ScaledObjectReady
    Status:   True
    Type:     Ready
    Message:  Scaling is not performed because triggers are not active
    Reason:   ScalerNotActive
    Status:   False
    Type:     Active
    Message:  No fallbacks are active on this scaled object
    Reason:   NoFallbackFound
    Status:   False
    Type:     Fallback
    Status:   False
    Type:     Paused
  External Metric Names:
    s0-temporal-ai-memory-worker-ai-memory-worker-prod
  Hpa Name:                keda-hpa-ai-memory-worker-temporal-worker-scaledobject
  Last Active Time:        2026-10-23T08:50:42Z
  Original Replica Count:  1
  Scale Target GVKR:
    Group:            apps
    Kind:             Deployment
    Resource:         deployments
    Version:          v1
  Scale Target Kind:  apps/v1.Deployment
  Triggers Activity:
    s0-temporal-ai-memory-worker-ai-memory-worker-prod:
      Is Active:   false
  Triggers Types:  temporal
Events:            <none>
```

**How to read it**

| Section | Key fields | What they tell us |
|---|---|---|
| **Trigger** | `Type: temporal`, `Task Queue: ai-memory-worker-prod`, `Queue Types: workflow,activity` | KEDA watches both workflow and activity task backlogs on this Temporal queue |
| **Targets** | `Target Queue Size: 20`, `Activation Target Queue Size: 0` | Aim for 20 queued tasks per pod. Any backlog above 0 *activates* the scaler |
| **Auth** | `Authentication Ref: ...-keda-auth` | Credentials and TLS access to the Temporal frontend |
| **Bounds** | `Min 1`, `Max 200`, `Polling Interval 15`, `Cooldown 300` | Poll every 15 s, scale between 1 and 200 pods |
| **Scale Up policy** | Up to **10 pods per 60 s**, **30 s** stabilization | Fast but controlled ramp-up |
| **Scale Down policy** | Remove **1 pod per 60 s**, **300 s** stabilization | Slow, cautious ramp-down |
| **Conditions** | `Ready: True`, `Active: False`, `Fallback: False`, `Paused: False` | Healthy, but the queue is currently idle |
| **Status** | `Last Active Time: 2026-10-23T08:50:42Z` | The last time the queue had work |
| **Wiring** | `Hpa Name: keda-hpa-...`, `External Metric Names: s0-temporal-...` | The HPA KEDA manages and the metric it consumes |

> **Pacing note:** with the scale-up cap of 10 pods per 60 s, growing from 1 to 200 replicas takes on the order of 20 minutes. Scaling back down at 1 pod per 60 s is far slower. If a huge backlog needs to drain quickly, these policies, not the trigger, are the limiting factor.

> **Change management:** the `argocd.argoproj.io/tracking-id` annotation shows this object is managed by Argo CD (via Helm). Change scaling settings in Git, not with `kubectl edit`, or Argo CD will revert them.

### 6.4 The HPA that KEDA manages

```bash
kubectl describe hpa keda-hpa-ai-memory-worker-temporal-worker-scaledobject -n ai-memory-worker-prod
```

```text
Name:                                                                           keda-hpa-ai-memory-worker-temporal-worker-scaledobject
Namespace:                                                                      ai-memory-worker-prod
Labels:                                                                         acquia.io/bu=dc
                                                                                acquia.io/consumer=AI-Agentic-Memory
                                                                                acquia.io/created_for=system
                                                                                acquia.io/expiry=9999-01-01
                                                                                acquia.io/fedramp=true
                                                                                acquia.io/hipaa=true
                                                                                acquia.io/irap=true
                                                                                acquia.io/owner=AI-Agentic-Memory
                                                                                acquia.io/pci=true
                                                                                acquia.io/stage=prod
                                                                                app.kubernetes.io/component=temporal-worker
                                                                                app.kubernetes.io/instance=ai-memory-worker-prod
                                                                                app.kubernetes.io/managed-by=Helm
                                                                                app.kubernetes.io/name=ai-memory-worker
                                                                                app.kubernetes.io/part-of=ai-agentic-memory
                                                                                app.kubernetes.io/version=0.1.0
                                                                                cortex.io/tag=acquia.ai-memory-worker
                                                                                helm.sh/chart=ai-memory-worker-0.1.0
                                                                                scaledobject.keda.sh/name=ai-memory-worker-temporal-worker-scaledobject
Annotations:                                                                    argocd.argoproj.io/tracking-id:
                                                                                  ai-memory-worker-prod:keda.sh/ScaledObject:ai-memory-worker-prod/ai-memory-worker-temporal-worker-scaledobject
CreationTimestamp:                                                              Thu, 13 Aug 2026 21:11:12 +0530
Reference:                                                                      Deployment/ai-memory-worker-temporal-worker
Metrics:                                                                        ( current / target )
  "s0-temporal-ai-memory-worker-ai-memory-worker-prod" (target average value):  0 / 20
Min replicas:                                                                   1
Max replicas:                                                                   200
Behavior:
  Scale Up:
    Stabilization Window: 30 seconds
    Select Policy: Max
    Policies:
      - Type: Pods  Value: 10  Period: 60 seconds
  Scale Down:
    Stabilization Window: 300 seconds
    Select Policy: Max
    Policies:
      - Type: Pods  Value: 1  Period: 60 seconds
Deployment pods:    1 current / 1 desired
Conditions:
  Type            Status  Reason            Message
  ----            ------  ------            -------
  AbleToScale     True    ReadyForNewScale  recommended size matches current size
  ScalingActive   True    ValidMetricFound  the HPA was able to successfully calculate a replica count from external metric s0-temporal-ai-memory-worker-ai-memory-worker-prod(&LabelSelector{MatchLabels:map[string]string{scaledobject.keda.sh/name: ai-memory-worker-temporal-worker-scaledobject,},MatchExpressions:[]LabelSelectorRequirement{},})
  ScalingLimited  True    TooFewReplicas    the desired replica count is less than the minimum replica count
Events:           <none>
```

**How to read it**

- **It is a normal HPA.** It reads an *external* metric (`s0-temporal-...`, target average value `0 / 20`) served by the KEDA Metrics Server, and its `Behavior` block was copied from the ScaledObject's `advanced` settings.
- **Healthy:** `ScalingActive: True / ValidMetricFound` means the HPA can read the Temporal metric successfully.
- **`ScalingLimited: True / TooFewReplicas` is not an error here.** The queue is empty, so the math wants fewer than 1 pod, but `minReplicas` is 1, so the HPA is clamped at the minimum. This is exactly what an idle, healthy worker looks like.

---

## 7. Native HPA vs. KEDA at a Glance

| | **Native HPA** | **KEDA** |
|---|---|---|
| **Metrics** | CPU and memory (via Metrics Server) | 60+ event sources: queues, streams, Prometheus, cloud services, databases |
| **Scale to zero** | No (by default) | Yes (`minReplicaCount: 0`) |
| **Mechanism** | HPA controller | KEDA Operator (0 ↔ 1) + a native HPA it creates (1 ↔ N) |
| **Credentials for external systems** | Custom adapter required | `TriggerAuthentication` |
| **Configured with** | `HorizontalPodAutoscaler` | `ScaledObject` (KEDA generates the HPA) |
| **Best for** | Request-driven, CPU-bound services | Queue workers, event consumers, batch/async pipelines |

---

## 8. Key Takeaways

- **CPU and memory are the wrong signals for queue workers.** KEDA scales on the backlog itself.
- **KEDA complements the HPA, it does not replace it.** It runs the 0 ↔ 1 activation and exposes external metrics; a regular `keda-hpa-*` HPA does the 1 ↔ N math.
- **The replica math is simple:** `queue length / target per pod`, bounded by min and max (100 tasks at a target of 20 gives 5 pods).
- **Activation vs. scaling:** `activationTargetQueueSize` decides when the scaler turns *on*. `targetQueueSize` decides how many pods to run once it is on.
- **Tune the `behavior` block** to control ramp speed. Here: up to 10 pods per minute up, 1 pod per minute down.
- **Debug path:** `kubectl get scaledobject` (is it `READY`, and is it `ACTIVE` when it should be?), then `kubectl describe scaledobject` (conditions and trigger activity), then `kubectl describe hpa keda-hpa-...` (is the external metric being read?), then the KEDA operator logs.