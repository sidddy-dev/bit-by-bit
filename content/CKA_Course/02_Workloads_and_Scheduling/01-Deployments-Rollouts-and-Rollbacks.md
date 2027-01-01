---
title: "Deployments, rollouts and rollbacks"
date: 2027-01-01
tags: cka, kubernetes, deployments, rollout, workloads
---

You change an image tag, and thirty copies of your application move to the new version without anyone noticing. Then the new version turns out to be broken, and one command brings the old one back. A Deployment does both.

Exam domain: Workloads and Scheduling, 15%. Competency: application deployments, rolling updates and rollbacks.

## The three layers

A **Deployment** owns **ReplicaSets**, and a ReplicaSet owns **pods**.

```mermaid
flowchart LR
    D["Deployment web"] --> R1["ReplicaSet, old template, 0 pods"]
    D --> R2["ReplicaSet, new template, 3 pods"]
    R2 --> P1["Pod"]
    R2 --> P2["Pod"]
    R2 --> P3["Pod"]
```

A ReplicaSet only keeps a number of identical pods alive. The Deployment creates a new ReplicaSet each time the **pod template** changes, and moves pods from the old one to the new one. Old ReplicaSets stay at zero pods, which is what makes a rollback instant.

Scaling does not change the template, so it does not create a new ReplicaSet or a new revision.

## Reading a deployment

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: web
spec:
  replicas: 3
  revisionHistoryLimit: 10
  selector:
    matchLabels:
      app: web
  strategy:
    type: RollingUpdate
    rollingUpdate:
      maxSurge: 1
      maxUnavailable: 0
  template:
    metadata:
      labels:
        app: web
    spec:
      containers:
      - name: nginx
        image: nginx:1.28
