---
title: "A method for troubleshooting, and broken applications"
date: 2027-01-01
tags: cka, kubernetes, troubleshooting, pods, debugging
---

Troubleshooting is 30% of the CKA, the largest part. People lose these marks not because the faults are hard, but because they try fixes at random. This module gives you an order to work in, and this lesson applies it to applications.

## The method

```mermaid
flowchart TB
    A["Can kubectl reach the cluster?"] -->|no| CP["Control plane or kubeconfig"]
    A -->|yes| B["Are all nodes Ready?"]
    B -->|no| N["Node and kubelet"]
    B -->|yes| C["Are the kube-system pods healthy?"]
    C -->|no| CP
    C -->|yes| D["Is the pod running and ready?"]
    D -->|no| P["Application: events, then logs"]
    D -->|yes| S["Service, DNS, network policy"]
```

Four habits:

1. **Look before you touch.** Read the state, the events and the logs, in that order.
2. **Change one thing**, then check.
3. **Follow the message.** Kubernetes usually tells you the reason. The skill is knowing where it is written.
4. **Prove the repair** the way the user would notice it.

The first three commands of almost any investigation:

```sh
kubectl get nodes
kubectl get pods -A | grep -vE 'Running|Completed'
kubectl get events -A --sort-by=.lastTimestamp | tail -20
```

## Where the reason is written

| Status | Look at | Command |
|---|---|---|
| `Pending` | Events | `kubectl describe pod` |
| `ContainerCreating`, `ImagePullBackOff`, `CreateContainerConfigError` | Events | `kubectl describe pod` |
| `CrashLoopBackOff`, `Error` | Logs of the run that crashed | `kubectl logs POD`, see below |
| `Running` but `0/1` | Events, about the readiness probe | `kubectl describe pod` |
| `Running` and `1/1`, but wrong | Logs, then a test from inside | `kubectl logs`, `kubectl exec` |
| Fewer pods than wanted | ReplicaSet events | `kubectl describe replicaset` |

Whether you need `--previous` depends on the moment you look:

- The container is waiting for its next restart: plain `kubectl logs POD` shows the run that crashed. `--previous` often answers `unable to retrieve container logs`, because the run before that has been deleted.
- The container has restarted and is running again: plain `kubectl logs POD` shows the new run, so use `--previous` for the crash.

If one of them shows nothing useful, try the other.

Before a container starts, the story is in **events**. After it starts, the story is in **logs**.

## Exit codes

| Code | Usually means |
|---|---|
| 0 | Finished normally. In a Deployment that is still a loop, because it is restarted |
| 1 or 2 | The application reported an error; read the logs |
| 126 | The command is not executable |
| 127 | The command was not found |
| 137 | Killed by signal 9: out of memory, or did not stop in time |
| 139 | The program crashed (segmentation fault) |
| 143 | Stopped politely by signal 15 |

See them under `Last State` in `kubectl describe pod`.

## Lab: six broken applications

Create them all, then try to find each fault **before** reading the answers. Allow yourself 20 minutes.

```bash
kubectl create namespace broken
kubectl -n broken apply -f - <<'EOF'
apiVersion: v1
kind: Pod
metadata: {name: one}
spec:
  containers: [{name: app, image: "nginx:1.299"}]
---
apiVersion: v1
kind: Pod
metadata: {name: two}
spec:
  containers: [{name: app, image: "busybox:1.36", command: ["slep", "3600"]}]
---
apiVersion: v1
kind: Pod
metadata: {name: three}
spec:
  containers:
  - name: app
    image: nginx:1.29
    env:
    - name: MODE
      valueFrom: {configMapKeyRef: {name: settings, key: mode}}
---
apiVersion: v1
kind: Pod
metadata: {name: four}
spec:
  containers:
  - name: app
    image: nginx:1.29
    readinessProbe: {httpGet: {path: /, port: 8080}, periodSeconds: 3}
---
apiVersion: v1
kind: Pod
metadata: {name: five}
spec:
  nodeSelector: {disk: nvme}
  containers: [{name: app, image: "nginx:1.29"}]
---
apiVersion: v1
kind: Pod
metadata: {name: six}
spec:
  containers:
  - name: app
    image: busybox:1.36
    command: [sh, -c, "echo 'starting'; echo 'cannot read /config/app.yaml' >&2; exit 1"]
EOF
sleep 40
kubectl -n broken get pods
```

