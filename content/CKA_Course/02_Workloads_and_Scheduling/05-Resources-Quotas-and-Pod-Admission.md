---
title: "Resources, quotas and pod admission"
date: 2027-01-01
tags: cka, kubernetes, resources, limits, quota, limitrange, pod-security
---

A pod is refused, killed or left waiting, and the reason is a number: too much memory, no CPU request, a full quota. This lesson is about those numbers, and about the checks the API server makes before it accepts a pod.

Exam domain: Workloads and Scheduling, 15%. Competency: configure pod admission and scheduling.

## Requests and limits

| | Request | Limit |
|---|---|---|
| Meaning | Reserved for the pod | The most it may use |
| Used by | The scheduler, to find room | The kernel, to enforce |
| Too much CPU | | Slowed down |
| Too much memory | | Killed: `OOMKilled`, exit code 137 |

Units: `500m` is half a CPU. `128Mi` is 128 x 1024 x 1024 bytes; `128M` is slightly less. A lone `m` on memory means thousandths of a byte and is always a typing error.

If you set a limit and no request, the request becomes equal to the limit.

The scheduler counts requests, never real use. A node can be idle and still full.

```bash
kubectl create namespace res
kubectl describe node cka-worker | sed -n '/Allocatable:/,/System Info:/p'
kubectl describe node cka-worker | sed -n '/Allocated resources:/,/Events:/p'
```

`Allocatable` minus the requests already placed is what remains. A favourite kind of task asks you to divide a node's remaining resources fairly between the pods of a deployment. Do the sum from these two blocks, leave a margin, and scale the deployment to 0 first so that old pods do not hold the space.

### Quality of service

| Class | When | Evicted |
|---|---|---|
| `Guaranteed` | Every container has CPU and memory limits equal to requests | Last |
| `Burstable` | Something is set, but not that | In between |
| `BestEffort` | Nothing is set | First |

### Watch an out-of-memory kill

```bash
kubectl -n res apply -f - <<'EOF'
apiVersion: v1
kind: Pod
metadata: {name: hungry}
spec:
  restartPolicy: Never
  containers:
  - name: app
    image: busybox:1.36
    command: [sh, -c, "tail /dev/zero"]
    resources:
      requests: {memory: 32Mi}
      limits: {memory: 32Mi}
EOF
sleep 15
kubectl -n res get pod hungry -o jsonpath='{.status.containerStatuses[0].state.terminated.reason} {.status.containerStatuses[0].state.terminated.exitCode}{"\n"}'
```

It prints `OOMKilled 137`.

## Defaults and ceilings for a namespace

A **LimitRange** acts on each container or pod: defaults, minimums and maximums. A **ResourceQuota** acts on the namespace total.

```bash
kubectl -n res apply -f - <<'EOF'
apiVersion: v1
kind: LimitRange
metadata: {name: defaults}
spec:
  limits:
  - type: Container
    defaultRequest: {cpu: 50m, memory: 32Mi}
    default: {cpu: 200m, memory: 128Mi}
    max: {cpu: 500m, memory: 256Mi}
---
apiVersion: v1
kind: ResourceQuota
metadata: {name: team}
spec:
  hard:
    pods: "4"
    requests.cpu: 200m
    requests.memory: 256Mi
    limits.cpu: "1"
    limits.memory: 512Mi
EOF
kubectl -n res delete pod hungry
kubectl -n res run plain --image=nginx:1.29
kubectl -n res get pod plain -o jsonpath='{.spec.containers[0].resources}{"\n"}'
kubectl -n res describe quota team
```

The pod asked for nothing and got the LimitRange's defaults.

Once a quota covers CPU or memory, every new pod **must** state those values. Without a LimitRange to fill them in, pods are refused with `must specify limits.cpu`.

### Where quota errors hide

```bash
kubectl -n res create deployment many --image=nginx:1.29 --replicas=6
sleep 5
kubectl -n res get deployment many
kubectl -n res get pods
kubectl -n res describe replicaset -l app=many | tail -4
```

