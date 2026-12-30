---
title: "Kubernetes pods and workloads: probes, rollouts and shutdown"
date: 2026-12-29
tags: kubernetes, pods, deployments, probes, interview
---

Every deployment of your service causes a few seconds of errors. A pod restarts again and again although the application looks fine. A database pod comes back with a different name and loses its identity. All three come down to choosing and configuring workloads well.

The short answer is to pick the controller that matches how the application behaves, tell Kubernetes honestly when a container is alive and when it is ready, and handle shutdown so that traffic drains before the process exits.

## Why it matters

These are the objects you work with every day. Interviewers ask about probes, rolling updates, StatefulSets and what happens during pod termination.

This builds on [Kubernetes architecture](Kubernetes-Architecture-and-Control-Loops.md).

## The pieces involved

```mermaid
flowchart TD
    D["Deployment"] --> RS["ReplicaSet"] --> P["Pods"]
    SS["StatefulSet"] --> P
    DS["DaemonSet"] --> P
    CJ["CronJob"] --> J["Job"] --> P
```

A **pod** is one or more containers that share a network address and volumes and are scheduled together. You rarely create pods directly: a controller creates and replaces them.

| Workload | Use for | Pod identity |
|---|---|---|
| Deployment | Stateless services | Interchangeable |
| StatefulSet | Databases, queues, anything needing stable identity | Stable names and volumes, ordered |
| DaemonSet | One per node, such as log collectors and network agents | Tied to the node |
| Job | Work that runs to completion | Disposable |
| CronJob | Jobs on a schedule | Disposable |

## Pod and container states

A pod's phase is `Pending`, `Running`, `Succeeded`, `Failed` or `Unknown`. Each container is `Waiting`, `Running` or `Terminated`, with a reason such as `ImagePullBackOff` or `CrashLoopBackOff`.

`restartPolicy` decides what the kubelet does when a container exits. Repeated failures are restarted with a growing delay, which is what `CrashLoopBackOff` means: it is a waiting state, not the cause.

**Init containers** run one at a time, to completion, before the application containers. **Sidecars** run alongside, and can be declared as restartable init containers so that they start first and stop last.

## Probes

| Probe | Question | On failure |
|---|---|---|
| Startup | Has it finished starting? | Restart, after the allowed attempts |
| Readiness | Should it receive traffic now? | Removed from Service endpoints |
| Liveness | Is it stuck beyond recovery? | Container is restarted |

A probe runs a command, makes an HTTP or gRPC request or opens a TCP connection.

Rules that prevent outages:

- Liveness should check only the process itself. If it checks the database, a database problem restarts every pod at once.
- Readiness may consider dependencies, but think about what happens when all replicas become unready together.
- Use a startup probe for slow starters, rather than a long liveness delay.
- Give timeouts room for a busy process.

## Resources

**Requests** are what the scheduler reserves. **Limits** are the most a container may use. Exceeding a memory limit gets the container killed (`OOMKilled`); exceeding a CPU limit throttles it. The scheduling article covers this in detail.

## Shutdown

```mermaid
sequenceDiagram
    participant A as API server
    participant K as kubelet
    participant E as Endpoints and proxies
    participant C as Container
    A->>K: pod marked for deletion
    A->>E: remove pod from endpoints
    K->>C: run preStop hook
    K->>C: SIGTERM
    Note over C: finish in-flight work
    K->>C: SIGKILL after the grace period
```

Endpoint removal and the stop signal happen **in parallel**. Some traffic can still arrive after `SIGTERM`. So on receiving it, keep serving briefly, stop accepting new work, finish what is in flight and then exit. A short `preStop` sleep is a common way to give proxies time to update. The grace period, 30 seconds by default, includes the `preStop` time.

The program must actually receive the signal: use the exec form in the image.

## Deployments and rollouts

A rolling update creates a new ReplicaSet and moves replicas across.

| Setting | Meaning |
|---|---|
| `maxSurge` | Extra pods allowed above the desired count |
| `maxUnavailable` | Pods that may be missing during the update |
| `minReadySeconds` | How long a pod must stay ready to count |
| `progressDeadlineSeconds` | When to report the rollout as stuck |

With `maxUnavailable: 0`, old pods are removed only as new ones become ready, so a broken image stalls the rollout while the old version keeps serving. This works only if readiness is truthful.

`kubectl rollout undo` returns to an earlier ReplicaSet. Kubernetes does not roll back automatically. Database schema changes must work with both versions, because both run at once.

Canary and blue-green releases need more than a Deployment: separate Deployments and traffic weighting, or a tool that automates it.

## StatefulSets

- Pods are named `db-0`, `db-1`, `db-2`, and each name is reused after replacement.
- With a headless Service, each has its own DNS name.
- Each gets its own volume from a claim template, which follows the name.
- By default they start in order and update from the highest number down.

