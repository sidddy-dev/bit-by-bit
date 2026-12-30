---
title: "Kubernetes scheduling: requests, affinity, taints and priority"
date: 2026-12-29
tags: kubernetes, scheduling, resources, qos, interview
---

A pod has been `Pending` for twenty minutes, although your dashboards say the cluster is only 30% used. Another pod is killed for memory while its neighbour, using far more, survives. Why?

The short answer is that the scheduler places pods using what they **request**, not what they use, and filters nodes by your rules. When memory runs short, the kubelet and kernel choose victims partly by how requests and limits were set.

## Why it matters

Scheduling questions test whether you can read a `Pending` pod, size workloads and keep replicas apart. Bad requests also waste a large part of many cloud bills.

This builds on [architecture](../Fundamentals/Kubernetes-Architecture-and-Control-Loops.md), [workloads](../Fundamentals/Workloads-Probes-Rollouts-and-Graceful-Shutdown.md) and [CPU scheduling](../../Linux/Scheduling.md).

## The pieces involved

```mermaid
flowchart LR
    P["Unscheduled pod"] --> F["Filter: which nodes can run it?"]
    F --> S["Score: which of those is best?"]
    S --> B["Bind the pod to the node"]
    F -->|none| PR["Preemption, or stay Pending"]
```

**Filtering** removes nodes that lack free requested resources or break a rule. **Scoring** ranks the rest, for example to spread replicas. The scheduler decides once. It does not move running pods later.

## Requests and limits

| Setting | Effect |
|---|---|
| CPU request | Reserved for scheduling, and the pod's share when CPU is contended |
| CPU limit | A hard cap per period; exceeding it throttles |
| Memory request | Reserved for scheduling, and used when deciding evictions |
| Memory limit | A hard cap; exceeding it gets the container killed |

A node's **allocatable** resources are its capacity minus what the system reserves. The sum of requests on a node cannot exceed it. Actual use can be far lower, which is how a cluster looks idle but full.

CPU is **compressible**: a shortage slows things down. Memory is not: a shortage kills.

Guidance, not rules:

- Set requests from measured use, with headroom.
- Set a memory limit, often equal to the request for predictability.
- Think carefully before setting CPU limits: throttling hurts latency even when the node has idle CPU. Some teams need them for fairness or predictability.
- Use `LimitRange` for defaults and `ResourceQuota` for namespace ceilings.

## Quality of service

| Class | When | Under memory pressure |
|---|---|---|
| Guaranteed | Every container has CPU and memory limits equal to requests | Killed last |
| Burstable | Some requests or limits, but not Guaranteed | In between |
| BestEffort | None at all | Killed first |

The kubelet's eviction also looks at whether a pod uses more than it requested, and at priority. So a small pod far above its request can be evicted before a large one within it.

`OOMKilled` comes from the kernel when a container exceeds its own limit, or the node runs out. `Evicted` is the kubelet acting before that happens.

## Placement rules

| Rule | Says |
|---|---|
| `nodeSelector` | Only nodes with these labels |
| Node affinity | Required or preferred node labels, with richer matching |
| Pod affinity | Near pods with these labels |
| Pod anti-affinity | Away from pods with these labels |
| Topology spread | Keep the count even across zones or nodes |
| Taints and tolerations | Nodes repel pods unless the pod tolerates the taint |

`topologyKey` names what "near" or "apart" means: a node, or a zone.

**A toleration permits; it does not attract.** To dedicate nodes to a database you need a taint, to keep others off, **and** a selector or affinity, to bring the database there.

Taint effects are `NoSchedule`, `PreferNoSchedule` and `NoExecute`, which also evicts running pods.

Required rules can leave pods pending. Prefer "preferred" rules unless breaking the rule would be worse than not running.

## Priority and preemption

A `PriorityClass` gives pods a number. If an important pod cannot be placed, the scheduler may evict lower priority pods to make room. It helps critical work and can surprise others, so reserve high values for few things.

A PodDisruptionBudget is respected where possible during preemption, but not guaranteed.

## Keeping nodes well used

- Bin packing against spreading is a trade-off between cost and blast radius.
- Autoscalers add nodes for pods that are pending, based on requests.
- A descheduler can move pods later if the placement drifts.
- Reserve resources for the system and kubelet, so that a busy node does not starve them.

## Common mistakes

### No requests

The scheduler packs blindly, and the pods are first to be evicted.

### Requests far above use

Nodes look full and money is wasted.

### Toleration without a selector

The pod may still land anywhere.

### Required anti-affinity by node with more replicas than nodes

The extra ones never schedule.

### Reading CPU throttling as a lack of node CPU

The limit, not the node, is the cause.

## Hands-on lab

Goal: see QoS, spreading, taints and preemption on three nodes.

You need Docker with at least 4 CPUs and 4 GB of memory. Three privileged containers form a throwaway cluster.

