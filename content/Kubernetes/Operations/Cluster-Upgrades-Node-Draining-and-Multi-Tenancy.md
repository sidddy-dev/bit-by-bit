---
title: "Cluster upgrades, node draining and multi-tenancy"
date: 2026-12-29
tags: kubernetes, upgrades, multi-tenancy, operations, interview
---

A cluster must be upgraded several times a year. One upgrade hangs for hours on a single node. Another finishes cleanly and then nothing can talk to anything. How do you upgrade without gambling?

The short answer: upgrade one minor version at a time, control plane first, after checking what the new version removes. Replace nodes by draining them, protect applications with disruption budgets, and test on a cluster that resembles production.

## Why it matters

Upgrades are routine platform work with a large blast radius. Senior interviews also ask how to share clusters between teams, which is the other half of this article.

This builds on [scheduling](../Scheduling/Scheduling-Requests-Affinity-Taints-and-Priority.md) and [graceful shutdown](../Fundamentals/Workloads-Probes-Rollouts-and-Graceful-Shutdown.md).

## Version rules

The project supports the three most recent minor versions. How far components may differ:

| Component | Compared with the API server |
|---|---|
| API servers in a highly available cluster | Within one minor version of each other |
| Controller manager, scheduler | Same, or one older |
| kubelet and kube-proxy | Never newer; up to three older |
| kubectl | One older or newer |

Managed services add their own rules and support windows. Plan as if the control plane cannot be downgraded.

## The upgrade, step by step

```mermaid
flowchart LR
    A["Read release notes"] --> B["Find removed APIs and changes"]
    B --> C["Upgrade a test cluster"]
    C --> D["Back up"]
    D --> E["Control plane"]
    E --> F["Add-ons"]
    F --> G["Nodes, in small batches"]
    G --> H["Verify"]
```

1. **Removed APIs:** manifests and controllers using them will fail. The API server's `apiserver_requested_deprecated_apis` metric and audit logs show who still calls them.
2. **Behaviour changes:** labels, defaults, feature gates.
3. **Add-ons:** network plugin, DNS, ingress, storage drivers and webhooks each have supported versions.
4. **Nodes:** prefer creating new nodes and draining old ones over changing nodes in place.
5. **Verify** with your own service indicators, not only `kubectl get nodes`.

A large cluster you cannot roll back is a good reason to have **more than one** cluster and upgrade them in turn.

### A real example

