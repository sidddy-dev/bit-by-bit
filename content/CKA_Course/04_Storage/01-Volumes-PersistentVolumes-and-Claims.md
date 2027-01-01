---
title: "Volumes, PersistentVolumes and claims"
date: 2027-01-01
tags: cka, kubernetes, storage, persistentvolume, pvc
---

A container's files vanish when it restarts. For a web server that is fine. For a database it is a disaster. Storage in Kubernetes is about where data lives, and who is responsible for it.

Exam domain: Storage, 10%. Competencies: volume types, access modes, reclaim policies, PersistentVolumes and claims.

## Volumes that belong to a pod

| Type | Lives as long as | Use |
|---|---|---|
| `emptyDir` | The pod | Scratch space, sharing between containers |
| `emptyDir` with `medium: Memory` | The pod | The same, in memory, counted against the memory limit |
| `configMap`, `secret` | The object | Settings and credentials |
| `projected` | Its sources | Several sources in one folder |
| `hostPath` | The node | Reading node files; avoid for applications |
| `image` | The image | Read-only files from a container image |

`emptyDir` survives a container restart but not the deletion of the pod.

## Volumes that outlive a pod

Three objects separate the parts:

```mermaid
flowchart LR
    P["Pod"] -->|names| C["PersistentVolumeClaim: I need 1Gi"]
    C -->|bound to| V["PersistentVolume: a real 1Gi disk"]
    S["StorageClass: how to make disks"] -.->|creates| V
```

- A **PersistentVolume** (PV) is a piece of real storage. It is not in a namespace.
- A **PersistentVolumeClaim** (PVC) is a request for storage. It is in a namespace, and pods use it by name.
- A **StorageClass** creates PVs on demand. That is the [next lesson](02-StorageClasses-and-Dynamic-Provisioning.md).

This lesson does it by hand, called **static provisioning**.

## How a claim finds a volume

A claim binds to a volume when all of these fit:

1. `storageClassName` is equal on both.
2. The volume has at least the requested size.
3. The volume offers the requested access modes.
4. The volume's labels match the claim's `selector`, if there is one.
5. The volume is `Available`.

Binding is one to one. A 1Gi claim bound to a 10Gi volume takes all of it.

### Access modes

| Mode | Short | Meaning |
|---|---|---|
| `ReadWriteOnce` | RWO | Read and write from **one node** |
| `ReadOnlyMany` | ROX | Read from many nodes |
| `ReadWriteMany` | RWX | Read and write from many nodes |
| `ReadWriteOncePod` | RWOP | Read and write from one pod only |

RWO is about nodes, not pods: two pods on the same node can share it. Most cloud disks are RWO only. RWX needs a shared file system such as NFS.

### Reclaim policies

What happens to the volume when its claim is deleted:

| Policy | Result |
|---|---|
| `Retain` | The volume and data stay, and the volume becomes `Released` |
| `Delete` | The volume and the real disk are deleted |

`Recycle` exists in old material and is deprecated. Volumes you create by hand default to `Retain`; volumes made by a StorageClass default to `Delete`.

## Hands-on lab

### Step 1: a volume, a claim and a pod

```bash
kubectl create namespace store
docker exec cka-worker mkdir -p /mnt/data
kubectl apply -f - <<'EOF'
apiVersion: v1
kind: PersistentVolume
metadata:
  name: manual-pv
  labels: {type: manual}
spec:
  capacity: {storage: 1Gi}
  accessModes: [ReadWriteOnce]
  persistentVolumeReclaimPolicy: Retain
  storageClassName: manual
  hostPath: {path: /mnt/data}
  nodeAffinity:
    required:
      nodeSelectorTerms:
      - matchExpressions:
        - {key: kubernetes.io/hostname, operator: In, values: [cka-worker]}
EOF
kubectl -n store apply -f - <<'EOF'
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: manual-pvc
spec:
  accessModes: [ReadWriteOnce]
  storageClassName: manual
  resources: {requests: {storage: 500Mi}}
---
apiVersion: v1
kind: Pod
metadata:
  name: writer
spec:
  containers:
  - name: c
    image: busybox:1.36
    command: [sleep, "3600"]
    volumeMounts:
    - {name: data, mountPath: /data}
  volumes:
  - name: data
    persistentVolumeClaim: {claimName: manual-pvc}
EOF
kubectl -n store wait --for=condition=Ready pod/writer --timeout=90s
kubectl get pv manual-pv
kubectl -n store get pvc manual-pvc
kubectl -n store get pod writer -o wide
```