A StatefulSet gives identity and storage. It does not make a database replicate, elect a leader or take backups. That needs the database's own features or an operator.

## DaemonSets, Jobs and CronJobs

A DaemonSet places a pod on each matching node, including new ones, and usually tolerates node taints so that agents run everywhere.

A Job retries failed pods up to `backoffLimit`. Set `activeDeadlineSeconds` to stop runaway work. A CronJob has settings that matter: `concurrencyPolicy` for overlapping runs, `startingDeadlineSeconds` for missed ones and history limits. A run can happen more than once or be skipped, so make jobs idempotent.

## Common mistakes

### Liveness that depends on other services

A small outage becomes a restart storm.

### No readiness probe

Traffic arrives before the application can answer.

### Ignoring `SIGTERM`

Every rollout drops requests.

### A Deployment for a database with one volume

Two pods may fight for the volume during an update.

### `latest` images

A rollback cannot find the old version.

## Hands-on lab

Goal: see each probe act, watch a bad rollout stall, and compare StatefulSet and Job behaviour.

You need Docker with about 1 GB free. The cluster runs inside one privileged container and does not touch your own kubeconfig.

```bash
LAB=$(mktemp -d)
cd "$LAB"
docker run -d --name k8s-lab --privileged --tmpfs /run --tmpfs /var/run \
  rancher/k3s:v1.33.5-k3s1 server --disable=traefik --disable=metrics-server
k() { docker exec -i k8s-lab kubectl "$@"; }
until k get nodes 2>/dev/null | grep -q ' Ready'; do sleep 3; done
```

### Step 1: readiness

```bash
k apply -f - <<'EOF'
apiVersion: apps/v1
kind: Deployment
metadata: {name: web}
spec:
  replicas: 2
  selector: {matchLabels: {app: web}}
  strategy: {rollingUpdate: {maxSurge: 1, maxUnavailable: 0}}
  template:
    metadata: {labels: {app: web}}
    spec:
      terminationGracePeriodSeconds: 10
      containers:
      - name: web
        image: busybox:1.36
        command: ["sh", "-c", "touch /tmp/ready /tmp/alive; exec httpd -f -p 8080 -h /tmp"]
        readinessProbe: {exec: {command: ["cat", "/tmp/ready"]}, periodSeconds: 2}
        livenessProbe: {exec: {command: ["cat", "/tmp/alive"]}, periodSeconds: 3, failureThreshold: 2}
---
apiVersion: v1
kind: Service
metadata: {name: web}
spec:
  selector: {app: web}
  ports: [{port: 80, targetPort: 8080}]
EOF
k rollout status deployment/web --timeout=180s

POD=$(k get pods -l app=web -o jsonpath='{.items[0].metadata.name}')
endpoints() { k get endpointslices -l kubernetes.io/service-name=web -o jsonpath='{range .items[*].endpoints[*]}{.targetRef.name}{" ready="}{.conditions.ready}{"\n"}{end}'; }
endpoints
k exec "$POD" -- rm /tmp/ready
sleep 8
k get pod "$POD"
endpoints
k exec "$POD" -- touch /tmp/ready
```

Expected: the pod shows `0/1` with no restarts, and its endpoint is `ready=false`.

### Step 2: liveness

```bash
k exec "$POD" -- rm /tmp/alive
sleep 30
k get pod "$POD"
k get events --field-selector involvedObject.name="$POD" -o custom-columns=REASON:.reason,MESSAGE:.message | grep -E 'Unhealthy|Killing'
```

Expected: one restart, with events showing the failed probe. The restart recreates the file, so the pod recovers.

### Step 3: a bad rollout

```bash
k set image deployment/web web=busybox:does-not-exist
k rollout status deployment/web --timeout=30s
k get pods -l app=web
k rollout undo deployment/web
k rollout status deployment/web --timeout=60s
```

Expected: the new pod cannot pull its image, both old pods stay running, and the undo restores a healthy state.

### Step 4: stable identity

```bash
k apply -f - <<'EOF'
apiVersion: v1
kind: Service
metadata: {name: db}
spec:
  clusterIP: None
  selector: {app: db}
  ports: [{port: 80}]
---
apiVersion: apps/v1
kind: StatefulSet
metadata: {name: db}
spec:
  serviceName: db
  replicas: 3
  selector: {matchLabels: {app: db}}
  template:
    metadata: {labels: {app: db}}
    spec:
      terminationGracePeriodSeconds: 1
      containers: [{name: db, image: busybox:1.36, command: ["sleep", "3600"]}]
EOF
k rollout status statefulset/db --timeout=120s
k delete pod db-1
sleep 8
k get pods -l app=db -o name
k exec db-0 -- nslookup db-1.db.default.svc.cluster.local
```

Expected: the replacement is again called `db-1`, and its own DNS name resolves.

