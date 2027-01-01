---
title: "How a cluster works"
date: 2027-01-01
tags: cka, kubernetes, architecture, control-plane, kubelet
---

You type `kubectl create deployment web --image=nginx`. A few seconds later, nginx is running on some machine you never named. Who did that?

No single program did. You wrote a wish into a database, and several small programs each noticed a part that was theirs to do. If you know which program does which part, troubleshooting becomes a matter of asking "who should have acted, and why didn't they?" Troubleshooting is worth 30% of the exam.

For a deeper treatment, see [architecture and control loops](../../Kubernetes/Fundamentals/Kubernetes-Architecture-and-Control-Loops.md). This lesson covers what the exam needs.

## The parts

```mermaid
flowchart TB
    U["You, using kubectl"] --> API
    subgraph CP["Control plane node"]
      API["kube-apiserver"]
      ETCD[("etcd")]
      SCH["kube-scheduler"]
      CM["kube-controller-manager"]
      API --- ETCD
      SCH --> API
      CM --> API
    end
    subgraph W["Every node"]
      KL["kubelet"]
      CR["container runtime"]
      KP["kube-proxy"]
      KL --> CR
    end
    KL --> API
    KP --> API
```

Everything talks to the API server. Only the API server talks to etcd.

| Part | Its job | If it stops |
|---|---|---|
| `kube-apiserver` | Checks and stores every change; the only way in | `kubectl` fails; running pods carry on |
| `etcd` | The database holding all cluster state | The API server cannot work |
| `kube-scheduler` | Picks a node for each new pod | New pods stay `Pending`, with no events |
| `kube-controller-manager` | Runs the loops that create pods, replace lost ones, and so on | Scaling and self-healing stop |
| `kubelet` | Runs on every node; starts and watches that node's pods | The node becomes `NotReady` |
| Container runtime | Pulls images and runs containers, usually containerd | Pods cannot start on that node |
| `kube-proxy` | Programs the node so that Service addresses work | Services fail from that node |
| CoreDNS | Turns Service names into addresses | Names fail, addresses still work |
| Network plugin | Gives pods addresses and connects nodes | Nodes `NotReady`, or pods cannot talk |

Memorise the last column. It is a troubleshooting table in disguise.

## What happens when you create a deployment

```mermaid
sequenceDiagram
    participant K as kubectl
    participant A as API server
    participant C as Controller manager
    participant S as Scheduler
    participant L as kubelet
    K->>A: Create Deployment
    A->>A: Authenticate, authorise, admit, store
    C->>A: Sees Deployment, creates ReplicaSet
    C->>A: Sees ReplicaSet, creates Pods
    S->>A: Sees Pod without a node, picks one
    L->>A: Sees a Pod for its node
    L->>L: Starts containers
    L->>A: Reports status
```

Each program follows the same pattern, called a **control loop**: watch the wanted state, compare it with the real state, act to close the gap, repeat.

So a missing pod tells you where the chain broke:

- No ReplicaSet or pods at all: look at the controller manager.
- The pod exists, is `Pending` and has no node: look at the scheduler, or at the event it left.
- The pod has a node but is not running: look at that node's kubelet, the image and the volumes.

## Where things live on a kubeadm node

The control plane of a kubeadm cluster runs as **static pods**: pods the kubelet starts from files on disk, without asking the API server. That solves the chicken-and-egg problem of running the API server on Kubernetes.

| Path | What it holds |
|---|---|
| `/etc/kubernetes/manifests/` | Static pod files for the four control plane parts |
| `/etc/kubernetes/pki/` | Certificates and keys |
| `/etc/kubernetes/admin.conf` | Administrator kubeconfig |
| `/etc/kubernetes/kubelet.conf` | The kubelet's own kubeconfig |
| `/var/lib/kubelet/config.yaml` | kubelet settings |
| `/var/lib/kubelet/kubeadm-flags.env` | Extra kubelet flags |
| `/var/lib/etcd/` | etcd's data |
| `/etc/cni/net.d/` and `/opt/cni/bin/` | Network plugin settings and programs |
| `/var/log/pods/` and `/var/log/containers/` | Container logs |

To change an API server flag, edit its file in `/etc/kubernetes/manifests`. The kubelet notices and restarts it. There is no `kubectl` step.

