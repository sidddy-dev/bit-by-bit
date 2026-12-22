---
title: Native Kubernetes Horizontal Pod Autoscaling
date: 2026-11-15
---

# Native Kubernetes Horizontal Pod Autoscaling

> **TL;DR:** The **Horizontal Pod Autoscaler (HPA)** is a built-in Kubernetes controller that adds or removes Pod replicas of a Deployment, ReplicaSet, or StatefulSet based on observed CPU or memory usage. It scales **up fast** and **down slowly** to avoid thrashing.

---

## Contents

1. [What is an HPA?](#1-what-is-an-hpa)
2. [How HPA Gets Its Data](#2-how-hpa-gets-its-data)
3. [The Scaling Formula](#3-the-scaling-formula)
4. [The Two Target Types](#4-the-two-target-types)
5. [Reading HPAs in a Real Cluster](#5-reading-hpas-in-a-real-cluster)
6. [Flapping and the Stabilization Window](#6-flapping-and-the-stabilization-window)
7. [Deep Dive: `kubectl describe hpa`](#7-deep-dive-kubectl-describe-hpa)
8. [Key Takeaways](#8-key-takeaways)

---

## 1. What is an HPA?

An HPA automatically scales the number of Pod replicas (`spec.replicas`) of a **Deployment, ReplicaSet, or StatefulSet** up or down, based on observed resource utilization.

**Native HPA** is the version built into Kubernetes (no add-ons for the controller itself). Out of the box it works with the standard resource metrics served by the **Kubernetes Metrics Server**:

- **CPU**
- **Memory**

> Scaling on application-level or external metrics (queue depth, requests per second) is possible too, but needs extra components such as a custom metrics adapter. That is outside the scope of these notes.

---

## 2. How HPA Gets Its Data

HPA never queries your containers or application directly. Metrics flow through a chain of components:

```
[ cgroup on the Node ] ──► [ Kubelet (cAdvisor) ] ──► [ Metrics Server ] ──► [ K8s API Server ] ──► [ HPA Controller ]
```

| # | Component | Role |
|---|---|---|
| 1 | **cgroup** | The Linux kernel tracks the exact CPU cycles and RAM bytes consumed by each container |
| 2 | **cAdvisor** (inside Kubelet) | Scrapes those kernel metrics on every cluster node |
| 3 | **Metrics Server** | In-cluster aggregator. Collects usage from all kubelets about every 15 s and exposes it through the `metrics.k8s.io` API |
| 4 | **HPA Controller** | A loop inside `kube-controller-manager`. Queries the API server every 15 s (default) and compares actual usage to your target |

---

## 3. The Scaling Formula

HPA uses one simple formula to pick the replica count:

```
Desired Replicas = ⌈ Current Replicas × (Current Metric Value / Target Metric Value) ⌉
```

`⌈ … ⌉` means *ceiling*: round up to the next whole number.

**Worked example** (from the `gitlab-shell` HPA in section 7):

```
Current replicas = 4
Current CPU      = 79m (average per pod)
Target CPU       = 100m

Desired = ⌈ 4 × (79 / 100) ⌉ = ⌈ 3.16 ⌉ = 4
```

The result is 4, which matches the 4 current replicas, so nothing changes.

> **Tolerance:** HPA also ignores small deviations. By default, if the ratio is within about 10% of 1.0 (0.9 to 1.1), it skips scaling to avoid needless churn.

---

## 4. The Two Target Types

In the `kubectl get hpa` output, targets are written in two different styles.

### Type A: `AverageValue` (raw cores / bytes)

**Examples:** `cpu: 50m/1` (webservice), `cpu: 83m/100m` (gitlab-shell)

- You set a hard per-pod target, such as `100m` (0.1 CPU core).
- HPA averages the raw usage across all pods and compares it to the target.
- If the pods average `83m` against a `100m` target, HPA holds steady. If the average crosses `100m`, it adds pods.

### Type B: `Utilization` (percentage of requests)

**Example:** `cpu: 2%/75%` (registry)

- You set a percentage, such as `75%`.
- **Critical:** this percentage is **not** of the node's CPU, and **not** of the container's CPU `limit`. It is strictly a percentage of `resources.requests.cpu`.

| Pod `requests.cpu` | Target | Effective threshold |
|---|---|---|
| `200m` | `75%` | `150m` |

> **Gotcha:** if a pod has no `requests.cpu` defined, HPA cannot compute a percentage. The TARGETS column shows `<unknown>` and **scaling will not work**.

### Quick comparison

| | **AverageValue** | **Utilization** |
|---|---|---|
| Target expressed as | Raw amount (`100m`, `1`) | Percentage (`75%`) |
| Relative to | Nothing (absolute) | `resources.requests` |
| Needs `requests` set? | No | **Yes** |
| Seen in our cluster | gitlab-shell, kas, sidekiq, webservice | registry |

---

## 5. Reading HPAs in a Real Cluster

```bash
kubectl get hpa -n cs-gitlab-system
```

```text
NAME                                REFERENCE                                      TARGETS          MINPODS   MAXPODS   REPLICAS   AGE
gitlab-acquia-gitlab-shell          Deployment/gitlab-acquia-gitlab-shell          cpu: 83m/100m    2         10        4          5y18d
gitlab-acquia-kas                   Deployment/gitlab-acquia-kas                   cpu: 2m/100m     2         10        2          4y139d
gitlab-acquia-registry              Deployment/gitlab-acquia-registry              cpu: 2%/75%      2         10        2          4y104d
gitlab-acquia-sidekiq-all-in-1-v2   Deployment/gitlab-acquia-sidekiq-all-in-1-v2   cpu: 105m/350m   1         10        1          4y286d
gitlab-acquia-webservice-default    Deployment/gitlab-acquia-webservice-default    cpu: 50m/1       2         10        2          4y104d
```

**Column guide:** `TARGETS` is `current / target`. `MINPODS` and `MAXPODS` are the hard bounds. `REPLICAS` is the current count.

**What each line tells us:**

| HPA | Current / Target | Replicas (min-max) | Reading |
|---|---|---|---|
| gitlab-shell | `83m / 100m` (AverageValue) | 4 (2-10) | Under load, running above its minimum |
| kas | `2m / 100m` (AverageValue) | 2 (2-10) | Idle, sitting at the minimum |
| registry | `2% / 75%` (Utilization) | 2 (2-10) | Idle, sitting at the minimum |
| sidekiq-all-in-1-v2 | `105m / 350m` (AverageValue) | 1 (1-10) | Comfortable, single replica allowed |
| webservice-default | `50m / 1` (AverageValue) | 2 (2-10) | Light load, at the minimum (target is 1 full core) |

---

## 6. Flapping and the Stabilization Window

**The problem:** traffic spikes for 5 seconds, drops for 5 seconds, then spikes again. Without protection, HPA would add pods, kill pods, add pods, kill pods. This destructive cycle is called **thrashing** or **flapping**.

**The fix:** native HPA uses *stabilization windows*, and the two directions behave differently:

```
Traffic Spikes ──► Scales UP immediately   (responsive)
Traffic Drops  ──► Waits 5 minutes (default) before removing any pod
```

| Direction | Behavior |
|---|---|
| **Scale up** | Fast, so the service does not drop requests |
| **Scale down** | Waits (default **300 s / 5 min**) and looks back over recent recommendations. It scales down only to the **highest** replica count recommended during that window, so a brief dip never kills pods |

---

## 7. Deep Dive: `kubectl describe hpa`

```bash
kubectl describe hpa gitlab-acquia-gitlab-shell -n cs-gitlab-system
```

```text
Name:                    gitlab-acquia-gitlab-shell
Namespace:               cs-gitlab-system
Labels:                  acquia.io/bu=dc
                         acquia.io/consumer=codestudio
                         acquia.io/created-by=cs-gitlab-oper
                         acquia.io/created-for=cs-gitlab-oper
                         acquia.io/environment=prod
                         acquia.io/fedramp=false
                         acquia.io/owner=codestudio
                         acquia.io/pci=false
                         acquia.io/stage=codestudio-prod
                         app=gitlab-shell
                         app.kubernetes.io/managed-by=Helm
                         chart=gitlab-shell-9.11.16
                         cortex.io/tag=acquia.gitlab-service
                         helm.sdk.operatorframework.io/chart=code-studio-gitlab
                         heritage=Helm
                         ingressClassName=nginx-f5
                         release=gitlab-acquia
Annotations:             meta.helm.sh/release-name: gitlab-acquia
                         meta.helm.sh/release-namespace: cs-gitlab-system
CreationTimestamp:       Thu, 28 Oct 2021 21:59:37 +0530
Reference:               Deployment/gitlab-acquia-gitlab-shell
Metrics:                 ( current / target )
  resource cpu on pods:  79m / 100m
Min replicas:            2
Max replicas:            10
Behavior:
  Scale Up:
    Stabilization Window: 0 seconds
    Select Policy: Max
    Policies:
      - Type: Pods     Value: 4    Period: 15 seconds
      - Type: Percent  Value: 100  Period: 15 seconds
  Scale Down:
    Stabilization Window: 300 seconds
    Select Policy: Max
    Policies:
      - Type: Percent  Value: 100  Period: 15 seconds
Deployment pods:       4 current / 4 desired
Conditions:
  Type            Status  Reason              Message
  ----            ------  ------              -------
  AbleToScale     True    ReadyForNewScale    recommended size matches current size
  ScalingActive   True    ValidMetricFound    the HPA was able to successfully calculate a replica count from cpu resource
  ScalingLimited  False   DesiredWithinRange  the desired count is within the acceptable range
Events:           <none>
```

### 7.1 Metrics and bounds

| Field | Value | Meaning |
|---|---|---|
| `Metrics` | `79m / 100m` | Current average CPU per pod vs. the target |
| `Min / Max replicas` | `2 / 10` | HPA will never go outside this range |
| `Deployment pods` | `4 current / 4 desired` | The formula result matches reality (see section 3) |

### 7.2 The `Behavior` block

| | **Scale Up** | **Scale Down** |
|---|---|---|
| **Stabilization window** | `0 s` (react immediately) | `300 s` (wait 5 min) |
| **Policies** | Add up to **4 pods** or **100%** of current replicas, per 15 s | Remove up to **100%** of current replicas per 15 s |
| **Select policy** | `Max`: use whichever policy allows the **larger** change | `Max`: same rule |

In plain words: during a spike the HPA can grow quickly, with up to 4 extra pods or a doubling every 15 seconds, whichever is larger. On the way down it is patient: it waits out the 5-minute window first, and only then can shed pods.

### 7.3 The `Conditions` (your health check)

| Condition | Status | What it means |
|---|---|---|
| `AbleToScale` | True | HPA is able to fetch and update the scale target |
| `ScalingActive` | True | Metrics are valid, so a replica count was successfully calculated |
| `ScalingLimited` | False | The desired count is within min/max, so no bounds are throttling it |

> **Red flags to look for:** `ScalingActive: False` with reason `FailedGetResourceMetric` (Metrics Server problem or missing `requests`), or `ScalingLimited: True` (stuck at `maxReplicas` or `minReplicas`).

---

## 8. Key Takeaways

- **HPA changes `spec.replicas`** on a Deployment, ReplicaSet, or StatefulSet. It scales pods *out*, not up.
- **Data path:** cgroup, then cAdvisor, then Metrics Server, then API server, then HPA controller (about 15 s resolution).
- **Formula:** `⌈ current replicas × current / target ⌉`.
- **`Utilization` targets are relative to `requests`**, never to `limits` or node capacity. No `requests` means `<unknown>` and no scaling.
- **Scale up fast, scale down slow:** a 0 s up-window and a 300 s down-window prevent flapping.
- **Debug path:** `kubectl get hpa` (targets look sane?), then `kubectl describe hpa` (check `Conditions`), then `kubectl top pods` and the Metrics Server health if metrics are missing.