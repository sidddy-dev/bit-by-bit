---
title: "Kubernetes storage: claims, classes and data that survives"
date: 2026-12-29
tags: kubernetes, storage, persistent-volumes, csi, interview
---

A pod is rescheduled. Its data must follow it, to the right zone, without two writers corrupting it, and it must not vanish because someone deleted the wrong object. Which objects control each of those?

The short answer is that a pod asks for storage through a **PersistentVolumeClaim**, a **StorageClass** says how to create it, a **PersistentVolume** represents the real disk and a **CSI driver** attaches and mounts it.

## Why it matters

Running anything stateful depends on this. Interviewers ask about access modes, reclaim policies and why a pod is stuck waiting for a volume.

This builds on [workloads](../Fundamentals/Workloads-Probes-Rollouts-and-Graceful-Shutdown.md).

## The pieces involved

```mermaid
flowchart TD
    P["Pod"] --> C["PersistentVolumeClaim: what I need"]
    C --> SC["StorageClass: how to make it"]
    SC --> D["CSI driver"]
    D --> V["PersistentVolume: a real disk or share"]
    C -->|bound to| V
```

| Object | Owned by | Meaning |
|---|---|---|
| PersistentVolumeClaim (PVC) | Application | Size, access mode and class wanted |
| StorageClass | Platform | Provisioner, parameters, reclaim and binding behaviour |
| PersistentVolume (PV) | Cluster | One piece of storage |
| CSI driver | Platform | The plugin that creates, attaches and mounts |

**Dynamic provisioning** creates a PV when a claim appears. **Static** provisioning means an administrator creates PVs first.

Volumes such as `emptyDir`, `configMap`, `secret` and `image` live only with the pod.

## From claim to mounted directory

```mermaid
sequenceDiagram
    participant S as Scheduler
    participant P as Provisioner
    participant A as Attach controller
    participant K as kubelet
    S->>S: choose a node for the pod
    P->>P: create the disk in that zone
    P->>P: create PV and bind the claim
    A->>A: attach the disk to the node
    K->>K: format if new, mount, start containers
```

## Binding mode

`volumeBindingMode: WaitForFirstConsumer` delays creating the volume until a pod needs it, so that it is made where the pod can run. With `Immediate`, a disk may be created in a zone where the pod cannot be scheduled.

A zonal disk ties its pod to that zone. That shows up as `volume node affinity conflict`.

## Access modes

| Mode | Meaning |
|---|---|
| `ReadWriteOnce` | Read-write by one **node** |
| `ReadOnlyMany` | Read-only by many nodes |
| `ReadWriteMany` | Read-write by many nodes |
| `ReadWriteOncePod` | Read-write by a single **pod** |

`ReadWriteOnce` allows several pods on the same node. Block disks usually give it; shared access needs a file system service such as NFS. Access modes describe what can be attached; they do not coordinate writers for you.

## Reclaim policy and protection

| Policy | When the claim is deleted |
|---|---|
| `Delete` | The disk is deleted |
| `Retain` | The disk is kept; the PV becomes `Released` and needs manual handling |

Dynamic classes often default to `Delete`. For important data, choose `Retain` or protect with backups, or both.

A claim in use is not removed at once: it waits in `Terminating` until no pod uses it.

## StatefulSets

`volumeClaimTemplates` give each replica its own claim, named after it. Scaling down or deleting the StatefulSet **keeps** the claims by default, so the data returns with the pod. It also means unused disks can accumulate and cost money.

## Snapshots, expansion and backups

- **Volume snapshots** capture a volume, if the driver supports it. A snapshot of a running database may not be consistent without the database's help.
- **Expansion** works if the class allows it and the driver supports it. Shrinking is not supported.
- A snapshot in the same account and region is not a complete backup. Copy elsewhere and test restores.

## Mounting an image as a volume

An image is a packaged set of files. Usually it becomes a container, but you can also mount its files into a container that runs a different image. Nothing from the mounted image is started.

This lets you release application code, configuration or models separately from the runtime that reads them. For code, build an image that holds only the code:

