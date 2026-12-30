---
title: "A Kubernetes troubleshooting playbook"
date: 2026-12-29
tags: kubernetes, troubleshooting, debugging, interview
---

"The application is down." The pods might be crashing, never scheduled, running but not receiving traffic or unable to reach something else. Guessing wastes minutes. Where do you look first?

The short answer: find **how far the request or the pod got**, then read what Kubernetes already recorded about that step: status, events, logs, endpoints and node conditions.

## Why it matters

Debugging is a favourite live interview round. The interviewer watches your order of thinking more than your memory of commands.

This builds on [pod lifecycle](../Fundamentals/Workloads-Probes-Rollouts-and-Graceful-Shutdown.md), [services and DNS](../Networking/Services-DNS-kube-proxy-and-Network-Policy.md) and [scheduling](../Scheduling/Scheduling-Requests-Affinity-Taints-and-Priority.md).

## First, limit the damage

Ask what changed and who is affected. If a release just went out, roll it back first and investigate after. Collect evidence before deleting pods, because their state goes with them.

## Follow the pod's life

```mermaid
flowchart TD
    A{"Pod created?"} -->|No| B["Read the ReplicaSet events"]
    A -->|Yes| C{"Scheduled to a node?"}
    C -->|No| D["Pending: scheduler events"]
    C -->|Yes| E{"Container started?"}
    E -->|No| F["Image, config or volume"]
    E -->|Yes| G{"Stays up?"}
    G -->|No| H["Logs and exit code"]
    G -->|Yes| I{"Ready?"}
    I -->|No| J["Readiness probe"]
    I -->|Yes| K["Service, endpoints, DNS, policy"]
```

### The five commands

```bash
kubectl get pods -o wide
kubectl describe pod NAME
kubectl logs NAME --previous
kubectl get events --sort-by=.lastTimestamp
kubectl get endpointslices -l kubernetes.io/service-name=SERVICE
```

Events are kept only for a limited time, one hour by default.

`logs --previous` shows the run before the current one, which is what you want once a new container has started. It can fail if that older container has already been removed; then plain `logs` shows the latest run.

## Symptom table

| Symptom | Usual causes | Look at |
|---|---|---|
| `Pending` | No room, taints, selector, unbound volume | Events in `describe` |
| `ImagePullBackOff` | Wrong name or tag, no credentials, registry down | Events |
| `CreateContainerConfigError` | Missing ConfigMap, Secret or key | Events |
| `ContainerCreating` for long | Volume or network plugin | Events, node logs |
| `CrashLoopBackOff` | Application exits | Previous logs, exit code |
| `OOMKilled`, exit 137 | Over the memory limit | Last state, memory graph |
| Running, not Ready | Readiness probe fails | Events, probe settings |
| `Evicted` | Node short of memory or disk | Node conditions |
| Ready but unreachable | Selector, port, policy, DNS | Endpoints first |

Exit code 137 means killed by `SIGKILL`; check the reason before assuming memory.

## CrashLoopBackOff

The container starts, exits and is restarted, with a delay that doubles up to five minutes.

1. In `kubectl describe pod`, read `Last State`, `Reason` and `Exit Code`.
2. Read the logs of the run that died.
3. Decode the exit code: `1` or another small number is usually the application; `126` or `127` means the command cannot run or is not found; `137` is `SIGKILL`, often out of memory; `139` is a segmentation fault; `143` is `SIGTERM`.
4. Check whether a liveness probe is killing a slow starter; a `startupProbe` helps.
5. Run the same image with a shell as its command and inspect configuration and dependencies.

## Networking, from inside out

1. Does the Service have endpoints? If not: selector or readiness.
2. Can you reach a **pod IP** and port directly?
3. Can you reach the **Service IP**?
4. Does the **name** resolve?
5. Does a NetworkPolicy block it, in either direction?
6. Only then look at Ingress and load balancer.

For images without a shell, attach a temporary debugging container with `kubectl debug`.

## Node problems

`kubectl describe node` shows conditions (`Ready`, `MemoryPressure`, `DiskPressure`, `PIDPressure`), allocated requests and recent events. `NotReady` usually means the kubelet stopped reporting: check the kubelet, container runtime, disk and network on the machine.

If many unrelated pods fail at once, suspect a shared cause: a node, DNS, the network plugin, an admission webhook or a cloud service.

## Hands-on lab

Goal: break five things on purpose and recognise each from the evidence.