### Look for yourself

```bash
kubectl get nodes -o wide
kubectl -n kube-system get pods -o wide
docker exec cka-control-plane ls /etc/kubernetes/manifests /etc/kubernetes/pki
docker exec cka-control-plane systemctl is-active kubelet containerd
docker exec cka-control-plane crictl ps
docker exec cka-control-plane grep staticPodPath /var/lib/kubelet/config.yaml
```

The kubelet and containerd are system services, managed with `systemctl` and logged to `journalctl`. The rest are containers, seen with `kubectl` or, when the API server is down, with `crictl`. Knowing which tool applies saves minutes.

## The path of a request through the API server

1. **Authentication**: who are you? Usually a client certificate or a token.
2. **Authorisation**: may you do this? Usually [RBAC](../05_Cluster_Administration/01-RBAC-and-ServiceAccounts.md).
3. **Admission**: is the object acceptable, and should it be changed? Quotas, defaults and pod security act here.
4. **Validation and storage**: is every field legal? If so, it is written to etcd.

The error tells you which step refused:

| Message | Step |
|---|---|
| `Unauthorized` (401) | Authentication |
| `Forbidden` (403), "cannot create resource" | Authorisation |
| `Forbidden`, "exceeded quota" or "violates PodSecurity" | Admission |
| `is invalid` | Validation |

## Hands-on lab: stop the scheduler

Goal: see one part of the chain missing.

### Step 1: remove the scheduler

Moving the file out of the folder stops the static pod:

```bash
docker exec cka-control-plane mv /etc/kubernetes/manifests/kube-scheduler.yaml /root/
sleep 25
kubectl create deployment orphan --image=nginx:1.29
sleep 5
kubectl get pods -l app=orphan -o wide
kubectl describe pod -l app=orphan | tail -5
```

Expected: the pod exists, because the controller manager is healthy. It is `Pending`, has no node and has no events, because nobody is looking at it.

### Step 2: be the scheduler

Scheduling is only the act of naming a node. You can do it by hand by creating a pod with `nodeName` already set:

```bash
kubectl run manual --image=nginx:1.29 --overrides='{"spec":{"nodeName":"cka-worker"}}'
kubectl wait --for=condition=Ready pod/manual --timeout=90s
kubectl get pod manual -o wide
```

It runs, with no scheduler in the cluster.

### Step 3: put it back

```bash
docker exec cka-control-plane mv /root/kube-scheduler.yaml /etc/kubernetes/manifests/
sleep 20
kubectl wait --for=condition=Ready pod -l app=orphan --timeout=120s
kubectl get pods -l app=orphan -o wide
```

The waiting pod is picked up. Nothing was lost, because the wish was still in etcd.

### Break it

Do the same with `kube-controller-manager.yaml`. Then delete the `orphan` pod and explain why nothing replaces it. Put the file back and watch.

### Clean up

```bash
kubectl delete deployment orphan
kubectl delete pod manual --grace-period=0 --force
```

## Common mistakes

| Mistake | Why it is wrong |
|---|---|
| Looking for `systemctl status kube-apiserver` | It is a static pod, not a service, in a kubeadm cluster |
| Running `kubectl delete pod` on the API server to stop it | That deletes only the mirror object; the kubelet keeps the container |
| Leaving a backup copy in the manifests folder | The kubelet may start both files |
| Assuming a dead API server kills applications | Running pods continue; only changes stop |

## Check yourself

1. Which component writes to etcd?
2. A pod is `Pending` with no events. What do you suspect?
3. Which two parts of a kubeadm node do you check with `systemctl`?
4. How do you change an API server flag?

Answers: only the API server; the scheduler is not running, or the pod names a scheduler that does not exist; the kubelet and the container runtime; edit `/etc/kubernetes/manifests/kube-apiserver.yaml` on the control plane node.

Next: [pods, labels and namespaces](04-Pods-Labels-and-Namespaces.md).

## Further reading

- [Kubernetes components](https://kubernetes.io/docs/concepts/overview/components/)
- [Static pods](https://kubernetes.io/docs/tasks/configure-pod-container/static-pod/)
- [Controlling access to the API](https://kubernetes.io/docs/concepts/security/controlling-access/)