### Step 5: a failing Job

```bash
k apply -f - <<'EOF'
apiVersion: batch/v1
kind: Job
metadata: {name: fails}
spec:
  backoffLimit: 2
  template:
    spec:
      restartPolicy: Never
      containers: [{name: c, image: busybox:1.36, command: ["sh", "-c", "echo working; exit 1"]}]
EOF
sleep 60
k get pods -l job-name=fails
k get job fails -o jsonpath='{range .status.conditions[*]}{.type}{" "}{.reason}{"\n"}{end}'
```

Expected: three failed pods, then `BackoffLimitExceeded`.

### Break it

- Make both replicas unready at once. What do clients of the Service get?
- Set `maxUnavailable: 50%` and repeat the bad rollout.
- Add `preStop: {sleep: {seconds: 5}}` and time a pod deletion.

### Clean up

```bash
docker rm -f k8s-lab
cd /
rm -rf "$LAB"
```

## A lab scenario: the restart storm

This is hypothetical. A service's liveness endpoint also queries the database. The database slows during a backup. Every pod fails liveness within a minute and restarts. The restarted pods all open new connections at once, which slows the database further, and they fail again. Users see a complete outage from what was a slow query.

The fix is a liveness check that tests only the process, a readiness check with care about all replicas failing together, a startup probe, timeouts and backoff in the application and alerts on restart rate.

## Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| `CrashLoopBackOff` | The application exits, or liveness kills it | `kubectl logs --previous` and events |
| `OOMKilled` | Memory limit too low or a leak | Last state and memory graphs |
| Running but not ready | Readiness failing | Probe events |
| Errors during deployments | No drain, or readiness too early | Signal handling and `preStop` |
| Rollout stuck | New pods not ready | New ReplicaSet's pods |
| StatefulSet update halted | An earlier ordinal unhealthy | Fix that pod first |

## At scale

- Set requests from measurements and review them.
- Protect availability during node maintenance with PodDisruptionBudgets and spread replicas across zones.
- Watch restart counts, unready replicas and rollout duration.
- Automate canary analysis, and roll back on error or latency signals.
- Standardise probes and shutdown in templates.

## Interview questions

Answer each aloud before reading the outlines.

### Core

1. Deployment or StatefulSet?
2. What is the difference between liveness and readiness?
3. What does `CrashLoopBackOff` mean?

### Deeper

4. What happens when a pod is deleted?
5. How does a rolling update avoid downtime?
6. Why can a liveness probe cause an outage?

### Senior and staff

7. How would you deploy with zero errors?
8. How would you run a stateful system on Kubernetes?

### Live

9. "A pod restarts every few minutes."

## Answer outlines

### 1. Choice

Stateless and interchangeable against stable identity and storage.

### 2. Probes

Restart against removal from traffic.

### 3. CrashLoop

Repeated failure with increasing restart delay. Find the cause in logs and events.

### 4. Deletion

Endpoint removal and, in parallel, `preStop`, `SIGTERM`, grace period and `SIGKILL`.

### 5. Rolling update

New ReplicaSet grows as new pods pass readiness, within surge and unavailable limits.

### 6. Liveness

Checking dependencies restarts everything when a dependency fails.

### 7. Zero errors

Truthful readiness, graceful drain, `preStop` delay, surge without unavailability, compatible schema and API changes, disruption budgets, client retries and canary analysis.

### 8. Stateful

Operator or managed service, StatefulSet with fast storage, replication across zones, backups tested by restore and careful upgrades.

### 9. Restarts

Read last state, exit code and reason; previous logs; events for probes and memory; resource graphs; recent changes. Exit 137 suggests memory or a forced kill.

## Quick recall

- Controllers own pods.
- Readiness for traffic, liveness for stuck processes.
- Endpoints and `SIGTERM` race.
- Grace period includes `preStop`.
- StatefulSet: name, DNS and volume stay.
- Jobs must be idempotent.

Review these after 1, 3, 7, 21 and 60 days:

1. Name the three probes and their effects.
2. Draw the termination sequence.
3. What do `maxSurge` and `maxUnavailable` do?
4. What does a StatefulSet not do for a database?
5. How many pods does `backoffLimit: 2` allow to fail?

## Wrapping up and further reading

Most "Kubernetes problems" in applications are honest health checks and clean shutdown. Run steps 1 to 3 and check one of your services against them.

Further reading:

- [Kubernetes: pod lifecycle](https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/)
- [Kubernetes: liveness, readiness and startup probes](https://kubernetes.io/docs/concepts/configuration/liveness-readiness-startup-probes/)
- [Kubernetes: Deployments](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/)
- [Kubernetes: StatefulSets](https://kubernetes.io/docs/concepts/workloads/controllers/statefulset/)
- [Kubernetes: Jobs](https://kubernetes.io/docs/concepts/workloads/controllers/job/)
