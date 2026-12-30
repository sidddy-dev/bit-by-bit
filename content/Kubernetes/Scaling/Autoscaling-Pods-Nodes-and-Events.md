---
title: "Kubernetes autoscaling: pods, nodes and events"
date: 2026-12-29
tags: kubernetes, autoscaling, capacity, interview
---

Traffic triples at 9:00. The autoscaler notices, asks for more pods and the pods sit in `Pending` because the nodes are full. By the time new nodes are ready, users have been seeing errors for minutes. Which part was supposed to do what?

The short answer: Kubernetes scales in separate layers. One adds or resizes **pods** based on metrics, another adds **nodes** when pods do not fit. Each has its own delay, and the delays add up.

## Why it matters

Autoscaling affects both reliability and cost. Interviewers want you to separate the layers, explain the delays and say what happens when the metric is wrong.

This article joins the pieces. For why a CPU target can mislead, read [why HPA can miss CPU throttling](Why_HPA_Miss_CFS_Throttling.md). It builds on [scheduling](../Scheduling/Scheduling-Requests-Affinity-Taints-and-Priority.md).

## The pieces involved

| Tool | Changes | Triggered by |
|---|---|---|
| HorizontalPodAutoscaler | Number of pods | CPU, memory, custom or external metrics |
| VerticalPodAutoscaler | Requests and limits | Observed usage over time |
| KEDA | Number of pods, including zero | Events such as queue length |
| Cluster Autoscaler | Number of nodes in node groups | Pods that cannot be scheduled |
| Karpenter | Which nodes exist | Pending pods and wasted capacity |

VPA, KEDA, Cluster Autoscaler and Karpenter are installed separately, or provided by your cloud.

```mermaid
flowchart LR
    L["Load"] --> M["Metrics"]
    M --> H["HPA or KEDA"]
    H --> P["More pods"]
    P -->|do not fit| Pend["Pending"]
    Pend --> N["Node autoscaler"]
    N --> Node["New node"]
    Node --> P
```

## How it works, step by step

### 1. HPA picks a number

`desired = ceil(current replicas × current value / target value)`

CPU utilisation is measured **against the request**, not the limit and not the node. No request means the percentage cannot be calculated. Changes within about 10% of the target are ignored, and scale down waits for a stabilisation window, five minutes by default.

Do not set `replicas` in the manifest of an autoscaled Deployment, or every deploy fights the autoscaler.

### 2. The scheduler looks for room

It uses requests. Requests far above real use waste nodes; far below, nodes become overloaded.

### 3. A node autoscaler reacts to pending pods

It looks at **unschedulable pods**, not at how busy the nodes are. Cluster Autoscaler grows a predefined group. Karpenter chooses instance types to fit what is pending and later consolidates onto fewer nodes.

### 4. Scaling in

Removing nodes moves pods. PodDisruptionBudgets limit this, and a budget that allows no disruption blocks it. Applications must handle `SIGTERM` properly.

## The delays add up

| Stage | Typical order of size |
|---|---|
| Metrics collected and HPA loop runs | Tens of seconds |
| Image pull and application start | Seconds to minutes |
| New node created and ready | One to several minutes |

These vary widely, so measure yours. To cope:

- Keep **headroom**: a lower target, or a higher minimum replica count.
- Use low priority placeholder pods that real pods can evict, so spare nodes exist.
- Scale **ahead** on a schedule when the peak is known.
- Make start-up fast and images small.

## Choosing the metric

The metric should go up with load and go **down** when you add pods.

- CPU works for CPU bound services.
- Requests per second or concurrency suits input and output bound services.
- Queue length or age of the oldest message suits workers.
- Latency is risky: if the database is slow, adding pods makes it worse.

Do not let HPA and VPA act on the same CPU or memory metric. VPA in recommendation mode is safe alongside.

## KEDA and event driven scaling

HPA alone usually cannot go to zero pods, and needs an adapter to read a queue. **KEDA** provides ready-made **scalers** for event sources such as queues, streams and schedules.

```yaml
apiVersion: keda.sh/v1alpha1
kind: ScaledObject
metadata:
  name: worker
spec:
  scaleTargetRef:
    name: worker
  minReplicaCount: 0
  maxReplicaCount: 20
  triggers:
    - type: aws-sqs-queue
      metadata:
        queueURL: https://sqs.us-east-1.amazonaws.com/111122223333/jobs
        queueLength: "5"
        awsRegion: us-east-1
      authenticationRef:
        name: keda-aws
```

KEDA itself switches between zero and one pod. Above one, it feeds an HPA that it creates, so do not add your own HPA for the same workload. Here `queueLength` is the target number of messages per pod. `keda-aws` is a `TriggerAuthentication` object you create, which tells KEDA how to sign in.

Starting from zero adds a delay to the first event, so keep a minimum above zero where that matters.

## Hands-on lab

Goal: watch the HPA calculate, scale up and down, then run out of node.