You need Docker and about 2 GB of memory. The lab runs a one-node [k3s](https://k3s.io) cluster in a privileged container, so it never touches any cluster you have configured. Try to name each fault before reading the diagnosis output.

```bash
docker run -d --name k8s-lab --privileged --tmpfs /run --tmpfs /var/run rancher/k3s:v1.33.5-k3s1 server --disable=traefik --disable=metrics-server >/dev/null

k() { docker exec -i k8s-lab kubectl "$@"; }

until k get nodes 2>/dev/null | grep -q ' Ready'; do sleep 3; done
until k get serviceaccount default >/dev/null 2>&1; do sleep 2; done

k run crash --image=busybox:1.36 -- sh -c 'echo "cannot reach database"; exit 3'
k run typo --image=busybox:9.99-nope -- sleep 60
k run huge --image=busybox:1.36 --overrides='{"spec":{"containers":[{"name":"huge","image":"busybox:1.36","command":["sleep","60"],"resources":{"requests":{"memory":"900Gi"}}}]}}'
k run hungry --image=busybox:1.36 --restart=Never --overrides='{"spec":{"containers":[{"name":"hungry","image":"busybox:1.36","command":["sh","-c","tail /dev/zero"],"resources":{"limits":{"memory":"30Mi"}}}]}}'
k run web --image=nginx:1.27-alpine --labels=app=web
k create service clusterip web --tcp=80:80
k patch service web -p '{"spec":{"selector":{"app":"wbe"}}}'
k wait --for=condition=Ready pod/web --timeout=180s
sleep 40

echo "--- overview"
k get pods

why() { k get events --field-selector involvedObject.name="$1" -o custom-columns=REASON:.reason,MESSAGE:.message --no-headers | grep -E "$2" | tail -1 | cut -c1-150; }

echo "--- crash: logs and exit code"
k logs crash
k get pod crash -o jsonpath='exit code {.status.containerStatuses[0].lastState.terminated.exitCode}{"\n"}'
echo "--- typo: events"
why typo 'Failed to pull'
echo "--- huge: events"
why huge 'FailedScheduling'
echo "--- hungry: last state"
k get pod hungry -o jsonpath='{.status.containerStatuses[0].state.terminated.reason} {.status.containerStatuses[0].state.terminated.exitCode}{"\n"}'
echo "--- web: healthy pod, empty service"
k get endpointslices -l kubernetes.io/service-name=web
k get service web -o jsonpath='selector {.spec.selector}{"\n"}'
k get pod web --show-labels

echo "--- fix the selector"
k patch service web -p '{"spec":{"selector":{"app":"web"}}}'
sleep 3
k get endpointslices -l kubernetes.io/service-name=web
```

Expected: `crash` shows its own error message and exit code 3; `typo` cannot pull the image; `huge` cannot be scheduled for lack of memory; `hungry` reports `OOMKilled` with 137. `web` is healthy but the Service has no endpoints until the selector is corrected.

### Break it

- Add a readiness probe on the wrong port and compare `READY` with endpoints.
- Reference a ConfigMap that does not exist and read the status.
- Scale CoreDNS to zero in `kube-system`, then test a name lookup from a pod.

### Clean up

```bash
docker rm -f -v k8s-lab
```

## Production notes

- Ship logs and events off the cluster, or they are gone when you need them.
- Alert on symptoms users feel; use pod states to diagnose.
- Keep runbooks for the common cases and update them after incidents.
- Limit who may run debug containers, since they can see a lot.

## Interview questions

### Basic

1. A pod is `Pending`. What do you check?
2. What does `OOMKilled` mean?

### Intermediate

3. A Service does not respond although pods run. How do you debug it?
4. How do you debug an image with no shell?

### Senior and staff

5. Many pods across the cluster restart at once. How do you approach it?
6. How would you reduce time to diagnose for 50 teams?

### Scenario

7. After a deploy, 5% of requests fail. Walk me through it.

## Answer outlines

### 1. Pending

Scheduler events: resources, taints, selectors, affinity, volumes, quota.

### 2. OOMKilled

The kernel killed the process for exceeding its memory limit; check for a leak against a limit set too low.

### 3. Service

Endpoints, selector and ports, readiness, direct pod access, name resolution, policy.

### 4. No shell

An ephemeral debug container sharing the namespaces.

### 5. Many restarts

Find what they share, check recent changes, node conditions, DNS and probes that depend on a common service. Mitigate first.

### 6. Time to diagnose

Standard dashboards and labels, change markers, runbooks linked from alerts, safe self service tools and reviews that feed back.

### 7. Five percent

Scope it: which pods, version, node or zone. Compare with the old version, roll back if correlated, then check errors, readiness timing and shutdown handling.

## Quick recall

- Roll back first if a change caused it.
- How far did the pod get?
- `describe`, then previous logs.
- No traffic: check endpoints.
- Many failures: find the shared part.

Review these after 1, 3, 7, 21 and 60 days:

1. The five commands?
2. What gives exit code 137?
3. Why might a running pod get no traffic?
4. Order of network checks?
5. What do node conditions tell you?

## Wrapping up and further reading

Say your plan aloud: what you know, what you will check and what each result would rule out. That is what gets senior marks.

Further reading:

- [Kubernetes: debug pods](https://kubernetes.io/docs/tasks/debug/debug-application/debug-pods/)
- [Kubernetes: debug services](https://kubernetes.io/docs/tasks/debug/debug-application/debug-service/)
- [Kubernetes: debug running pods](https://kubernetes.io/docs/tasks/debug/debug-application/debug-running-pod/)
- [Kubernetes: debugging DNS resolution](https://kubernetes.io/docs/tasks/administer-cluster/dns-debugging-resolution/)