```

`selector.matchLabels` must match the template's labels, and it cannot be changed later.

## Rolling update settings

| Setting | Meaning | Default |
|---|---|---|
| `maxSurge` | How many extra pods may exist during the update | 25%, rounded up |
| `maxUnavailable` | How many pods may be missing during the update | 25%, rounded down |
| `minReadySeconds` | How long a pod must stay ready before it counts | 0 |
| `progressDeadlineSeconds` | When to report the rollout as failed | 600 |

Work one example by hand. With 4 replicas, `maxSurge: 1` and `maxUnavailable: 1`, there are never fewer than 3 available pods or more than 5 in total.

`maxSurge: 0` with `maxUnavailable: 0` is not allowed, because nothing could move.

The other strategy, `type: Recreate`, stops every old pod before starting a new one. It causes downtime. Use it when two versions must not run together, for example when both would write to one volume.

A rollout only waits for a pod to be ready, and without a [readiness probe](03-Self-Healing-Probes-and-Other-Controllers.md) "ready" means only "the process started".

## Hands-on lab

### Step 1: create and update

```bash
kubectl create namespace roll
kubectl -n roll create deployment web --image=nginx:1.28 --replicas=3
kubectl -n roll rollout status deployment web --timeout=120s
kubectl -n roll annotate deployment web kubernetes.io/change-cause='nginx 1.28'
kubectl -n roll set image deployment/web nginx=nginx:1.29
kubectl -n roll annotate deployment web kubernetes.io/change-cause='nginx 1.29'
kubectl -n roll rollout status deployment web --timeout=120s
kubectl -n roll get replicasets
kubectl -n roll rollout history deployment web
```

Two ReplicaSets exist, one with 0 pods and one with 3. The `change-cause` annotation fills the last column of the history. The old `--record` flag is deprecated; the annotation is the way to do it.

`nginx=` in `set image` is the container's name, not the image's. `kubectl create deployment` names the container after the image.

### Step 2: a broken release

```bash
kubectl -n roll set image deployment/web nginx=nginx:does-not-exist
sleep 15
kubectl -n roll get pods
kubectl -n roll rollout status deployment web --timeout=5s || true
```

One new pod is stuck in `ErrImagePull` or `ImagePullBackOff`. The three old pods still serve, because the default `maxUnavailable` of 25% of 3 rounds down to 0. The rollout protects you by stopping.

### Step 3: roll back

```bash
kubectl -n roll rollout undo deployment web
kubectl -n roll rollout status deployment web --timeout=120s
kubectl -n roll get deployment web -o jsonpath='{.spec.template.spec.containers[0].image}{"\n"}'
kubectl -n roll rollout history deployment web
```

`undo` returns to the previous revision. For a specific one, look first, then choose:

```bash
kubectl -n roll rollout history deployment web --revision=1
kubectl -n roll rollout undo deployment web --to-revision=1
kubectl -n roll rollout status deployment web --timeout=120s
```

After an undo, the revision you returned to gets a new number, so its old number disappears from the list. Notice too that the broken revision shows "nginx 1.29" as its cause: the annotation is carried over until you change it. Trust the image in `--revision=N`, not the note.

### Step 4: pause, change several things, resume

```bash
kubectl -n roll rollout pause deployment web
kubectl -n roll set image deployment/web nginx=nginx:1.29
kubectl -n roll set resources deployment web --requests=cpu=50m,memory=32Mi
kubectl -n roll rollout resume deployment web
kubectl -n roll rollout status deployment web --timeout=120s
```

Pausing groups the changes into one rollout. A paused deployment that "ignores" your changes is a neat troubleshooting trap: `kubectl describe` shows `Paused`.

### Step 5: restart and scale

```bash
kubectl -n roll rollout restart deployment web
kubectl -n roll scale deployment web --replicas=5
kubectl -n roll rollout status deployment web --timeout=120s
kubectl -n roll get pods -o wide
```

`rollout restart` replaces every pod gradually, by adding an annotation to the template. Use it to pick up a changed Secret or ConfigMap.

### Break it

Set `maxUnavailable: 100%`, change the image to one that does not exist, and watch what happens to the old pods. Then explain why the defaults are safer.

### Clean up

```bash
kubectl delete namespace roll --timeout=120s
```

## Common mistakes

| Mistake | Do this instead |
|---|---|
| Editing the ReplicaSet or a pod | Edit the Deployment; it overwrites the others |
| Changing `selector` on a live Deployment | Delete and recreate it; the field cannot be changed |
| Using the image name in `set image` | Use the container's name |
| Declaring success at `configured` | Run `rollout status` |
| Setting `revisionHistoryLimit: 0` | You lose the ability to roll back |

## Exam-style practice

1. In namespace `exam`, create a deployment `front` with 4 replicas of `nginx:1.28`, `maxSurge` 1 and `maxUnavailable` 0. Update it to `nginx:1.29`, then roll it back.

One solution:

```bash
kubectl create namespace exam
kubectl -n exam create deployment front --image=nginx:1.28 --replicas=4
kubectl -n exam patch deployment front -p '{"spec":{"strategy":{"rollingUpdate":{"maxSurge":1,"maxUnavailable":0}}}}'
kubectl -n exam rollout status deployment front --timeout=120s
kubectl -n exam set image deployment/front nginx=nginx:1.29
kubectl -n exam rollout status deployment front --timeout=120s
kubectl -n exam rollout undo deployment front
kubectl -n exam rollout status deployment front --timeout=120s
kubectl -n exam get deployment front -o jsonpath='{.spec.template.spec.containers[0].image}{"\n"}'
kubectl delete namespace exam --timeout=120s
```

## Check yourself

1. Why does scaling not create a revision?
2. With 10 replicas and the defaults, how few pods can be available during an update, and how many can exist?
3. When is `Recreate` right?

Answers: the pod template did not change; at least 8 available and at most 13 in total; when two versions must not run at once.

Next: [ConfigMaps and Secrets](02-ConfigMaps-and-Secrets.md).

## Further reading

- [Deployments](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/)
- [Workloads, probes, rollouts and graceful shutdown](../../Kubernetes/Fundamentals/Workloads-Probes-Rollouts-and-Graceful-Shutdown.md), a deeper note in this notebook