You need Docker and about 2 GB of memory. The lab runs a one-node [k3s](https://k3s.io) cluster in a privileged container, so it never touches any cluster you have configured. It takes several minutes.

```bash
docker run -d --name k8s-lab --privileged --tmpfs /run --tmpfs /var/run rancher/k3s:v1.33.5-k3s1 server --disable=traefik >/dev/null

k() { docker exec -i k8s-lab kubectl "$@"; }

until k get nodes 2>/dev/null | grep -q ' Ready'; do sleep 3; done
until k get serviceaccount default >/dev/null 2>&1; do sleep 2; done

k apply -f - <<'EOF'
apiVersion: apps/v1
kind: Deployment
metadata:
  name: web
spec:
  selector:
    matchLabels:
      app: web
  template:
    metadata:
      labels:
        app: web
    spec:
      terminationGracePeriodSeconds: 1
      containers:
        - name: app
          image: busybox:1.36
          command: ["sh", "-c", "while true; do [ -f /tmp/busy ] || sleep 1; done"]
          resources:
            requests:
              cpu: 100m
            limits:
              cpu: 200m
---
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: web
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: web
  minReplicas: 1
  maxReplicas: 10
  metrics:
    - type: Resource
      resource:
        name: cpu
        target:
          type: Utilization
          averageUtilization: 50
  behavior:
    scaleDown:
      stabilizationWindowSeconds: 30
EOF
k rollout status deploy/web --timeout=180s

replicas() { k get deploy web -o jsonpath='{.spec.replicas}'; }

echo "--- make the first pod busy"
pod=$(k get pod -l app=web -o name | head -1)
k exec "$pod" -- touch /tmp/busy
for i in $(seq 1 60); do [ "$(replicas)" -ge 4 ] && break; sleep 5; done
sleep 45
k get hpa web
echo "replicas: $(replicas)"

echo "--- stop the load"
k exec "$pod" -- rm /tmp/busy
for i in $(seq 1 60); do [ "$(replicas)" -eq 1 ] && break; sleep 5; done
echo "replicas: $(replicas)"

echo "--- ask for more than the node has"
cpus=$(k get node -o jsonpath='{.items[0].status.allocatable.cpu}')
k apply -f - <<EOF
apiVersion: apps/v1
kind: Deployment
metadata:
  name: big
spec:
  replicas: 3
  selector:
    matchLabels:
      app: big
  template:
    metadata:
      labels:
        app: big
    spec:
      terminationGracePeriodSeconds: 1
      containers:
        - name: app
          image: busybox:1.36
          command: ["sleep", "3600"]
          resources:
            requests:
              cpu: $((cpus * 400))m
EOF
sleep 30
k get pods -l app=big
k get events --field-selector reason=FailedScheduling | tail -1
```

Expected: one busy pod runs at its 200m limit, about 200% of its request. You might expect `1 × 200 / 50 = 4` pods, but you will usually see 5: the pod measures a little over 200%, and the formula rounds up. The new pods are idle, so the average falls below 50% and the count holds. After the load stops it returns to 1. Of the three large pods, each asking for 40% of the node, two run and one is `Pending` with `Insufficient cpu`. A node autoscaler acts on exactly that state.

### Break it

- Remove the CPU request and read `kubectl describe hpa web`.
- Remove the `behavior` block and time the scale down.
- Set `maxReplicas: 2` and see which condition the HPA reports.

### Clean up

```bash
docker rm -f -v k8s-lab
```

## Troubleshooting

| Symptom | Likely cause | Check |
|---|---|---|
| Target shows `<unknown>` | No metrics server or no request | `kubectl describe hpa` |
| Not scaling although slow | Wrong metric, throttling, at maximum | HPA conditions |
| Flapping | Noisy metric, short window | Scaling events |
| Pods `Pending`, no new node | Group at maximum, quota, unmatched selector or taint | Autoscaler logs, pod events |
| Nodes never removed | Budgets, local storage, annotations | Autoscaler logs |
| Errors during scale in | No graceful shutdown | Termination handling |

## Production notes

- Set `minReplicas` for failure tolerance, not only for load.
- Cap the maximum so that a bug cannot exhaust the budget or a database's connections.
- Check what downstream systems can take before scaling up callers.
- Alert when an HPA sits at its maximum.

## Interview questions

### Basic

1. HPA or VPA?
2. What does a CPU target of 50% mean?

### Intermediate

3. How does the HPA calculate replicas?
4. What makes a node autoscaler add a node?
5. When would you use KEDA?

### Senior and staff

6. Design autoscaling for a service with a sharp daily peak.
7. How do you cut cluster cost without hurting reliability?

### Scenario

8. Latency rose, the HPA scaled to maximum and things got worse. Why?

## Answer outlines

### 1. Which

HPA changes the number of pods; VPA changes their size.

### 2. Target

Average use across pods at half of the requested CPU.

### 3. Formula

Ceiling of current replicas times current over target, with tolerance and limits.

### 4. Nodes

Pods that cannot be scheduled for lack of resources or constraints a new node would satisfy.

### 5. KEDA

Event driven work, queue backlogs and scaling to zero.

### 6. Daily peak

Scheduled minimums before the peak, HPA on request rate for the rest, placeholder capacity, fast start and a tested maximum.

### 7. Cost

Right size requests from data, consolidate nodes, use spot for tolerant work and protect critical pods with budgets and spread.

### 8. Worse

The bottleneck was downstream. More pods added connections and load to it. Cap scaling, shed load and fix the dependency.

## Quick recall

- Pods first, then nodes.
- Utilisation is against requests.
- Node autoscalers watch pending pods.
- Delays add; keep headroom.
- Pick a metric that pods can lower.

Review these after 1, 3, 7, 21 and 60 days:

1. Write the HPA formula.
2. Why do requests matter twice?
3. What blocks node scale down?
4. Why not scale on latency?
5. How do you prepare for a known peak?

## Wrapping up and further reading

Draw the chain from load to new node and put a time on each arrow. That picture answers most autoscaling questions.

Further reading:

- [Kubernetes: horizontal pod autoscaling](https://kubernetes.io/docs/concepts/workloads/autoscaling/horizontal-pod-autoscale/)
- [Kubernetes: node autoscaling](https://kubernetes.io/docs/concepts/cluster-administration/node-autoscaling/)
- [Karpenter documentation](https://karpenter.sh/docs/)
- [KEDA concepts](https://keda.sh/docs/latest/concepts/)
