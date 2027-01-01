---
title: "Autoscaling workloads"
date: 2027-01-01
tags: cka, kubernetes, hpa, vpa, autoscaling, resize
---

Your shop needs three pods at night and thirty at lunchtime. You could watch a graph all day and type `kubectl scale`, or let a controller do it.

Exam domain: Workloads and Scheduling, 15%. Competency: configure workload autoscaling.

## Three directions to scale

| Tool | Changes | Built in? |
|---|---|---|
| HorizontalPodAutoscaler (HPA) | The number of pods | Yes, but CPU and memory need the metrics server |
| VerticalPodAutoscaler (VPA) | The CPU and memory of each pod | No, an add-on |
| Cluster autoscaler or Karpenter | The number of nodes | No, an add-on |

The HPA is the one to know well.

## How the HPA decides

Every 15 seconds the HPA compares a measured value with your target:

```text
wanted replicas = ceil(current replicas x current value / target value)
```

Four pods at 90% CPU with a target of 60% gives `ceil(4 x 90 / 60)`, which is 6.

Percentages are **of the CPU request**, not of the node or the limit. A pod that requests 200m and uses 100m is at 50%. So **a pod with no CPU request cannot be scaled on CPU percentage**, and the HPA shows `<unknown>`.

Small differences are ignored: within 10% of the target nothing changes. Scaling up is quick. Scaling down waits for five minutes of lower load by default, to avoid bouncing.

## Hands-on lab: scale under load

You need the [metrics server](../01_Foundations/01-Build-Your-Practice-Cluster.md).

### Step 1: the workload and the autoscaler

```bash
kubectl create namespace scale
kubectl -n scale create deployment web --image=registry.k8s.io/hpa-example --port=80
kubectl -n scale set resources deployment web --requests=cpu=100m --limits=cpu=200m
kubectl -n scale expose deployment web --port=80
kubectl -n scale rollout status deployment web --timeout=180s
kubectl -n scale autoscale deployment web --min=1 --max=5 --cpu=50%
sleep 60
kubectl -n scale get hpa
```

Older guides use `--cpu-percent=50`. That flag is deprecated in favour of `--cpu=50%`.

### Step 2: add load and watch

```bash
kubectl -n scale run load --image=busybox:1.36 --restart=Never -- sh -c 'while true; do wget -q -O- http://web >/dev/null; done'
sleep 120
kubectl -n scale get hpa web
kubectl -n scale describe hpa web | tail -8
kubectl -n scale get pods
```

The replica count rises. The events in `describe` explain each decision.

### Step 3: write one by hand

`kubectl autoscale` covers only the basics. For memory targets or scaling behaviour, write the `autoscaling/v2` object:

```bash
kubectl -n scale delete pod load --grace-period=0 --force
kubectl -n scale apply -f - <<'EOF'
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: web
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: web
  minReplicas: 2
  maxReplicas: 6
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
      policies:
      - type: Pods
        value: 1
        periodSeconds: 15
EOF
sleep 5
kubectl -n scale get hpa web -o jsonpath='{.spec.behavior.scaleDown.stabilizationWindowSeconds}{"\n"}'
```

Know this block. "Set the downscale stabilisation window to 30 seconds" is a natural exam task, and `behavior` is where it goes. You can also add it to an existing HPA with `kubectl edit hpa`.

With several metrics, the HPA calculates each one and uses the largest answer.

## Scaling to zero

From v1.37, `minReplicas: 0` is allowed by default, but only when the HPA uses an object or external metric, such as a queue length. CPU and memory cannot work, because zero pods use nothing to measure.

## Do not fight the HPA

If a Deployment manifest also sets `replicas`, every `kubectl apply` resets the count and the HPA changes it back. Remove `replicas` from the manifest once an HPA owns it. Similarly, do not let an HPA and a VPA both act on CPU for one workload.

## Changing CPU and memory without a restart

A running pod's CPU and memory can be changed in place, through the `resize` subresource:

```bash
kubectl -n scale run big --image=nginx:1.29 --overrides='{"spec":{"containers":[{"name":"big","image":"nginx:1.29","resources":{"requests":{"cpu":"100m","memory":"64Mi"},"limits":{"cpu":"200m","memory":"128Mi"}}}]}}'
kubectl -n scale wait --for=condition=Ready pod/big --timeout=90s
kubectl -n scale patch pod big --subresource resize -p '{"spec":{"containers":[{"name":"big","resources":{"requests":{"cpu":"150m"},"limits":{"cpu":"300m"}}}]}}'
sleep 5
kubectl -n scale get pod big -o jsonpath='{.status.containerStatuses[0].resources}{"\n"}{.status.containerStatuses[0].restartCount}{"\n"}'
```

The limits change and the restart count stays 0. If the node lacks room, the pod gets a `PodResizePending` condition: `Deferred` means it will be retried, and `Infeasible` means it can never fit on this node.

## VPA in one paragraph

The VerticalPodAutoscaler watches real use and suggests requests. Its `updateMode` decides what it does with the suggestion: `Off` only recommends, `Initial` applies it to new pods, `Recreate` evicts pods to apply it, and `InPlaceOrRecreate` tries a resize first. It is installed separately and works through [custom resources](../05_Cluster_Administration/09-CRDs-and-Operators.md), so in an exam it would be provided for you.

## Troubleshooting

| Symptom | Cause | Check |
|---|---|---|
| `TARGETS` shows `<unknown>` | No metrics, or no CPU request | `kubectl top pods`; the pod's `requests` |
| `kubectl top` fails with "Metrics API not available" | Metrics server missing or unhealthy | `kubectl get apiservice v1beta1.metrics.k8s.io` |
| Never goes above a number | `maxReplicas`, a quota, or no room on nodes | `describe hpa`, then pending pods |
| Slow to shrink | The five minute window | `behavior.scaleDown` |
| `TARGETS` is right after a minute only | Metrics take time to arrive | Wait before you start debugging |

## Clean up

```bash
kubectl delete namespace scale --timeout=120s
```

## Check yourself

1. Three pods run at 100% with a 50% target. How many will the HPA want?
2. Why does the HPA show `<unknown>`?
3. Which field slows down or speeds up scaling down?

Answers: 6; the metrics server is missing or the container has no CPU request; `spec.behavior.scaleDown`.

Next: [resources, quotas and pod admission](05-Resources-Quotas-and-Pod-Admission.md).

## Further reading

- [Horizontal pod autoscaling](https://kubernetes.io/docs/concepts/workloads/autoscaling/horizontal-pod-autoscale/)
- [HPA walkthrough](https://kubernetes.io/docs/tasks/run-application/horizontal-pod-autoscale-walkthrough/)
- [Resize pod resources](https://kubernetes.io/docs/tasks/configure-pod-container/resize-container-resources/)
- [Autoscaling pods, nodes and events](../../Kubernetes/Scaling/Autoscaling-Pods-Nodes-and-Events.md) and [why an HPA can miss throttling](../../Kubernetes/Scaling/Why_HPA_Miss_CFS_Throttling.md) in this notebook
