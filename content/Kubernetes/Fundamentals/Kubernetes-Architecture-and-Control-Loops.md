---
title: "Kubernetes architecture: desired state and control loops"
date: 2026-12-29
tags: kubernetes, control-plane, etcd, architecture, interview
---

You ask for three copies of an application. A node dies at 3 a.m. and, before anyone wakes, there are three copies again. Nobody sent a command to replace the lost one. So what noticed, and what acted?

The short answer is that you record what you **want** in an API, and a set of independent loops keep comparing it with what **exists** and act on the difference. Kubernetes is a database of desired state surrounded by controllers.

## Why it matters

"Walk me through what happens when you run `kubectl apply`" is a standard interview question. In operations, knowing which component does what tells you where to look when pods stay pending or nothing changes.

This builds on [container runtimes](../../DevOps/Containers/Container-Runtimes-runc-containerd-and-CRI.md). For workload objects, see [pods and workloads](Workloads-Probes-Rollouts-and-Graceful-Shutdown.md).

## The pieces involved

```mermaid
flowchart TD
    U["kubectl and other clients"] --> API["API server"]
    API <--> E["etcd"]
    S["Scheduler"] --> API
    C["Controller manager"] --> API
    CC["Cloud controller manager"] --> API
    KL["kubelet on each node"] --> API
    KP["kube-proxy on each node"] --> API
    KL --> RT["Container runtime"]
```

| Component | Job |
|---|---|
| API server | The only front door: authenticates, authorizes, validates and stores |
| etcd | A consistent key-value store holding all cluster objects |
| Scheduler | Picks a node for each pod that has none |
| Controller manager | Runs the built-in control loops |
| Cloud controller manager | Connects to the cloud provider: load balancers, nodes, routes |
| kubelet | Makes the pods assigned to its node run |
| kube-proxy | Programs the node's network rules for Services |

The first five form the **control plane**. The nodes form the **data plane**. Add-ons such as cluster DNS and a CNI network plugin are also needed.

Every component talks to the API server, not to each other. Only the API server talks to etcd.

## The API and its objects

Every object has `metadata`, a `spec` (what you want) and usually a `status` (what is observed).

A request to the API server passes through:

1. **Authentication:** who are you?
2. **Authorization:** may you do this? Usually role based access control.
3. **Admission:** plugins and webhooks may change or reject the object.
4. **Validation** against the schema.
5. Storage in etcd.

## etcd

etcd replicates data with the **Raft** consensus algorithm. A change is committed when a majority of members have it.

| Members | Majority | Failures tolerated |
|---|---|---|
| 1 | 1 | 0 |
| 3 | 2 | 1 |
| 5 | 3 | 2 |

Even numbers add cost without tolerating more failures. etcd is sensitive to slow disks and network delay. Losing its data loses the cluster's state, so back it up and test restoring.

Some distributions, including `k3s`, use other stores behind an etcd-compatible interface.

## The control loop

```mermaid
flowchart LR
    W["Watch objects"] --> Q["Work queue"]
    Q --> R["Read desired and actual state"]
    R --> A["Act to close the gap"]
    A --> S["Update status"]
    S --> W
```

This is **reconciliation**. It is **level based**: a controller looks at the current state rather than relying on having seen every event. If it restarts or misses one, the next pass still converges.

Controllers use **watches**, long-lived requests that stream changes, with a local cache, so that they do not poll.

### Concurrent writers

Each object has a `resourceVersion`. An update based on an old version is refused with a conflict, and the writer reads again and retries. This is **optimistic concurrency**: no locks, and no lost updates.

### Leader election

Several copies of the scheduler and controller manager may run, but only the leader, holding a lease, acts. API servers can all serve at once.

## From kubectl apply to a running pod

```mermaid
sequenceDiagram
    participant U as kubectl
    participant A as API server
    participant D as Deployment controller
    participant R as ReplicaSet controller
    participant S as Scheduler
    participant K as kubelet
    U->>A: apply Deployment
    D->>A: create ReplicaSet
    R->>A: create Pods, no node yet
    S->>A: bind each Pod to a node
    K->>A: watch Pods for my node
    K->>K: start containers via the runtime
    K->>A: report status
```

No component calls the next one directly. Each sees an object change and does its own part.

## When things fail

