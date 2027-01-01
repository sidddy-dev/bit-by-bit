---
title: "Self-healing, probes and other controllers"
date: 2027-01-01
tags: cka, kubernetes, probes, daemonset, statefulset, job, pdb
---

A web server is running but answers nothing. As far as Kubernetes knows, the process is alive, so all is well. To heal an application, Kubernetes must be told what "healthy" means. That is what probes are for.

This lesson covers probes, and then the controllers that keep other kinds of work running.

Exam domain: Workloads and Scheduling, 15%. Competency: primitives for robust, self-healing deployments.

## Three probes, three questions

| Probe | Question | On failure |
|---|---|---|
| Startup | Has it finished starting? | Restart the container; the other probes wait until this passes |
| Liveness | Is it stuck? | Restart the container |
| Readiness | Can it take traffic now? | Remove the pod from its Services; no restart |

Each probe checks in one of four ways: `httpGet` (a status from 200 to 399 passes), `tcpSocket` (the port opens), `exec` (the command exits with 0) or `grpc`.

The timing settings:

| Setting | Meaning | Default |
|---|---|---|
| `initialDelaySeconds` | Wait before the first check | 0 |
| `periodSeconds` | Time between checks | 10 |
| `timeoutSeconds` | How long one check may take | 1 |
| `failureThreshold` | Failures in a row before acting | 3 |

A startup probe with `failureThreshold: 30` and `periodSeconds: 10` allows five minutes to start.

**Do not let a liveness probe test a database.** If the database slows down, every pod restarts at once and makes it worse. Liveness should test only the process itself.

### Lab: see the difference

```bash
kubectl create namespace heal
kubectl -n heal apply -f - <<'EOF'
apiVersion: v1
kind: Pod
metadata:
  name: probed
  labels: {app: probed}
spec:
  containers:
  - name: app
    image: busybox:1.36
    command: [sh, -c, "touch /tmp/alive /tmp/ready; sleep 3600"]
    livenessProbe:
      exec: {command: [cat, /tmp/alive]}
      periodSeconds: 3
      failureThreshold: 2
    readinessProbe:
      exec: {command: [cat, /tmp/ready]}
      periodSeconds: 3
      failureThreshold: 1
EOF
kubectl -n heal wait --for=condition=Ready pod/probed --timeout=90s
kubectl -n heal exec probed -- rm /tmp/ready
sleep 8
kubectl -n heal get pod probed
kubectl -n heal exec probed -- rm /tmp/alive
sleep 45
kubectl -n heal get pod probed
kubectl -n heal get events --field-selector involvedObject.name=probed --sort-by=.lastTimestamp | tail -5
```

After the first removal the pod is `0/1` with no restart. After the second the container is restarted, and the start command creates both files again. The restart takes a while because `sleep` ignores the polite stop signal, so the kubelet waits out the 30 second grace period.

## Which controller for which job

| Controller | Keeps running | Typical use |
|---|---|---|
| Deployment | N interchangeable pods | Web servers, APIs |
| StatefulSet | N pods with fixed names and their own storage | Databases |
| DaemonSet | One pod on every matching node | Log collectors, network plugins |
| Job | Pods until enough of them succeed | Migrations, batch work |
| CronJob | A Job on a schedule | Backups, reports |

## DaemonSet

There is no generator, so start from a Deployment and remove what does not fit:

```bash
kubectl -n heal apply -f - <<'EOF'
apiVersion: apps/v1
kind: DaemonSet
metadata:
  name: agent
spec:
  selector:
    matchLabels: {app: agent}
  template:
    metadata:
      labels: {app: agent}
    spec:
      tolerations:
      - key: node-role.kubernetes.io/control-plane
        operator: Exists
        effect: NoSchedule
      containers:
      - name: agent
        image: busybox:1.36
        command: [sleep, "3600"]
EOF
kubectl -n heal rollout status daemonset agent --timeout=90s
kubectl -n heal get pods -l app=agent -o wide
```

Three pods, one per node. Without the **toleration** there would be two, because control plane nodes carry a taint that keeps ordinary pods away. "It must run on every node, including control plane nodes" is the phrase that tells you to add it.

## StatefulSet

A StatefulSet gives pods stable names (`db-0`, `db-1`), starts them in order, and gives each one its own volume that survives a restart. It needs a **headless Service**, one with `clusterIP: None`, so that each pod gets its own DNS name.

