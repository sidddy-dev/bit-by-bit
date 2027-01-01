---
title: "StorageClasses and dynamic provisioning"
date: 2027-01-01
tags: cka, kubernetes, storage, storageclass, csi
---

Creating every disk by hand does not scale. With a **StorageClass**, a developer asks for 10Gi and a disk appears a few seconds later.

Exam domain: Storage, 10%. Competency: storage classes and dynamic volume provisioning.

## What happens

```mermaid
sequenceDiagram
    participant U as You
    participant A as API server
    participant S as Scheduler
    participant P as Provisioner
    U->>A: Create claim with class "standard"
    U->>A: Create pod using the claim
    S->>A: Picks a node for the pod
    P->>P: Creates a disk that node can use
    P->>A: Creates the volume
    A-->>U: Claim is Bound, pod starts
```

A **provisioner** is a program that creates the real storage. Nearly all are **CSI drivers**; [a later lesson](../05_Cluster_Administration/08-CNI-CSI-and-CRI.md) explains that interface.

## Reading a StorageClass

```yaml
apiVersion: storage.k8s.io/v1
kind: StorageClass
metadata:
  name: fast
  annotations:
    storageclass.kubernetes.io/is-default-class: "true"
provisioner: ebs.csi.aws.com
parameters:
  type: gp3
reclaimPolicy: Delete
volumeBindingMode: WaitForFirstConsumer
allowVolumeExpansion: true
```

| Field | Meaning | If left out |
|---|---|---|
| `provisioner` | Which driver creates disks | Required |
| `parameters` | Settings for that driver | The driver's defaults |
| `reclaimPolicy` | What happens to a disk when its claim is deleted | `Delete` |
| `volumeBindingMode` | When to create the disk | `Immediate` |
| `allowVolumeExpansion` | Whether claims may grow | Not allowed |

`WaitForFirstConsumer` waits until a pod uses the claim, so that the disk is created where the pod can run. With `Immediate`, the disk may be created in zone A and the pod sent to zone B, where it can never start.

So a claim that is `Pending` with `WaitForFirstConsumer` is healthy. Create the pod before you start debugging.

Most fields of a StorageClass cannot be changed after creation. Delete it and create it again; existing volumes are not affected.

## Hands-on lab

### Step 1: use the default class

```bash
kubectl create namespace dyn
kubectl get storageclass
kubectl -n dyn apply -f - <<'EOF'
apiVersion: v1
kind: PersistentVolumeClaim
metadata: {name: auto}
spec:
  accessModes: [ReadWriteOnce]
  resources: {requests: {storage: 200Mi}}
EOF
sleep 3
kubectl -n dyn get pvc auto
kubectl -n dyn describe pvc auto | tail -3
```

`Pending`, with the event `WaitForFirstConsumer`. Now give it a consumer:

```bash
kubectl -n dyn apply -f - <<'EOF'
apiVersion: v1
kind: Pod
metadata: {name: user}
spec:
  containers:
  - name: c
    image: busybox:1.36
    command: [sleep, "3600"]
    volumeMounts: [{name: data, mountPath: /data}]
  volumes:
  - name: data
    persistentVolumeClaim: {claimName: auto}
EOF
kubectl -n dyn wait --for=condition=Ready pod/user --timeout=120s
kubectl -n dyn get pvc auto
kubectl get pv
```

### Step 2: a new class that is the default

```bash
kubectl apply -f - <<'EOF'
apiVersion: storage.k8s.io/v1
kind: StorageClass
metadata:
  name: keep
provisioner: rancher.io/local-path
reclaimPolicy: Retain
volumeBindingMode: WaitForFirstConsumer
EOF
kubectl annotate storageclass standard storageclass.kubernetes.io/is-default-class=false --overwrite
kubectl annotate storageclass keep storageclass.kubernetes.io/is-default-class=true
kubectl get storageclass
```

Two steps, because only one class should be the default. If two are marked, Kubernetes uses the most recently created one, which is a confusing way to find out.

### Step 3: see the reclaim policy work

```bash
kubectl -n dyn delete pod user --grace-period=0 --force
kubectl -n dyn delete pvc auto
sleep 15
kubectl get pv
```

The volume from class `standard` disappears, because its policy is `Delete`. To protect a volume that already exists, change the policy on the **volume**, not on the class:

```sh
kubectl patch pv PV_NAME -p '{"spec":{"persistentVolumeReclaimPolicy":"Retain"}}'
```