| What is down | What still works | What stops |
|---|---|---|
| API server | Running pods keep running | All changes, scheduling and controllers |
| etcd quorum | Running pods keep running | Writes, and most of the control plane |
| Scheduler | Existing pods | New pods stay `Pending` |
| Controller manager | Existing pods | No replacements, rollouts or endpoint updates |
| One kubelet | Its containers usually keep running | Status reports; the node becomes `NotReady` |
| Cluster DNS | Connections already open | New name lookups |

After a node is unreachable for a while, its pods are marked for eviction and replaced elsewhere. The default tolerance for this is about five minutes.

## Common mistakes

### Saying the API server schedules pods

It stores objects. The scheduler decides.

### Thinking a controller reacts only to events

It reconciles state, so a missed event does no lasting harm.

### Editing objects a controller owns

A pod or ReplicaSet changed by hand is overwritten or replaced.

### Assuming the control plane is needed for traffic

Existing pods keep serving, but anything that changes cannot be handled, including service discovery updates.

## Hands-on lab

Goal: watch each component do its job, using a small cluster inside one container.

You need Docker with about 1 GB of free memory. The cluster is separate from any other: you run `kubectl` inside it, and your own configuration is not used or changed. It runs privileged, so use your own machine.

```bash
LAB=$(mktemp -d)
cd "$LAB"
docker run -d --name k8s-lab --privileged --tmpfs /run --tmpfs /var/run \
  rancher/k3s:v1.33.5-k3s1 server --disable=traefik --disable=metrics-server
k() { docker exec -i k8s-lab kubectl "$@"; }
until k get nodes 2>/dev/null | grep -q ' Ready'; do sleep 3; done
k get nodes
```

`k3s` runs the control plane components in one process and stores data in SQLite by default. The behaviour you see is the same.

### Step 1: who does what

```bash
k create deployment web --image=nginx:1.27-alpine --replicas=2
k rollout status deployment/web --timeout=180s
k get events --sort-by=.metadata.creationTimestamp \
  -o custom-columns=REPORTER:.reportingComponent,REASON:.reason,OBJECT:.involvedObject.name | grep web
```

Expected: events from `deployment-controller`, `replicaset-controller`, `default-scheduler` and `kubelet`, matching the sequence diagram.

### Step 2: reconciliation

```bash
k get pods -l app=web -o name
k delete $(k get pods -l app=web -o name | head -1)
sleep 5
k get pods -l app=web -o name
```

Expected: a new pod with a different name takes the place of the deleted one.

### Step 3: without the scheduler

```bash
NODE=$(k get nodes -o jsonpath='{.items[0].metadata.name}')
k apply -f - <<EOF
apiVersion: v1
kind: Pod
metadata: {name: ignored}
spec:
  schedulerName: nobody
  containers: [{name: c, image: nginx:1.27-alpine}]
---
apiVersion: v1
kind: Pod
metadata: {name: placed}
spec:
  schedulerName: nobody
  nodeName: $NODE
  containers: [{name: c, image: nginx:1.27-alpine}]
EOF
sleep 10
k get pods ignored placed
k get events --field-selector involvedObject.name=ignored
```

Expected: `ignored` stays `Pending` with no events, because no scheduler claims it. `placed` runs, because naming the node skips scheduling entirely.

### Step 4: a write conflict

```bash
k create configmap settings --from-literal=mode=a
k get configmap settings -o yaml > old.yaml
k patch configmap settings -p '{"data":{"mode":"b"}}'
k replace -f - < old.yaml
k get configmap settings -o jsonpath='{.data.mode}{"\n"}'
```

Expected: the replace fails with "the object has been modified", and the value stays `b`.

### Step 5: it is all an API

```bash
k get --raw '/readyz?verbose' | grep -E 'etcd|readyz check'
k get pods -v=6 2>&1 | grep GET | head -3
```

The second command shows the HTTP request that `kubectl` made.

### Break it

- Cordon the node with `k cordon`, scale the deployment up and explain the new pods' state.
- Set a replica count on the ReplicaSet directly. What happens, and why?
- Restart the container with `docker restart k8s-lab` and watch which objects survive.

### Clean up

```bash
docker rm -f k8s-lab
cd /
rm -rf "$LAB"
```

## A real incident: OpenAI, December 2024

OpenAI's [post-mortem](https://status.openai.com/incidents/01JMYB483C404VMPCW726E8MET/write-up) describes an outage of several hours on 11 December 2024:

- A new telemetry service was rolled out to collect control plane metrics.
- Its configuration made every node run expensive API requests whose cost grew with cluster size.
- The API servers were overwhelmed in most large clusters. Staging was too small to show it.
- Workloads could run without the control plane, but DNS service discovery depended on it. Cached records hid the problem for a while, so the rollout continued.
- The fix needed the control plane, which was too loaded to reach.

Lessons: the API server is a shared, limited resource; test at production size; watch control plane health during rollouts; and make sure you can still reach a cluster when it is overloaded.

## Troubleshooting

| Symptom | Likely component | What to check |
|---|---|---|
| Pod `Pending` with no events | No scheduler claims it | `schedulerName` and scheduler health |
| Pod `Pending` with `FailedScheduling` | Scheduler found no node | The event message |
| Deployment changes, pods do not | Controller manager | Its logs and leader lease |
| Node `NotReady` | kubelet, runtime or network | Node conditions and kubelet logs |
| `kubectl` slow or timing out | API server or etcd | Request latency and etcd disk latency |
| Service sends to dead pods | Endpoint or kube-proxy updates | EndpointSlices |

## At scale

- Watch API request latency, errors and throttling by client.
- Controllers should use watches and caches, never list everything in a loop.
- API Priority and Fairness protects the API server from one noisy client.
- Keep etcd on fast disks, watch database size and compaction, and back it up.
- Prefer several clusters to one enormous one, to limit the blast radius.

## Interview questions

Answer each aloud before reading the outlines.

### Core

1. What are the control plane components?
2. What happens when you apply a Deployment?
3. What is reconciliation?

### Deeper

4. Why does etcd use an odd number of members?
5. What happens to running applications if the control plane fails?
6. How are concurrent updates handled?

### Senior and staff

7. How would you make a control plane highly available?
8. The API server is overloaded. How do you find the cause?

### Live

9. "New pods are stuck in `Pending` across the cluster."

## Answer outlines

### 1. Components

API server, etcd, scheduler, controller manager and, in clouds, the cloud controller manager; kubelet and kube-proxy on nodes.

### 2. Apply

Authenticate, authorize, admit, store; deployment controller makes a ReplicaSet; it makes pods; the scheduler binds; the kubelet runs; status flows back.

### 3. Reconciliation

Compare desired with actual and act, repeatedly and level based.

### 4. Odd members

A majority is needed, so an extra even member adds no tolerance.

### 5. Control plane down

Running pods continue; nothing can change, be replaced or be newly discovered.

### 6. Concurrency

`resourceVersion` and optimistic retries.

### 7. High availability

Several API servers behind a load balancer, three or five etcd members across zones, leader elected controllers, backups and tested recovery.

### 8. Overload

Break request metrics down by client, verb and resource; look for large lists, hot loops and new agents; use audit logs; throttle or remove the client and apply fairness limits.

### 9. Pending

Describe a pod. With `FailedScheduling`, read the reason: resources, taints, affinity or volumes. With no events, check the scheduler itself and its lease. Check node readiness and recent changes.

## Quick recall

- Desired state in, loops converge.
- Only the API server talks to etcd.
- Majority quorum.
- Level based.
- `resourceVersion` prevents lost updates.
- Data plane survives a control plane outage, for a while.

Review these after 1, 3, 7, 21 and 60 days:

1. Draw the components and arrows.
2. Who creates the pods of a Deployment?
3. How many failures can five etcd members tolerate?
4. What is a watch?
5. What failed at OpenAI, and why did testing miss it?

## Wrapping up and further reading

Hold on to one idea and the rest follows: every part reads and writes objects through the API, and each closes its own gap between wanted and real. Run steps 2 and 3 and you will have seen it.

Further reading:

- [Kubernetes: cluster architecture](https://kubernetes.io/docs/concepts/architecture/)
- [Kubernetes: controllers](https://kubernetes.io/docs/concepts/architecture/controller/)
- [Kubernetes: API concepts](https://kubernetes.io/docs/reference/using-api/api-concepts/)
- [etcd: FAQ on cluster size](https://etcd.io/docs/v3.5/faq/)
- [OpenAI: incident write-up](https://status.openai.com/incidents/01JMYB483C404VMPCW726E8MET/write-up)
