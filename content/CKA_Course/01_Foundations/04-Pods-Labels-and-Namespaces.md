---
title: "Pods, labels and namespaces"
date: 2027-01-01
tags: cka, kubernetes, pods, labels, namespaces, sidecar
---

Every workload task in the exam ends with a pod. Deployments, Jobs and DaemonSets are only different ways of making them. If you can read and write a pod manifest without fear, the rest is detail.

## What a pod is

A **pod** is one or more containers that are always placed together on one node. They share an IP address, so they reach each other on `localhost`, and they can share volumes.

Most pods have one container. Add a second only when it must live and die with the first, such as a log forwarder.

## The parts every object has

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: web
  namespace: shop
  labels:
    app: web
spec:
  containers:
  - name: nginx
    image: nginx:1.29
    ports:
    - containerPort: 80
```

- `apiVersion` and `kind` say what sort of object this is.
- `metadata` names it.
- `spec` is what you want.
- The cluster adds `status`, which is what it has.

`containerPort` is mostly documentation. The container listens on whatever its program opens, whether you list it or not.

## Command and arguments

Kubernetes and Docker use different words for the same two things:

| Docker | Kubernetes | Meaning |
|---|---|---|
| `ENTRYPOINT` | `command` | The program |
| `CMD` | `args` | Its arguments |

With `kubectl run`, everything after `--` becomes `args`. Add `--command` to make it `command`:

```bash
kubectl create namespace shop
kubectl -n shop run sleeper --image=busybox:1.36 --command -- sleep 3600
kubectl -n shop wait --for=condition=Ready pod/sleeper --timeout=90s
kubectl -n shop get pod sleeper -o jsonpath='{.spec.containers[0].command}{"\n"}'
```

A pod that starts and exits at once usually has a wrong command, or a program with nothing to do. `busybox` with no command is the classic example.

## Pod phases and container states

| You see | Meaning |
|---|---|
| `Pending` | Not on a node yet, or images and volumes are still being prepared |
| `ContainerCreating` | On a node; waiting for image, volume or network |
| `Running` | At least one container is running |
| `Succeeded`, shown as `Completed` | All containers finished with exit code 0 |
| `Failed`, shown as `Error` | A container finished with a non-zero code and will not restart |
| `CrashLoopBackOff` | It keeps exiting; the kubelet waits longer between restarts, up to five minutes |
| `ImagePullBackOff` | The image cannot be pulled |

`restartPolicy` decides what happens after an exit: `Always` (the default), `OnFailure` or `Never`. Deployments allow only `Always`. Jobs need one of the other two.

## Init containers and sidecars

An **init container** runs to completion before the main containers start. Use it to prepare something. A **sidecar** runs next to the main container for the pod's whole life.

Kubernetes writes a sidecar as an init container with `restartPolicy: Always`. That looks odd but gives useful behaviour: it starts before the application, does not block it, and is stopped after it.

```bash
kubectl -n shop apply -f - <<'EOF'
apiVersion: v1
kind: Pod
metadata:
  name: logger
spec:
  initContainers:
  - name: prepare
    image: busybox:1.36
    command: [sh, -c, "echo started > /logs/app.log"]
    volumeMounts:
    - {name: logs, mountPath: /logs}
  - name: forwarder
    image: busybox:1.36
    restartPolicy: Always
    command: [sh, -c, "tail -n+1 -F /logs/app.log"]
    volumeMounts:
    - {name: logs, mountPath: /logs}
  containers:
  - name: app
    image: busybox:1.36
    command: [sh, -c, "while true; do date >> /logs/app.log; sleep 2; done"]
    volumeMounts:
    - {name: logs, mountPath: /logs}
  volumes:
  - name: logs
    emptyDir: {}