```bash
LAB=$(mktemp -d)
cd "$LAB"
docker network create k8s-lab-net
docker run -d --name k8s-lab --hostname server --network k8s-lab-net --privileged \
  --tmpfs /run --tmpfs /var/run -e K3S_TOKEN=labtoken \
  rancher/k3s:v1.33.5-k3s1 server --disable=traefik --disable=metrics-server
for n in 1 2; do
  docker run -d --name k8s-lab-agent$n --hostname agent$n --network k8s-lab-net --privileged \
    --tmpfs /run --tmpfs /var/run -e K3S_URL=https://k8s-lab:6443 -e K3S_TOKEN=labtoken \
    rancher/k3s:v1.33.5-k3s1 agent
done
k() { docker exec -i k8s-lab kubectl "$@"; }
until [ "$(k get nodes --no-headers 2>/dev/null | grep -c ' Ready')" = 3 ]; do sleep 3; done
k label node server zone=a
k label node agent1 zone=b
k label node agent2 zone=c
```

### Step 1: quality of service

```bash
k apply -f - <<'EOF'
apiVersion: v1
kind: Pod
metadata: {name: guaranteed}
spec:
  containers: [{name: c, image: busybox:1.36, command: [sleep, "600"], resources: {requests: {cpu: 100m, memory: 64Mi}, limits: {cpu: 100m, memory: 64Mi}}}]
---
apiVersion: v1
kind: Pod
metadata: {name: burstable}
spec:
  containers: [{name: c, image: busybox:1.36, command: [sleep, "600"], resources: {requests: {cpu: 100m}}}]
---
apiVersion: v1
kind: Pod
metadata: {name: besteffort}
spec:
  containers: [{name: c, image: busybox:1.36, command: [sleep, "600"]}]
EOF
sleep 5
k get pods -o custom-columns=NAME:.metadata.name,QOS:.status.qosClass
k delete pod guaranteed burstable besteffort --grace-period=0 --force
```

### Step 2: a pod that cannot fit

```bash
k run huge --image=busybox:1.36 --overrides='{"spec":{"containers":[{"name":"huge","image":"busybox:1.36","resources":{"requests":{"cpu":"64"}}}]}}'
sleep 5
k get events --field-selector involvedObject.name=huge -o custom-columns=REASON:.reason,MESSAGE:.message
k delete pod huge
```

Expected: `FailedScheduling` with "Insufficient cpu" on all three nodes. This message is the first thing to read for any pending pod.

### Step 3: spread across zones

```bash
k apply -f - <<'EOF'
apiVersion: apps/v1
kind: Deployment
metadata: {name: spread}
spec:
  replicas: 6
  selector: {matchLabels: {app: spread}}
  template:
    metadata: {labels: {app: spread}}
    spec:
      terminationGracePeriodSeconds: 1
      topologySpreadConstraints:
      - {maxSkew: 1, topologyKey: zone, whenUnsatisfiable: DoNotSchedule, labelSelector: {matchLabels: {app: spread}}}
      containers: [{name: c, image: busybox:1.36, command: [sleep, "3600"]}]
EOF
k rollout status deployment/spread --timeout=180s
k get pods -l app=spread -o custom-columns=NODE:.spec.nodeName --no-headers | sort | uniq -c
k delete deployment spread
```

Expected: two on each node.

### Step 4: taints and tolerations

```bash
k taint node agent2 dedicated=db:NoSchedule
k run onlydb --image=busybox:1.36 --overrides='{"spec":{"nodeSelector":{"zone":"c"},"containers":[{"name":"onlydb","image":"busybox:1.36","command":["sleep","600"]}]}}'
sleep 5
k get events --field-selector involvedObject.name=onlydb -o custom-columns=MESSAGE:.message
k run tolerant --image=busybox:1.36 --overrides='{"spec":{"nodeSelector":{"zone":"c"},"tolerations":[{"key":"dedicated","operator":"Equal","value":"db","effect":"NoSchedule"}],"containers":[{"name":"tolerant","image":"busybox:1.36","command":["sleep","600"]}]}}'
sleep 8
k get pod tolerant -o wide
k delete pod onlydb tolerant --grace-period=0 --force
k taint node agent2 dedicated-
```

Expected: `onlydb` is rejected for the taint, and `tolerant` runs on `agent2`.

### Step 5: preemption

```bash
CPU=$(k get node agent1 -o jsonpath='{.status.allocatable.cpu}')
BIG=$((CPU / 2 + 1))
k apply -f - <<EOF
apiVersion: scheduling.k8s.io/v1
kind: PriorityClass
metadata: {name: urgent}
value: 100000
---
apiVersion: apps/v1
kind: Deployment
metadata: {name: filler}
spec:
  replicas: 3
  selector: {matchLabels: {app: filler}}
  template:
    metadata: {labels: {app: filler}}
    spec:
      terminationGracePeriodSeconds: 1
      affinity:
        podAntiAffinity:
          requiredDuringSchedulingIgnoredDuringExecution:
          - {labelSelector: {matchLabels: {app: filler}}, topologyKey: kubernetes.io/hostname}
      containers: [{name: c, image: busybox:1.36, command: [sleep, "3600"], resources: {requests: {cpu: "$BIG"}}}]
EOF
k rollout status deployment/filler --timeout=180s
k run vip --image=busybox:1.36 --overrides="{\"spec\":{\"priorityClassName\":\"urgent\",\"containers\":[{\"name\":\"vip\",\"image\":\"busybox:1.36\",\"command\":[\"sleep\",\"600\"],\"resources\":{\"requests\":{\"cpu\":\"$BIG\"}}}]}}"
sleep 20
k get pods -o wide
k get events --field-selector reason=Preempted -o custom-columns=REASON:.reason,MESSAGE:.message
```