```bash
kubectl -n heal apply -f - <<'EOF'
apiVersion: v1
kind: Service
metadata:
  name: db
spec:
  clusterIP: None
  selector: {app: db}
  ports:
  - port: 80
---
apiVersion: apps/v1
kind: StatefulSet
metadata:
  name: db
spec:
  serviceName: db
  replicas: 2
  selector:
    matchLabels: {app: db}
  template:
    metadata:
      labels: {app: db}
    spec:
      containers:
      - name: nginx
        image: nginx:1.29
        volumeMounts:
        - {name: data, mountPath: /data}
  volumeClaimTemplates:
  - metadata: {name: data}
    spec:
      accessModes: [ReadWriteOnce]
      resources: {requests: {storage: 100Mi}}
EOF
kubectl -n heal rollout status statefulset db --timeout=180s
kubectl -n heal exec db-0 -- sh -c 'echo keep-me > /data/file'
kubectl -n heal delete pod db-0
kubectl -n heal wait --for=condition=Ready pod/db-0 --timeout=90s
kubectl -n heal exec db-0 -- cat /data/file
kubectl -n heal get pvc
```

The new `db-0` finds its old data. Its DNS name is `db-0.db.heal.svc.cluster.local`.

Deleting a StatefulSet leaves its claims behind by default, so that data is not lost by accident.

## Jobs and CronJobs

```bash
kubectl -n heal apply -f - <<'EOF'
apiVersion: batch/v1
kind: Job
metadata:
  name: batch
spec:
  completions: 4
  parallelism: 2
  backoffLimit: 3
  activeDeadlineSeconds: 120
  ttlSecondsAfterFinished: 600
  template:
    spec:
      restartPolicy: Never
      containers:
      - name: work
        image: busybox:1.36
        command: [sh, -c, "echo working; sleep 3"]
EOF
kubectl -n heal wait --for=condition=Complete job/batch --timeout=120s
kubectl -n heal get job batch
kubectl -n heal create cronjob nightly --image=busybox:1.36 --schedule='30 2 * * *' -- date
kubectl -n heal create job --from=cronjob/nightly nightly-test
kubectl -n heal wait --for=condition=Complete job/nightly-test --timeout=60s
kubectl -n heal logs job/nightly-test
```

| Setting | Meaning |
|---|---|
| `completions` | How many pods must succeed |
| `parallelism` | How many run at once |
| `backoffLimit` | Retries before the Job fails, 6 by default |
| `activeDeadlineSeconds` | Time limit for the whole Job |
| `ttlSecondsAfterFinished` | Delete it this long after it ends |

For a CronJob, `concurrencyPolicy` (`Allow`, `Forbid` or `Replace`) decides what happens when the last run is still going. The five schedule fields are minute, hour, day of month, month and day of week. The last command above, creating a Job from a CronJob, is how you test one without waiting for 02:30.

In a CronJob, the Job's settings sit under `jobTemplate.spec`, one level deeper than you expect.

## PodDisruptionBudget

A **PodDisruptionBudget** (PDB) limits how many pods may be taken down on purpose at once, for example by `kubectl drain`. It does not protect against crashes.

```bash
kubectl -n heal create deployment web --image=nginx:1.29 --replicas=3
kubectl -n heal create poddisruptionbudget web --selector=app=web --min-available=2
kubectl -n heal rollout status deployment web --timeout=90s
kubectl -n heal get pdb web
```

`ALLOWED DISRUPTIONS` is 1. If it were 0, a drain would wait forever. That is a frequent reason for a stuck [node upgrade](../05_Cluster_Administration/03-Upgrading-a-Cluster-and-Maintaining-Nodes.md).

## Common mistakes

| Mistake | Result |
|---|---|
| Liveness probe that starts too early | The app is killed while starting, forever; use a startup probe |
| Probe on the wrong port | Restarts, or a pod that is never ready |
| `restartPolicy: Always` in a Job | Rejected |
| DaemonSet without a toleration | Missing on control plane nodes |
| PDB with `minAvailable` equal to the replica count | Drains never finish |

## Clean up

```bash
kubectl delete namespace heal --timeout=180s
```

## Check yourself

1. A pod is `Running` but `0/1`. Which probe is failing, and what is the effect?
2. How do you run a CronJob right now?
3. Why does a StatefulSet need a headless Service?
4. Does a PDB help when a node loses power?

Answers: readiness, so the pod gets no Service traffic; `kubectl create job --from=cronjob/NAME NEWNAME`; to give each pod a stable DNS name; no, it only covers voluntary disruptions.

Next: [autoscaling workloads](04-Autoscaling-Workloads.md).

## Further reading

- [Configure probes](https://kubernetes.io/docs/tasks/configure-pod-container/configure-liveness-readiness-startup-probes/)
- [DaemonSet](https://kubernetes.io/docs/concepts/workloads/controllers/daemonset/)
- [StatefulSets](https://kubernetes.io/docs/concepts/workloads/controllers/statefulset/)
- [Jobs](https://kubernetes.io/docs/concepts/workloads/controllers/job/) and [CronJobs](https://kubernetes.io/docs/concepts/workloads/controllers/cron-jobs/)
- [Pod disruption budgets](https://kubernetes.io/docs/tasks/run-application/configure-pdb/)