Now investigate:

```bash
for p in one two three four five; do echo "== $p"; kubectl -n broken describe pod $p | sed -n '/^Events:/,$p' | grep -E 'Warning' | tail -1 | cut -c1-220; done
echo "== six"; kubectl -n broken logs six
kubectl -n broken get pod six -o jsonpath='{.status.containerStatuses[0].lastState.terminated.exitCode}{"\n"}'
```

| Pod | Status | Fault | Repair |
|---|---|---|---|
| one | `ImagePullBackOff` | The tag does not exist | `kubectl set image pod/one app=nginx:1.29` |
| two | `CrashLoopBackOff` or `RunContainerError` | `slep` is a typing error, so no program is found | Recreate the pod with `sleep` |
| three | `CreateContainerConfigError` | ConfigMap `settings` is missing | Create it with key `mode` |
| four | `Running`, `0/1` | The probe uses 8080 but nginx listens on 80 | Recreate the pod with port 80 |
| five | `Pending` | No node has the label `disk=nvme` | Label a node, or change the selector |
| six | `Error` or `CrashLoopBackOff` | The application needs a file it does not have | Mount the missing configuration |

Repair three of them without recreating anything:

```bash
kubectl -n broken set image pod/one app=nginx:1.29
kubectl -n broken create configmap settings --from-literal=mode=test
kubectl label node cka-worker disk=nvme
kubectl -n broken wait --for=condition=Ready pod/one pod/three pod/five --timeout=120s
```

For pods `two` and `four`, export, edit and replace:

```sh
kubectl -n broken get pod four -o yaml > four.yaml
vi four.yaml
kubectl replace --force -f four.yaml
```

Clean up:

```bash
kubectl delete namespace broken --timeout=120s
kubectl label node cka-worker disk-
```

## Image pull failures in detail

| The event contains | Cause |
|---|---|
| `not found` or `manifest unknown` | Wrong name or tag |
| `unauthorized`, `authentication required` | Private registry; add `imagePullSecrets` |
| `no such host` | The node cannot resolve the registry's name |
| `i/o timeout` | The node cannot reach the registry |
| `toomanyrequests` | The registry's rate limit |
| `ErrImageNeverPull` | `imagePullPolicy: Never`, and the image is not on the node |

For a private registry, create the Secret in the **same namespace** and refer to it:

```sh
kubectl create secret docker-registry regcred --docker-server=registry.example.com --docker-username=USER --docker-password=PASSWORD
kubectl patch serviceaccount default -p '{"imagePullSecrets":[{"name":"regcred"}]}'
```

The second command gives it to every new pod that uses that ServiceAccount.

## Debugging without a shell in the image

```sh
kubectl debug -it POD --image=busybox:1.36 --target=CONTAINER -- sh
kubectl debug POD --copy-to=POD-debug --container=CONTAINER -it -- sh
```

The first joins a running pod. The second makes a copy with a different command, which helps when the original crashes before you can enter it.

## Multi-part applications

For a web tier, an API and a database, start from the user and walk along the chain: Service, endpoints, pod, then that pod's settings for the next step. Typical faults are a wrong Service name in a variable, a wrong port, a wrong password in a Secret, or a selector that matches nothing. Check each link with one test before you move on.

## Check yourself

1. A pod restarts every minute. Which command shows why?
2. A container stops with exit code 0, yet its status is `CrashLoopBackOff`. How?
3. When do you read events, and when logs?

Answers: `kubectl logs POD`, or `--previous` if it is running again at that moment; the program finished, and the Deployment restarts it, so its command must stay running; events before the container starts, logs after.

Next: [nodes and the kubelet](02-Nodes-and-the-kubelet.md).

## Further reading

- [Debug pods](https://kubernetes.io/docs/tasks/debug/debug-application/debug-pods/)
- [Determine the reason for pod failure](https://kubernetes.io/docs/tasks/debug/debug-application/determine-reason-pod-failure/)
- [Pull an image from a private registry](https://kubernetes.io/docs/tasks/configure-pod-container/pull-image-private-registry/)
- [Kubernetes troubleshooting playbook](../../Kubernetes/Troubleshooting/Troubleshooting-Playbook.md) in this notebook