The claim asked for 500Mi and shows 1Gi, the size of the volume it got. The pod runs on `cka-worker`, because the volume's `nodeAffinity` says its data is there.

### Step 2: data survives the pod

```bash
kubectl -n store exec writer -- sh -c 'echo important > /data/file'
kubectl -n store delete pod writer --grace-period=0 --force
docker exec cka-worker cat /mnt/data/file
```

### Step 3: a released volume

```bash
kubectl -n store delete pvc manual-pvc
sleep 2
kubectl get pv manual-pv
```

It says `Released`, not `Available`. The volume still remembers its old claim, so that another team does not receive your data. A new claim would stay `Pending`. To use the volume again, remove that memory:

```bash
kubectl patch pv manual-pv --type=json -p '[{"op":"remove","path":"/spec/claimRef"}]'
sleep 2
kubectl get pv manual-pv
```

It is `Available`, with the old data still on it. This is a natural recovery task: "a deployment was deleted, its volume was kept, bring it back without losing data". Free the volume, create a claim that matches it, and point the workload at the claim.

### Step 4: tie a claim to one volume

```bash
kubectl -n store apply -f - <<'EOF'
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: chosen
spec:
  accessModes: [ReadWriteOnce]
  storageClassName: manual
  volumeName: manual-pv
  resources: {requests: {storage: 1Gi}}
EOF
sleep 5
kubectl -n store get pvc chosen
```

### Step 5: a claim that cannot bind

```bash
kubectl -n store apply -f - <<'EOF'
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: impossible
spec:
  accessModes: [ReadWriteMany]
  storageClassName: manual
  resources: {requests: {storage: 5Gi}}
EOF
sleep 5
kubectl -n store get pvc impossible
kubectl -n store describe pvc impossible | tail -4
```

The event names the class `manual` and says that it cannot be found, because no volume fits and no such StorageClass exists to create one. Compare size, mode and class yourself, as the event does not tell you which one is wrong.

### Clean up

```bash
kubectl delete namespace store --timeout=120s
kubectl delete pv manual-pv
docker exec cka-worker rm -rf /mnt/data
```

## An empty class is not a missing class

| In the claim | Meaning |
|---|---|
| `storageClassName: fast` | Only volumes of class `fast` |
| `storageClassName: ""` | Only volumes with no class; never create one |
| Field left out | Use the cluster's default StorageClass |

This catches people doing static provisioning in a cluster with a default class. Leave the field out and you get a new empty disk instead of your prepared one.

## Troubleshooting

| Symptom | Likely cause |
|---|---|
| Claim `Pending` | Class, size or access mode does not match; or it waits for a pod |
| Pod `Pending`, "unbound immediate PersistentVolumeClaims" | Fix the claim first |
| Pod `Pending`, "volume node affinity conflict" | The data is on a node or in a zone where the pod may not run |
| `ContainerCreating`, `FailedMount` or `FailedAttachVolume` | The disk is still attached to another node, or the path or driver is wrong |
| Claim or volume stuck in `Terminating` | A pod still uses it. Delete the pod; do not remove finalizers |
| "Permission denied" when writing | Set `fsGroup` in the pod's `securityContext` |

## Common mistakes

| Mistake | Result |
|---|---|
| Naming the PV in the pod | Pods name claims, not volumes |
| Claim in another namespace | The pod cannot find it |
| Different `storageClassName` on each side | Never binds |
| Expecting `hostPath` data to follow the pod | It stays on the first node |

## Check yourself

1. Two pods on one node use the same RWO claim. Does it work?
2. A volume is `Released`. How do you use it again?
3. Which of PV and PVC belongs to a namespace?

Answers: yes, RWO limits nodes, not pods; remove `spec.claimRef`; the PVC.

Next: [StorageClasses and dynamic provisioning](02-StorageClasses-and-Dynamic-Provisioning.md).

## Further reading

- [Persistent volumes](https://kubernetes.io/docs/concepts/storage/persistent-volumes/)
- [Configure a pod to use a PersistentVolume](https://kubernetes.io/docs/tutorials/configuration/configure-persistent-volume-storage/), the page with YAML worth copying
- [Volumes](https://kubernetes.io/docs/concepts/storage/volumes/)