```dockerfile
FROM scratch
COPY ./app/ /
```

The whole image is downloaded and mounted, so whatever you build into it appears in the folder. `subPath` shows one folder of it (Kubernetes 1.33 and later), but does not reduce the download.

There are two ways to mount one. Kubernetes has a built-in [`image` volume](https://kubernetes.io/docs/reference/storage/volume-types/#image):

```yaml
spec:
  containers:
    - name: web
      image: <runtime-image>
      volumeMounts:
        - {name: code, mountPath: /var/www/app}
  volumes:
    - name: code
      image:
        reference: <registry>/app/code:v1
        pullPolicy: IfNotPresent
```

Or a CSI driver can do it, such as the open-source [container-image-csi-driver](https://github.com/warm-metal/container-image-csi-driver). Only the volume changes:

```yaml
  volumes:
    - name: code
      csi:
        driver: container-image.csi.k8s.io
        volumeAttributes:
          image: <registry>/app/code:v1
```

| | Built-in `image` volume | CSI driver |
|---|---|---|
| Who pulls | kubelet | The driver, through the container runtime |
| Registry login | As for container images: node credential providers and pull secrets | The driver's own settings, which may differ from the node's |
| To run it | Stable from Kubernetes 1.36; the runtime must support it (containerd 2.1 or later) | Install and maintain a DaemonSet |
| Writing | Read-only | Depends on the driver |

Because the two can use different login settings, containers may pull while the volume fails. See [no basic auth credentials after changing the ECR hostname](../Troubleshooting/FailedMount-No-Basic-Auth-Credentials-After-Changing-the-ECR-Hostname.md).

This is not persistent storage and needs no claim. With the built-in volume, a tag that moves does not change a running pod; recreate the pod, and release with a new tag or a digest.

## Common mistakes

### Expecting a Deployment with one RWO volume to roll smoothly

The new pod may wait for the old one to release the disk. Use `Recreate` or a StatefulSet.

### Deleting a claim to "restart clean"

With `Delete`, the data is gone.

### Treating replicas of storage as backup

Deletions and corruption replicate too.

### Ignoring zones

Disks do not move between zones.

### `hostPath` for application data

It ties data to one node and weakens security.

## Hands-on lab

Goal: watch binding, persistence, protection and reclaim policies.

You need Docker with about 1 GB free. The cluster's local storage class keeps data on the node, which is enough to show the behaviour.

```bash
LAB=$(mktemp -d)
cd "$LAB"
docker run -d --name k8s-lab --privileged --tmpfs /run --tmpfs /var/run \
  rancher/k3s:v1.33.5-k3s1 server --disable=traefik --disable=metrics-server
k() { docker exec -i k8s-lab kubectl "$@"; }
until k get serviceaccount default >/dev/null 2>&1; do sleep 3; done
until k get storageclass local-path >/dev/null 2>&1; do sleep 3; done
k get storageclass
```

### Step 1: a claim waits for a consumer

```bash
cat > claim.yaml <<'EOF'
apiVersion: v1
kind: PersistentVolumeClaim
metadata: {name: data}
spec:
  accessModes: [ReadWriteOnce]
  resources: {requests: {storage: 100Mi}}
EOF
cat > pod.yaml <<'EOF'
apiVersion: v1
kind: Pod
metadata: {name: writer}
spec:
  terminationGracePeriodSeconds: 1
  containers:
  - name: c
    image: busybox:1.36
    command: [sh, -c, "date >> /data/log; sleep 3600"]
    volumeMounts: [{name: data, mountPath: /data}]
  volumes: [{name: data, persistentVolumeClaim: {claimName: data}}]
EOF
k apply -f - < claim.yaml
sleep 5
k get pvc data
k get events --field-selector involvedObject.name=data -o custom-columns=REASON:.reason,MESSAGE:.message
k apply -f - < pod.yaml
k wait --for=condition=Ready pod/writer --timeout=180s
k get pvc data
```

Expected: `Pending` with `WaitForFirstConsumer`, then `Bound` once the pod exists.

### Step 2: data survives the pod

```bash
k delete pod writer
k apply -f - < pod.yaml
k wait --for=condition=Ready pod/writer --timeout=180s
k exec writer -- wc -l /data/log
```

Expected: two lines, one from each pod.

### Step 3: deletion protection

```bash
k delete pvc data --wait=false
sleep 3
k get pvc data
k delete pod writer
sleep 8
k get pvc
k get pv
```

Expected: the claim shows `Terminating` while the pod uses it. After the pod goes, the claim and the volume are both deleted, because the policy is `Delete`.

### Step 4: retain

```bash
k apply -f - < claim.yaml
k apply -f - < pod.yaml
k wait --for=condition=Ready pod/writer --timeout=180s
PV=$(k get pvc data -o jsonpath='{.spec.volumeName}')
k patch pv "$PV" -p '{"spec":{"persistentVolumeReclaimPolicy":"Retain"}}'
k delete pod writer
k delete pvc data
sleep 3
k get pv
```

Expected: the volume remains, `Released`. A new claim will not bind to it automatically.

### Step 5: per replica storage

```bash
k apply -f - <<'EOF'
apiVersion: apps/v1
kind: StatefulSet
metadata: {name: db}
spec:
  serviceName: db
  replicas: 2
  selector: {matchLabels: {app: db}}
  template:
    metadata: {labels: {app: db}}
    spec:
      terminationGracePeriodSeconds: 1
      containers: [{name: c, image: busybox:1.36, command: [sh, -c, "hostname >> /data/who; sleep 3600"], volumeMounts: [{name: data, mountPath: /data}]}]
  volumeClaimTemplates:
  - metadata: {name: data}
    spec: {accessModes: [ReadWriteOnce], resources: {requests: {storage: 50Mi}}}
EOF
k rollout status statefulset/db --timeout=180s
k scale statefulset db --replicas=0
sleep 8
k get pvc -l app=db
k scale statefulset db --replicas=2
k rollout status statefulset/db --timeout=180s
k exec db-1 -- cat /data/who
```

Expected: both claims remain at zero replicas, and `db-1` finds its earlier line plus a new one.

### Step 6: mount an image

Image volumes are off by default in the 1.33 cluster above, so this step starts a second, newer one. A `busybox` container reads the files of an `nginx` image.

```bash
docker run -d --name k8s-image-lab --privileged --tmpfs /run --tmpfs /var/run \
  rancher/k3s:v1.36.8-k3s1 server --disable=traefik --disable=metrics-server
ki() { docker exec -i k8s-image-lab kubectl "$@"; }
until ki get serviceaccount default >/dev/null 2>&1; do sleep 3; done
ki apply -f - <<'EOF'
apiVersion: v1
kind: Pod
metadata: {name: reader}
spec:
  terminationGracePeriodSeconds: 1
  containers:
  - name: c
    image: busybox:1.36
    command: [sleep, "3600"]
    volumeMounts: [{name: code, mountPath: /code}]
  volumes:
  - name: code
    image: {reference: "nginx:1.27-alpine", pullPolicy: IfNotPresent}
EOF
ki wait --for=condition=Ready pod/reader --timeout=180s
ki exec reader -- ls /code/usr/share/nginx/html
ki exec reader -- touch /code/new-file
```

Expected: `ls` shows the web pages from the `nginx` image, although `nginx` is not running. `touch` fails with `Read-only file system`.

### Break it

- Recover the `Released` volume: what must you change so that a claim can bind to it?
- Ask for more storage on a claim whose class forbids expansion.
- Request `ReadWriteMany` from this class and read the error.

### Clean up

```bash
docker rm -f k8s-lab k8s-image-lab
cd /
rm -rf "$LAB"
```

## A real incident: Amazon EBS, April 2011

AWS [described](https://aws.amazon.com/message/65648/) an outage of its block storage in one US East availability zone:

- A network change was carried out incorrectly, moving traffic onto a lower capacity backup network.
- Many volumes lost contact with their replicas and began looking for space to make new copies, all at once.
- Free capacity ran out, and many volumes became "stuck", so instances using them hung.

Lessons for stateful systems: automatic repair can become the load that breaks you, leave spare capacity and pace recovery, and plan for a storage zone to misbehave, not only to disappear.

## Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| Claim `Pending` | No class, no capacity or waiting for a pod | Claim events |
| Pod stuck `ContainerCreating` | Attach or mount failure | Pod events |
| `Multi-Attach error` | Disk still attached to another node | The old pod and node state |
| `volume node affinity conflict` | Disk in another zone | Node zones |
| Permission denied | Ownership on the volume | `fsGroup` and user ID |
| Disk full | Claim too small | Usage metrics and expansion |
| Image volume fails to mount | Wrong reference, missing login or unsupported runtime | Pod events, then the logs of whoever pulls |

## At scale

- Alert on volume usage and inodes before they are full.
- Set classes per tier of performance and cost, and limit them with quotas.
- Find unattached and released disks regularly.
- Test restoring a whole stateful service, not only a file.
- Consider managed databases where the operational burden is not worth it.

## Interview questions

Answer each aloud before reading the outlines.

### Core

1. PV, PVC and StorageClass: what is each?
2. What are the access modes?
3. What happens to data when a pod is deleted?

### Deeper

4. What does `WaitForFirstConsumer` solve?
5. What are the reclaim policies?
6. A pod will not start and reports a multi-attach error. Why?

### Senior and staff

7. How would you back up and restore stateful workloads?
8. How would you run a database across zones?

### Live

9. "A pod has been `Pending` since the node pool upgrade and uses a volume."

## Answer outlines

### 1. Objects

Claim is the request, class the recipe, volume the storage.

### 2. Access modes

Once per node, once per pod, read-only many and read-write many.

### 3. Deletion of pod

The claim and volume remain.

### 4. Binding

Creates the volume where the pod can actually be scheduled.

### 5. Reclaim

Delete removes the disk, Retain keeps it for manual handling.

### 6. Multi-attach

The disk is still attached to the old node, often because it is unreachable. Confirm the old pod is really gone before forcing detachment, to avoid two writers.

### 7. Backup

Application consistent backups, snapshots copied elsewhere, defined recovery objectives, regular restore tests and protected deletion.

### 8. Across zones

Replication in the database with one volume per zone, quorum, spread constraints, automated failover tested and backups. A disk alone does not cross zones.

### 9. Pending volume

Read events. Likely the disk's zone has no suitable node, or capacity or labels changed. Check the PV node affinity and add nodes in that zone, or restore from a snapshot into another.

## Quick recall

- Claim, class, volume, driver.
- Bind when a pod needs it.
- Disks live in a zone.
- RWO means one node.
- `Delete` really deletes.
- StatefulSet claims stay.
- Backups are separate from replicas.
- An image can be a volume: the kubelet or a CSI driver pulls it, each with its own login settings.

Review these after 1, 3, 7, 21 and 60 days:

1. Draw claim to disk.
2. RWO against RWOP?
3. What is a `Released` volume?
4. Why is a claim stuck `Terminating`?
5. What made the 2011 EBS outage spread?

## Wrapping up and further reading

For any stateful workload, answer four questions: where is the disk, who can write it, what deletes it and how do I get it back? Run steps 3 and 4 so that deletion never surprises you.

Further reading:

- [Kubernetes: persistent volumes](https://kubernetes.io/docs/concepts/storage/persistent-volumes/)
- [Kubernetes: storage classes](https://kubernetes.io/docs/concepts/storage/storage-classes/)
- [Kubernetes: volume snapshots](https://kubernetes.io/docs/concepts/storage/volume-snapshots/)
- [Kubernetes: use an image volume with a pod](https://kubernetes.io/docs/tasks/configure-pod-container/image-volumes/)
- [Container Storage Interface specification](https://github.com/container-storage-interface/spec)
- [AWS: summary of the EBS disruption](https://aws.amazon.com/message/65648/)
