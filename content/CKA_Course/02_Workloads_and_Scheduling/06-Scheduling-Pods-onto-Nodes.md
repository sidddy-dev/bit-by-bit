---
title: "Scheduling pods onto nodes"
date: 2027-01-01
tags: cka, kubernetes, scheduling, affinity, taints, priority
---

"Run this pod only on nodes with an SSD." "Keep these three copies on different machines." "Nothing else may use the GPU node." These are all scheduling rules, and each has its own field.

Exam domain: Workloads and Scheduling, 15%. Competency: pod admission and scheduling, including node affinity.

## How the scheduler chooses

For each new pod, the scheduler does two things:

1. **Filter**: remove nodes that cannot run it, because of resources, labels, taints or volumes.
2. **Score**: rank the rest and pick the best.

If nothing passes the filter, the pod stays `Pending` and an event says why for every node. The decision is made once; running pods are not moved later.

## Choosing a tool

| You want | Use |
|---|---|
| Only nodes with this exact label | `nodeSelector` |
| Richer rules, or "prefer" | Node affinity |
| Near or away from other pods | Pod affinity or anti-affinity |
| Copies spread evenly | Topology spread constraints |
| Keep pods off a node | Taint on the node |
| Let a pod ignore a taint | Toleration on the pod |
| This node, no questions | `nodeName`, which skips the scheduler |

## nodeSelector and node affinity

```bash
kubectl create namespace place
kubectl label node cka-worker disk=ssd
kubectl label node cka-worker2 disk=hdd
kubectl -n place apply -f - <<'EOF'
apiVersion: v1
kind: Pod
metadata: {name: simple}
spec:
  nodeSelector: {disk: ssd}
  containers: [{name: c, image: nginx:1.29}]
---
apiVersion: v1
kind: Pod
metadata: {name: rich}
spec:
  affinity:
    nodeAffinity:
      requiredDuringSchedulingIgnoredDuringExecution:
        nodeSelectorTerms:
        - matchExpressions:
          - {key: disk, operator: In, values: [ssd, hdd]}
      preferredDuringSchedulingIgnoredDuringExecution:
      - weight: 50
        preference:
          matchExpressions:
          - {key: disk, operator: In, values: [hdd]}
  containers: [{name: c, image: nginx:1.29}]
EOF
kubectl -n place wait --for=condition=Ready pod --all --timeout=90s
kubectl -n place get pods -o wide
```

The long names say when the rule applies: during scheduling, and not to pods already running. `required` must hold; `preferred` is a wish with a weight.

The operators are `In`, `NotIn`, `Exists`, `DoesNotExist`, `Gt` and `Lt`. One trap: several entries under `nodeSelectorTerms` are joined with **or**, while several entries under one `matchExpressions` are joined with **and**.

## Taints and tolerations

A taint is on the **node** and says "stay away". A toleration is on the **pod** and says "I do not mind".

| Effect | Meaning |
|---|---|
| `NoSchedule` | New pods without a toleration are not placed here |
| `PreferNoSchedule` | Avoided if possible |
| `NoExecute` | Also evicts pods already running |

```bash
kubectl taint node cka-worker2 team=data:NoSchedule
kubectl -n place apply -f - <<'EOF'
apiVersion: v1
kind: Pod
metadata: {name: refused}
spec:
  nodeSelector: {disk: hdd}
  containers: [{name: c, image: nginx:1.29}]
---
apiVersion: v1
kind: Pod
metadata: {name: allowed}
spec:
  nodeSelector: {disk: hdd}
  tolerations:
  - {key: team, operator: Equal, value: data, effect: NoSchedule}
  containers: [{name: c, image: nginx:1.29}]
EOF
kubectl -n place wait --for=condition=Ready pod/allowed --timeout=90s
kubectl -n place describe pod refused | tail -3
kubectl taint node cka-worker2 team=data:NoSchedule-
kubectl -n place wait --for=condition=Ready pod/refused --timeout=90s
```

A trailing minus removes a taint. Read the event: it counts the nodes and gives a reason for each group.

**A toleration permits; it does not attract.** To reserve a node for one team you need both a taint, to keep others off, and a `nodeSelector` or affinity, to bring the team's pods there.

Kubernetes uses taints itself. A node that is not ready gets `node.kubernetes.io/not-ready:NoExecute`. Pods tolerate that for 300 seconds by default, which is why pods on a dead node are replaced only after about five minutes.

## Keeping copies apart

### Anti-affinity

"At most one copy per node":

```bash
kubectl -n place apply -f - <<'EOF'
apiVersion: apps/v1
kind: Deployment
metadata: {name: apart}
spec:
  replicas: 3
  selector: {matchLabels: {app: apart}}
  template:
    metadata: {labels: {app: apart}}
    spec:
      affinity:
        podAntiAffinity:
          requiredDuringSchedulingIgnoredDuringExecution:
          - labelSelector: {matchLabels: {app: apart}}
            topologyKey: kubernetes.io/hostname
      containers: [{name: c, image: nginx:1.29}]
EOF
sleep 10
kubectl -n place get pods -l app=apart -o wide
```

Two run and one is `Pending`, because only two nodes accept ordinary pods. `topologyKey` is the node label that defines "the same place": `kubernetes.io/hostname` for a node, `topology.kubernetes.io/zone` for a zone.

