---
title: "GPU infrastructure on Kubernetes"
date: 2026-12-29
tags: ai, gpu, kubernetes, scheduling, interview
---

The company buys expensive GPUs. Jobs still wait in the queue, yet the dashboards show the GPUs busy only a fifth of the time. How is that possible, and who fixes it?

The short answer: Kubernetes sees a GPU as a **whole, countable resource** supplied by a **device plugin**. A pod holds it whether or not it uses it, so utilisation depends on sharing, batching, scheduling rules and visibility.

## Why it matters

GPUs are costly and scarce. Interviewers for AI infrastructure ask how you schedule, share and measure them.

This builds on [Kubernetes scheduling](../../Kubernetes/Scheduling/Scheduling-Requests-Affinity-Taints-and-Priority.md) and [inference](Model-Serving-and-Inference-Optimization.md).

## The pieces involved

```mermaid
flowchart LR
    Drv["GPU driver on node"] --> DP["Device plugin"]
    DP -->|advertises count| K["kubelet"]
    K --> S["Scheduler"]
    S --> P["Pod with a GPU limit"]
    M["GPU metrics exporter"] --> Obs["Monitoring"]
```

```yaml
resources:
  limits:
    nvidia.com/gpu: 1
```

Extended resources are whole numbers, set as limits, and not overcommitted. NVIDIA's **GPU Operator** installs drivers, the plugin and exporters. Newer Kubernetes versions also offer **Dynamic Resource Allocation** for richer device requests.

## Sharing

| Method | Isolation | Use |
|---|---|---|
| Whole GPU | Full | Training, large models |
| MIG (some NVIDIA GPUs) | Hardware partitions | Several small workloads |
| Time slicing | No memory isolation | Development, light use |
| One server, many requests | Within the server | Inference |

## Scheduling concerns

- Label and **taint** GPU nodes so that other pods stay off.
- Distributed training needs **all pods at once** (gang scheduling), with tools such as Kueue or Volcano.
- **Topology** matters for multi GPU jobs.
- Images and model files are large: cache them.
- Capacity can be hard to get; plan quotas and reservations.

## Utilisation and cost

The simple "GPU utilisation" number can look high while the hardware does little, so also watch memory, throughput and power. Track idle allocated GPUs by team, reclaim idle notebooks and use interruptible capacity for jobs with checkpoints.

## Hands-on lab

Goal: schedule against a countable GPU resource without owning a GPU.

You need Docker and about 2 GB of memory. The lab runs a one-node [k3s](https://k3s.io) cluster in a privileged container, and tells it the node has two fake GPUs.

```bash
docker run -d --name k8s-lab --privileged --tmpfs /run --tmpfs /var/run rancher/k3s:v1.33.5-k3s1 server --disable=traefik --disable=metrics-server >/dev/null

k() { docker exec -i k8s-lab kubectl "$@"; }
until k get nodes 2>/dev/null | grep -q ' Ready'; do sleep 3; done
until k get serviceaccount default >/dev/null 2>&1; do sleep 2; done
node=$(k get nodes -o jsonpath='{.items[0].metadata.name}')

k patch node "$node" --subresource=status --type=json -p '[{"op":"add","path":"/status/capacity/example.com~1gpu","value":"2"}]' >/dev/null
sleep 5
echo "node offers: $(k get node "$node" -o jsonpath='{.status.allocatable.example\.com/gpu}') gpus"

for i in 1 2 3; do
  k apply -f - <<EOF
apiVersion: v1
kind: Pod
metadata:
  name: job-$i
spec:
  terminationGracePeriodSeconds: 1
  containers:
    - name: train
      image: busybox:1.36
      command: ["sleep", "3600"]
      resources:
        limits:
          example.com/gpu: 1
EOF
done
sleep 30
k get pods
k get events --field-selector reason=FailedScheduling | tail -1 | cut -c1-160

echo "--- free one"
k delete pod job-1
k wait --for=condition=Ready pod/job-3 --timeout=120s
k get pods
```

Expected: the node offers 2, two jobs run although they only sleep, and the third is `Pending` with `Insufficient example.com/gpu`. It starts once a job is removed. An allocated device is unavailable to others however idle it is.

### Break it

- Request `0.5` of a GPU and read the error.
- Taint the node and add a matching toleration to one pod.
- Give the third job a higher priority and watch preemption.

### Clean up

```bash
docker rm -f -v k8s-lab
```

## Troubleshooting

| Symptom | Likely cause | Check |
|---|---|---|
| Node shows no GPUs | Driver or plugin failing | Plugin pod logs |
| Pod pending | All allocated, taint, selector | Events |
| GPU not visible in container | Runtime setup | Runtime class and toolkit |
| Low throughput | Data loading, small batches | Where time is spent |
| Out of memory | Shared GPU | Isolation method |

## Production notes

- Set team quotas and priorities.
- Checkpoint long jobs.
- Test driver and library versions together.
- Alert on hardware errors and temperature.

## Interview questions

### Basic

1. How does Kubernetes know about GPUs?
2. Can a pod request half a GPU?

### Intermediate

3. How can GPUs be shared?
4. What is gang scheduling?

### Senior and staff

5. Design a GPU platform for many teams.
6. How do you raise utilisation?

### Scenario

7. A training job of eight workers hangs with six scheduled. Why?

## Answer outlines

### 1. Plugin

A device plugin or resource driver advertises devices.

### 2. Half

Not with the standard count; use a sharing method that the plugin exposes.

### 3. Sharing

Partitioning, time slicing or serving many requests from one process.

### 4. Gang

Start all members together or none.

### 5. Platform

Node pools, quotas, queueing, priorities, images and model caches, metrics and cost reporting.

### 6. Utilisation

Measure, reclaim idle, batch, share safely and fix data pipelines.

### 7. Hang

Partial placement holds devices while waiting for the rest. Use all or nothing scheduling.

## Quick recall

- Device plugin advertises.
- Whole numbers only.
- Allocated is not used.
- Gang for distributed jobs.
- Measure real work.

Review these after 1, 3, 7, 21 and 60 days:

1. Where is the GPU count set?
2. MIG or time slicing?
3. Why taint GPU nodes?
4. What can a utilisation figure hide?
5. What protects long jobs from interruption?

## Wrapping up and further reading

Allocation and use are different numbers. Measure both.

Further reading:

- [Kubernetes: schedule GPUs](https://kubernetes.io/docs/tasks/manage-gpus/scheduling-gpus/)
- [Kubernetes: dynamic resource allocation](https://kubernetes.io/docs/concepts/scheduling-eviction/dynamic-resource-allocation/)
- [NVIDIA GPU Operator](https://docs.nvidia.com/datacenter/cloud-native/gpu-operator/latest/index.html)
- [Kueue](https://kueue.sigs.k8s.io)