Expected: `vip` runs, one `filler` pod is evicted and its replacement stays `Pending`.

### Break it

- Use required anti-affinity by node with four replicas on three nodes and explain the event.
- Change the spread constraint to `ScheduleAnyway` and cordon one node.
- Give a pod a memory limit and allocate past it. Is it `OOMKilled` or `Evicted`?

### Clean up

```bash
docker rm -f k8s-lab k8s-lab-agent1 k8s-lab-agent2
docker network rm k8s-lab-net
cd /
rm -rf "$LAB"
```

## A lab scenario: the upgrade that would not finish

This is hypothetical. A team runs three replicas with **required** anti-affinity by node, on a three-node pool, with a PodDisruptionBudget of three available. A node upgrade tries to drain one node. The budget forbids removing a pod, and a replacement cannot be scheduled elsewhere. The upgrade hangs.

The fix is a budget that allows one disruption, preferred rather than required spreading, or a spare node during upgrades.

## Troubleshooting

| Message or symptom | Meaning | Action |
|---|---|---|
| `Insufficient cpu` or `memory` | Requests do not fit | Lower requests, add nodes |
| `had untolerated taint` | Taint repels the pod | Add a toleration, or use other nodes |
| `didn't match Pod's node affinity/selector` | No node has the labels | Check labels |
| `didn't match pod anti-affinity rules` | Too few topology domains | Relax the rule or add nodes |
| `volume node affinity conflict` | The volume is in another zone | Schedule in that zone |
| No events at all | No scheduler claims it | `schedulerName` and scheduler health |
| Evicted pods | Node pressure | Node conditions and requests against use |

## At scale

- Track requested against used for each team, and give them the figures.
- Use automated recommendations, but review them before applying.
- Spread critical services across zones and nodes, with disruption budgets that still allow progress.
- Keep headroom for failover: losing a zone must leave enough room.
- Separate unusual hardware, such as GPUs, with taints.

## Interview questions

Answer each aloud before reading the outlines.

### Core

1. What is the difference between a request and a limit?
2. What are the QoS classes?
3. What do taints and tolerations do?

### Deeper

4. Why might a pod be pending on an idle cluster?
5. How do you keep replicas in different zones?
6. What is preemption?

### Senior and staff

7. How would you cut wasted capacity without causing incidents?
8. Would you set CPU limits?

### Live

9. "Pods of one service are `OOMKilled` every afternoon."

## Answer outlines

### 1. Request and limit

Reservation used for placement against a hard cap at run time.

### 2. QoS

Guaranteed, Burstable, BestEffort, and their effect under pressure.

### 3. Taints

Nodes repel pods without a matching toleration. Attraction needs affinity.

### 4. Pending

Requests, not use, fill nodes. Or rules exclude them. Read the event.

### 5. Zones

Topology spread constraints or anti-affinity by zone, plus capacity in each.

### 6. Preemption

Evicting lower priority pods so a higher one can be placed.

### 7. Waste

Measure, rank by gap, right size gradually with headroom, watch latency and restarts, use autoscaling and better packing, and keep failover room.

### 8. CPU limits

Explain throttling against fairness. Decide by workload: often none for latency sensitive services with good requests, limits where predictability or isolation matters.

### 9. OOM

Check limit, usage graph and last state, the afternoon traffic or job, heap settings against the limit, leaks and page cache accounting. Raise the limit only with a reason.

## Quick recall

- Scheduling uses requests.
- Memory kills, CPU throttles.
- Tolerate is not attract.
- Spread by topology key.
- Priority can evict.
- Read `FailedScheduling`.

Review these after 1, 3, 7, 21 and 60 days:

1. What makes a pod Guaranteed?
2. `OOMKilled` or `Evicted`: who acts?
3. How do you dedicate nodes?
4. What does `maxSkew: 1` mean?
5. Why can a disruption budget block an upgrade?

## Wrapping up and further reading

The scheduler is predictable: it adds up requests and applies your rules. When a pod will not land, read its event before guessing. Run the lab and change one rule at a time.

Further reading:

- [Kubernetes: resource management](https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/)
- [Kubernetes: pod quality of service](https://kubernetes.io/docs/concepts/workloads/pods/pod-qos/)
- [Kubernetes: assigning pods to nodes](https://kubernetes.io/docs/concepts/scheduling-eviction/assign-pod-node/)
- [Kubernetes: taints and tolerations](https://kubernetes.io/docs/concepts/scheduling-eviction/taint-and-toleration/)
- [Kubernetes: node pressure eviction](https://kubernetes.io/docs/concepts/scheduling-eviction/node-pressure-eviction/)
- [Kubernetes: priority and preemption](https://kubernetes.io/docs/concepts/scheduling-eviction/pod-priority-preemption/)