EOF
kubectl -n shop wait --for=condition=Ready pod/logger --timeout=90s
sleep 5
kubectl -n shop logs logger -c forwarder --tail=3
kubectl -n shop get pod logger
```

`READY` shows `2/2`: the app and the sidecar. The finished `prepare` container is not counted. `emptyDir` is an empty folder that lasts as long as the pod.

"Add a sidecar that streams this log file to standard output" is a classic practice task. The pattern is always the same: a shared `emptyDir`, mounted in both containers, and a `tail -F`.

## Labels and selectors

**Labels** are key and value pairs on objects. **Selectors** find objects by label. This is the glue of Kubernetes: a Service finds its pods by label, a Deployment knows its pods by label, a NetworkPolicy applies by label.

```bash
kubectl -n shop run a --image=nginx:1.29 --labels=app=web,env=dev
kubectl -n shop run b --image=nginx:1.29 --labels=app=web,env=prod
kubectl -n shop get pods -l app=web --show-labels
kubectl -n shop get pods -l 'env in (dev,test)'
kubectl -n shop get pods -l 'app=web,env!=prod'
kubectl -n shop label pod a env=test --overwrite
kubectl -n shop label pod b env-
kubectl -n shop get pods -L env
```

A trailing minus removes a label. **Annotations** look similar but cannot be selected on; they carry notes for tools and people.

When a Service has no endpoints or a policy has no effect, compare the selector with the real labels first. A single wrong letter explains a large share of failures.

## Namespaces

A **namespace** is a folder for objects. Names must be unique inside one, not across them. RBAC, quotas and policies are applied per namespace.

Nodes, PersistentVolumes, StorageClasses, ClusterRoles and namespaces themselves are not inside any namespace.

```sh
kubectl config set-context --current --namespace=shop
```

That sets your default. It saves typing but is easy to forget, and the exam has many namespaces, so many people prefer to write `-n` every time.

A namespace is a boundary for names, not for network traffic. Pods in different namespaces can talk freely until a [network policy](../03_Services_and_Networking/06-Network-Policies.md) says otherwise.

## Looking inside a pod

```bash
kubectl -n shop wait --for=condition=Ready pod/a --timeout=90s
kubectl -n shop exec a -- nginx -v
kubectl -n shop exec logger -c app -- ls /logs
kubectl -n shop logs sleeper
kubectl -n shop describe pod a | tail -8
kubectl -n shop cp a:etc/nginx/nginx.conf /tmp/nginx.conf
```

Some images have no shell. **Ephemeral containers** solve that by adding a temporary container to a running pod:

```sh
kubectl -n shop debug -it a --image=busybox:1.36 --target=a -- sh
```

`--target` lets you see the other container's processes.

## What you can change on a running pod

Very little: the image, a few deadlines, added tolerations, and CPU and memory through the [resize subresource](../02_Workloads_and_Scheduling/04-Autoscaling-Workloads.md). For anything else, save the YAML, edit it, and use `kubectl replace --force -f`.

A bare pod is not rescued if its node dies. In real life use a Deployment. In the exam, create exactly what the task asks for.

## Common mistakes

| Mistake | Result |
|---|---|
| Indenting `volumeMounts` under the pod instead of the container | Rejected as an unknown field |
| Leaving out `restartPolicy: Always` on a sidecar | It is an ordinary init container that never ends, so the app never starts |
| Forgetting `-c` in a multi-container pod | You read the wrong container's logs |
| Using `args` when you meant to replace the program | The image's own entrypoint still runs |

## Clean up

```bash
kubectl delete namespace shop --timeout=120s
rm -f /tmp/nginx.conf
```

## Check yourself

1. How is a native sidecar written in YAML?
2. What do two containers in a pod share?
3. How do you remove the label `env` from a pod?
4. Where do you look when a pod is in `CrashLoopBackOff`?

Answers: as an init container with `restartPolicy: Always`; the IP address and any shared volumes; `kubectl label pod NAME env-`; `kubectl logs`, then the exit code in `kubectl describe`.

Next: [deployments, rollouts and rollbacks](../02_Workloads_and_Scheduling/01-Deployments-Rollouts-and-Rollbacks.md).

## Further reading

- [Pods](https://kubernetes.io/docs/concepts/workloads/pods/)
- [Sidecar containers](https://kubernetes.io/docs/concepts/workloads/pods/sidecar-containers/)
- [Labels and selectors](https://kubernetes.io/docs/concepts/overview/working-with-objects/labels/)
- [Debug running pods](https://kubernetes.io/docs/tasks/debug/debug-application/debug-running-pod/)