Reddit had an outage of over five hours during a Kubernetes upgrade: node metadata changed between versions, which brought down workload networking ([summary and link](https://github.com/danluu/post-mortems)). The lesson: something that depends on a label or default may be invisible in release note skimming and in a test cluster that differs from production.

## Draining a node

- **Cordon:** no new pods are scheduled there.
- **Drain:** cordon, then evict pods.

Eviction respects **PodDisruptionBudgets**, which say how many pods must stay available. It does not protect against a node crashing. A budget that allows zero disruptions blocks the drain.

DaemonSet pods are left in place, and data in `emptyDir` is lost when a pod is removed.

## Multi-tenancy

A **namespace** scopes names and policies. By itself it isolates very little.

| Need | Tool |
|---|---|
| Who may do what | RBAC |
| Fair share of resources | ResourceQuota, LimitRange, priority classes |
| Network separation | NetworkPolicy |
| Safe pods | Pod Security Standards, admission |
| Separate machines | Taints, node pools, sandboxed runtimes |

| Model | Isolation | Cost and effort |
|---|---|---|
| Namespace per team | Shared kernel and control plane | Lowest |
| Virtual cluster per tenant | Own API, shared nodes | Medium |
| Cluster per tenant | Strong | Highest |

Trusted internal teams usually share a cluster with namespaces. For hostile or unknown tenants, use separate nodes or clusters.

## Hands-on lab

Goal: watch a disruption budget block a drain, then see what a namespace does and does not isolate.

You need Docker and about 4 GB of memory. The lab runs a two-node [k3s](https://k3s.io) cluster in privileged containers, so it never touches any cluster you have configured.

```bash
docker network create k8s-lab-net >/dev/null
image=rancher/k3s:v1.33.5-k3s1
docker run -d --name k8s-lab --network k8s-lab-net --privileged --tmpfs /run --tmpfs /var/run -e K3S_TOKEN=labtoken $image server --disable=traefik --disable=metrics-server >/dev/null
docker run -d --name k8s-lab-worker --hostname worker --network k8s-lab-net --privileged --tmpfs /run --tmpfs /var/run -e K3S_TOKEN=labtoken -e K3S_URL=https://k8s-lab:6443 $image agent >/dev/null

k() { docker exec -i k8s-lab kubectl "$@"; }

until [ "$(k get nodes 2>/dev/null | grep -c ' Ready')" = 2 ]; do sleep 3; done
until k get serviceaccount default >/dev/null 2>&1; do sleep 2; done
server=$(k get nodes -l node-role.kubernetes.io/control-plane -o jsonpath='{.items[0].metadata.name}')

k cordon "$server"
k create deployment web --image=nginx:1.27-alpine --replicas=2
k rollout status deploy/web --timeout=180s
k uncordon "$server"
k expose deployment web --port=80
k create poddisruptionbudget web --selector=app=web --min-available=2

echo "--- drain with no spare pod"
k get pdb web
k drain worker --ignore-daemonsets --delete-emptydir-data --timeout=20s

echo "--- add a spare and drain again"
k scale deployment web --replicas=3
k rollout status deploy/web --timeout=120s
k drain worker --ignore-daemonsets --delete-emptydir-data --timeout=180s
k get pods -l app=web -o wide
k uncordon worker

echo "--- a quota for a tenant"
k create namespace team-a
k -n team-a create quota limits --hard=pods=3,requests.cpu=500m
k apply -f - <<'EOF'
apiVersion: v1
kind: LimitRange
metadata:
  name: defaults
  namespace: team-a
spec:
  limits:
    - type: Container
      defaultRequest:
        cpu: 100m
      default:
        cpu: 200m
EOF
k -n team-a create deployment greedy --image=busybox:1.36 --replicas=10 -- sleep 3600
sleep 20
k -n team-a get deploy greedy
k -n team-a get quota limits
k -n team-a get events --field-selector reason=FailedCreate | tail -1 | cut -c1-200

echo "--- but the network is still shared"
pod=$(k -n team-a get pod -o name | head -1)
k -n team-a wait --for=condition=Ready "$pod" --timeout=120s
k -n team-a exec "$pod" -- wget -qO- -T 3 http://web.default.svc | grep title
```

Expected: the first drain reports that evicting the pod would violate its disruption budget, and times out. With a third pod the drain succeeds, and all `web` pods end up on the server node. The tenant gets 3 of 10 pods and an `exceeded quota` event. A pod in `team-a` can still fetch the page from `default`.

### Break it

- Set `--min-available` equal to the replica count after scaling and drain again.
- Kill the worker with `docker kill k8s-lab-worker` and note that the budget does not help.
- Add a NetworkPolicy to `default` that refuses traffic from `team-a`.

### Clean up

```bash
docker rm -f -v k8s-lab k8s-lab-worker
docker network rm k8s-lab-net
```

## Troubleshooting

| Symptom | Likely cause | Check |
|---|---|---|
| Drain never finishes | Budget allows no disruption, or pods are unhealthy | `kubectl get pdb -A` |
| Pods `Pending` after drain | No room, affinity or volume in another zone | Pod events |
| Deploys fail after upgrade | Removed API or a webhook | Error message, webhook logs |
| DNS or network failures | Plugin not compatible | Network and DNS pod logs |
| Node will not join | Version skew or configuration | kubelet logs |

## Production notes

- Automate upgrades and do them often; small jumps are easier.
- Write down abort criteria before you start.
- Upgrade one cluster or region at a time.
- Review budgets that can never be satisfied, such as one replica with `minAvailable: 1`.
- Keep spare capacity for the batch being drained.

## Interview questions

### Basic

1. Cordon or drain?
2. What is a PodDisruptionBudget?

### Intermediate

3. In what order do you upgrade?
4. What isolation does a namespace give?

### Senior and staff

5. Plan an upgrade of 50 clusters.
6. One cluster for everyone, or many?

### Scenario

7. A drain has been stuck for an hour. What do you do?

## Answer outlines

### 1. Cordon and drain

Cordon stops new scheduling; drain also evicts.

### 2. Budget

A limit on voluntary disruptions, honoured by eviction.

### 3. Order

Check compatibility, control plane, add-ons, then nodes, one minor version at a time.

### 4. Namespace

Scope for names, RBAC and quota; no network or kernel isolation without further controls.

### 5. Fifty clusters

Inventory and remove deprecated use, automate, upgrade in waves from least to most critical, gate each wave on health, soak, and keep a way to shift traffic.

### 6. One or many

Trade blast radius and isolation against overhead and utilisation; consider trust, compliance and upgrade risk.

### 7. Stuck drain

Find the blocking pod and budget, see whether the other replicas are unhealthy and why, add capacity or fix them. Delete a pod by force only with the owner's agreement and an understanding of the data risk.

## Quick recall

- One minor version at a time.
- Control plane, then nodes.
- Budgets cover evictions, not crashes.
- Namespace is not isolation.
- Know what was removed.

Review these after 1, 3, 7, 21 and 60 days:

1. How old may a kubelet be?
2. Why can a drain hang?
3. What does a ResourceQuota limit?
4. Three controls a shared cluster needs?
5. Why prefer new nodes over in-place upgrades?

## Wrapping up and further reading

Treat an upgrade like any risky change: know what differs, try it somewhere safe, go in steps and decide in advance when to stop.

Further reading:

- [Kubernetes: version skew policy](https://kubernetes.io/releases/version-skew-policy/)
- [Kubernetes: safely drain a node](https://kubernetes.io/docs/tasks/administer-cluster/safely-drain-node/)
- [Kubernetes: multi-tenancy](https://kubernetes.io/docs/concepts/security/multi-tenancy/)
- [Kubernetes: deprecated API migration guide](https://kubernetes.io/docs/reference/using-api/deprecation-guide/)