The deployment was created without complaint, yet only some pods exist. The refusal is an event on the **ReplicaSet**, not on the Deployment or a pod. When a deployment has too few pods and none of them is broken, describe the ReplicaSet.

A LimitRange or quota affects only new pods. Existing ones carry on.

## Pod Security admission

The API server can refuse unsafe pods for a whole namespace, using labels. There are three levels:

| Level | Allows |
|---|---|
| `privileged` | Everything |
| `baseline` | Ordinary pods; blocks host access and privileged containers |
| `restricted` | Hardened pods only |

And three modes: `enforce` refuses, `warn` shows a message and `audit` writes to the audit log.

```bash
kubectl create namespace safe
kubectl label namespace safe pod-security.kubernetes.io/enforce=restricted
kubectl -n safe run bad --image=nginx:1.29 || true
kubectl -n safe apply -f - <<'EOF'
apiVersion: v1
kind: Pod
metadata: {name: good}
spec:
  securityContext:
    runAsNonRoot: true
    runAsUser: 1000
    seccompProfile: {type: RuntimeDefault}
  containers:
  - name: app
    image: busybox:1.36
    command: [sleep, "3600"]
    securityContext:
      allowPrivilegeEscalation: false
      capabilities: {drop: [ALL]}
EOF
kubectl -n safe wait --for=condition=Ready pod/good --timeout=60s
```

The error lists exactly which fields are missing. Fix them one by one from the message.

`securityContext` exists at two levels. The pod level sets things like `runAsUser` and `fsGroup` for all containers; the container level sets `capabilities`, `privileged` and `readOnlyRootFilesystem`, and wins where both apply.

## Admission controllers

Admission runs after authorisation and before storage. **Mutating** steps may change the object, such as the LimitRange filling in defaults. **Validating** steps may refuse it, such as a quota.

The built-in set is chosen with an API server flag:

```bash
docker exec cka-control-plane grep admission /etc/kubernetes/manifests/kube-apiserver.yaml
```

Add to the comma-separated list in that file to turn one on. Clusters can also have webhooks and admission policies. If every create fails with an error that names a webhook, list them:

```bash
kubectl get validatingwebhookconfigurations,mutatingwebhookconfigurations,validatingadmissionpolicies
```

## Common mistakes

| Mistake | Result |
|---|---|
| `memory: 128m` | A tiny fraction of a byte; the container cannot start |
| Looking for quota errors on the Deployment | They are on the ReplicaSet |
| Memory limit below what the app needs at start | `OOMKilled` in a loop |
| Expecting a LimitRange to change running pods | It applies only when pods are created |

## Clean up

```bash
kubectl delete namespace res safe --timeout=120s
```

## Exam-style practice

1. In a new namespace `team-a`, allow at most 5 pods and 1 CPU of requests. Make containers without values request 100m CPU. Prove it with a pod.

One solution:

```bash
kubectl create namespace team-a
kubectl -n team-a create quota limits --hard=pods=5,requests.cpu=1
kubectl -n team-a apply -f - <<'EOF'
apiVersion: v1
kind: LimitRange
metadata: {name: defaults}
spec:
  limits:
  - type: Container
    defaultRequest: {cpu: 100m}
EOF
kubectl -n team-a run proof --image=nginx:1.29
kubectl -n team-a describe quota limits
kubectl delete namespace team-a --timeout=120s
```

## Check yourself

1. Which exit code means killed for memory?
2. A deployment wants 6 pods, has 3, and none is failing. Where do you look?
3. Which label makes a namespace refuse privileged pods?

Answers: 137; the ReplicaSet's events; `pod-security.kubernetes.io/enforce=baseline` or `restricted`.

Next: [scheduling pods onto nodes](06-Scheduling-Pods-onto-Nodes.md).

## Further reading

- [Managing resources for containers](https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/)
- [Resource quotas](https://kubernetes.io/docs/concepts/policy/resource-quotas/) and [limit ranges](https://kubernetes.io/docs/concepts/policy/limit-range/)
- [Pod Security admission](https://kubernetes.io/docs/concepts/security/pod-security-admission/)
- [Admission control](https://kubernetes.io/docs/reference/access-authn-authz/admission-controllers/)