### Step 4: try to grow a claim

```bash
kubectl -n dyn apply -f - <<'EOF'
apiVersion: v1
kind: PersistentVolumeClaim
metadata: {name: grow}
spec:
  accessModes: [ReadWriteOnce]
  storageClassName: standard
  resources: {requests: {storage: 100Mi}}
---
apiVersion: v1
kind: Pod
metadata: {name: grow}
spec:
  containers: [{name: c, image: nginx:1.29, volumeMounts: [{name: d, mountPath: /d}]}]
  volumes: [{name: d, persistentVolumeClaim: {claimName: grow}}]
EOF
kubectl -n dyn wait --for=condition=Ready pod/grow --timeout=120s
kubectl -n dyn patch pvc grow -p '{"spec":{"resources":{"requests":{"storage":"300Mi"}}}}' || true
```

It is refused, because this class does not allow expansion. Where the driver supports it, you set `allowVolumeExpansion: true` on the class, edit the claim's request, and watch the claim until its capacity changes. A volume can grow but never shrink.

### Clean up

```bash
kubectl delete namespace dyn --timeout=120s
kubectl annotate storageclass standard storageclass.kubernetes.io/is-default-class=true --overwrite
kubectl delete storageclass keep
```

## Snapshots, briefly

A `VolumeSnapshot` is a copy of a volume at one moment, made through its CSI driver. A new claim can start from it with `dataSource`. The object types and the controller are add-ons, so check with `kubectl api-resources | grep -i snapshot`.

## Troubleshooting

| Event or symptom | Cause |
|---|---|
| `waiting for first consumer to be created` | Normal; create the pod |
| `storageclass.storage.k8s.io "x" not found` | Wrong class name in the claim |
| `no persistent volumes available ... and no storage class is set` | No default class and none named |
| `waiting for a volume to be created by the external provisioner` | The provisioner's pods are missing or failing; read their logs |
| `only dynamically provisioned pvc can be resized` | The class does not allow expansion, or the volume was made by hand |

## Exam-style practice

1. Create a StorageClass `slow-disk` for `rancher.io/local-path` that keeps data after a claim is deleted and waits for a pod. Create a claim `logs` of 50Mi from it in a new namespace `st`, and mount it at `/logs` in a pod `app`.

One solution:

```bash
kubectl create namespace st
kubectl apply -f - <<'EOF'
apiVersion: storage.k8s.io/v1
kind: StorageClass
metadata: {name: slow-disk}
provisioner: rancher.io/local-path
reclaimPolicy: Retain
volumeBindingMode: WaitForFirstConsumer
---
apiVersion: v1
kind: PersistentVolumeClaim
metadata: {name: logs, namespace: st}
spec:
  storageClassName: slow-disk
  accessModes: [ReadWriteOnce]
  resources: {requests: {storage: 50Mi}}
---
apiVersion: v1
kind: Pod
metadata: {name: app, namespace: st}
spec:
  containers:
  - name: app
    image: nginx:1.29
    volumeMounts: [{name: logs, mountPath: /logs}]
  volumes:
  - name: logs
    persistentVolumeClaim: {claimName: logs}
EOF
kubectl -n st wait --for=condition=Ready pod/app --timeout=120s
kubectl -n st get pvc logs
PV=$(kubectl -n st get pvc logs -o jsonpath='{.spec.volumeName}')
kubectl delete namespace st --timeout=120s
kubectl get pv "$PV"
kubectl delete pv "$PV"
kubectl delete storageclass slow-disk
```

The volume outlives its claim as `Released`, which proves the policy.

## Check yourself

1. Why is a claim `Pending` with no error, and how do you fix it?
2. How do you make a class the default?
3. Changing a class to `Retain`: does it protect existing volumes?

Answers: `WaitForFirstConsumer` waits for a pod, so create one; the annotation `storageclass.kubernetes.io/is-default-class: "true"`, removed from the old one; no, patch each PV.

Next: [RBAC and ServiceAccounts](../05_Cluster_Administration/01-RBAC-and-ServiceAccounts.md).

## Further reading

- [Storage classes](https://kubernetes.io/docs/concepts/storage/storage-classes/)
- [Dynamic volume provisioning](https://kubernetes.io/docs/concepts/storage/dynamic-provisioning/)
- [Persistent volumes, storage classes and CSI](../../Kubernetes/Volumes/Persistent-Volumes-Storage-Classes-and-CSI.md) in this notebook