### Topology spread

"Keep the counts even":

```bash
kubectl -n place apply -f - <<'EOF'
apiVersion: apps/v1
kind: Deployment
metadata: {name: even}
spec:
  replicas: 4
  selector: {matchLabels: {app: even}}
  template:
    metadata: {labels: {app: even}}
    spec:
      topologySpreadConstraints:
      - maxSkew: 1
        topologyKey: kubernetes.io/hostname
        whenUnsatisfiable: ScheduleAnyway
        labelSelector: {matchLabels: {app: even}}
      containers: [{name: c, image: nginx:1.29}]
EOF
kubectl -n place rollout status deployment even --timeout=90s
kubectl -n place get pods -l app=even -o custom-columns=NODE:.spec.nodeName --no-headers | sort | uniq -c
```

`maxSkew` is the largest allowed difference between places. `DoNotSchedule` makes it a hard rule, and `ScheduleAnyway` a preference.

## Priority and preemption

A **PriorityClass** gives pods a number. When an important pod does not fit, the scheduler may evict less important ones.

```bash
kubectl create priorityclass important --value=100000 --description="Business critical"
kubectl get priorityclasses
kubectl -n place create deployment vip --image=nginx:1.29
kubectl -n place patch deployment vip -p '{"spec":{"template":{"spec":{"priorityClassName":"important"}}}}'
kubectl -n place rollout status deployment vip --timeout=90s
kubectl -n place get pods -l app=vip -o jsonpath='{.items[0].spec.priority}{"\n"}'
```

The two `system-` classes are built in, with values around two billion. Your own classes can be at most one billion. A task may say "one less than the highest user-defined class": list them, ignore the `system-` ones, subtract one. The value of a class cannot be edited later.

## Static pods

A static pod is started by the kubelet from a file, without the scheduler:

```bash
docker exec cka-worker sh -c 'cat > /etc/kubernetes/manifests/static-web.yaml <<EOF
apiVersion: v1
kind: Pod
metadata: {name: static-web}
spec:
  containers: [{name: web, image: nginx:1.29}]
EOF'
sleep 25
kubectl get pods -o wide | grep static-web
docker exec cka-worker rm /etc/kubernetes/manifests/static-web.yaml
```

Its name gets the node's name added. Deleting it with `kubectl` does nothing lasting; remove the file. The folder is set by `staticPodPath` in `/var/lib/kubelet/config.yaml`. From v1.37 a static pod may not refer to ConfigMaps or Secrets.

## Reading `FailedScheduling`

| Event says | Meaning | Fix |
|---|---|---|
| `Insufficient cpu` or `memory` | Requests do not fit | Lower requests, free space or add a node |
| `had untolerated taint` | A taint blocks the pod | Add a toleration or remove the taint |
| `didn't match Pod's node affinity/selector` | No node has the label | Fix the label or the rule |
| `didn't match pod anti-affinity rules` | Not enough separate nodes | Use `preferred`, or fewer copies |
| `were unschedulable` | The node is cordoned | `kubectl uncordon` |
| `unbound immediate PersistentVolumeClaims` | Storage problem | [Look at the claim](../04_Storage/01-Volumes-PersistentVolumes-and-Claims.md) |
| No event at all | No scheduler is acting | Check the scheduler and `schedulerName` |

## Clean up

```bash
kubectl delete namespace place --timeout=120s
kubectl delete priorityclass important
kubectl label node cka-worker cka-worker2 disk-
```

## Exam-style practice

1. Run a pod `cp-pod` from `nginx:1.29` on a control plane node, without naming the node or changing its labels.

One solution:

```bash
kubectl apply -f - <<'EOF'
apiVersion: v1
kind: Pod
metadata: {name: cp-pod}
spec:
  nodeSelector:
    node-role.kubernetes.io/control-plane: ""
  tolerations:
  - {key: node-role.kubernetes.io/control-plane, operator: Exists, effect: NoSchedule}
  containers: [{name: c, image: nginx:1.29}]
EOF
kubectl wait --for=condition=Ready pod/cp-pod --timeout=90s
kubectl get pod cp-pod -o wide
kubectl delete pod cp-pod
```

## Check yourself

1. You tainted a node for the data team, but their pods land elsewhere. Why?
2. What is the difference between `required` and `preferred`?
3. How do you remove a taint?

Answers: a toleration does not attract, so add a node selector or affinity; `required` blocks scheduling, `preferred` only influences scoring; repeat the taint with a trailing minus.

Next: [pod connectivity](../03_Services_and_Networking/01-How-Pods-Connect.md).

## Further reading

- [Assigning pods to nodes](https://kubernetes.io/docs/concepts/scheduling-eviction/assign-pod-node/)
- [Taints and tolerations](https://kubernetes.io/docs/concepts/scheduling-eviction/taint-and-toleration/)
- [Topology spread constraints](https://kubernetes.io/docs/concepts/scheduling-eviction/topology-spread-constraints/)
- [Pod priority and preemption](https://kubernetes.io/docs/concepts/scheduling-eviction/pod-priority-preemption/)
- [A deeper note on scheduling](../../Kubernetes/Scheduling/Scheduling-Requests-Affinity-Taints-and-Priority.md) in this notebook
