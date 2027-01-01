---
title: "etcd backup and restore"
date: 2027-01-01
tags: cka, kubernetes, etcd, backup, restore, disaster-recovery
---

Every object in your cluster is a record in one database, **etcd**. Lose it and the cluster forgets everything, even though the containers are still running. A backup is one command. The restore is the part to practise.

Exam domain: Cluster Architecture, Installation and Configuration, 25%, and useful for Troubleshooting. The current outline does not name etcd backup as its own line, but it belongs to managing a cluster's lifecycle, and you need etcd skills to repair a control plane.

## Two tools

| Tool | Works on | Use |
|---|---|---|
| `etcdctl` | A running etcd, over the network | Take a snapshot, check health |
| `etcdutl` | Files on disk | Inspect and restore a snapshot |

Older notes use `etcdctl snapshot restore` and `etcdctl snapshot status`. Those were deprecated in etcd 3.5 and are gone from newer versions. Kubernetes v1.37 ships etcd 3.7, where only `etcdutl` can do them. Check with `etcdctl version` on the host you are given. `ETCDCTL_API=3` is also no longer needed, but does no harm.

## Finding the certificates

etcd accepts only clients with a certificate. Do not memorise the paths; read them from its own configuration:

```bash
docker exec cka-control-plane grep -E 'cert-file|key-file|trusted-ca-file|data-dir|listen-client' /etc/kubernetes/manifests/etcd.yaml
```

| etcd's flag | `etcdctl` option |
|---|---|
| `--trusted-ca-file` | `--cacert` |
| `--cert-file` | `--cert` |
| `--key-file` | `--key` |
| `--listen-client-urls` | `--endpoints` |

Ignore the lines that start with `--peer-`; those are for etcd members talking to each other.

## Lab: back up and restore

Do this in [Lab B](02-Installing-a-Cluster-with-kubeadm.md) on `cp1`, or on `cka-control-plane` in Lab A. Open a shell on the control plane node.

### Step 1: get the tools

Exam hosts should have the tools a task needs. In the lab, copy them out of the running etcd container, so that the version matches exactly:

```sh
export KUBECONFIG=/etc/kubernetes/admin.conf
ID=$(crictl ps --name etcd -q)
cp /run/containerd/io.containerd.runtime.v2.task/k8s.io/$ID/rootfs/usr/local/bin/etcdctl /usr/local/bin/
cp /run/containerd/io.containerd.runtime.v2.task/k8s.io/$ID/rootfs/usr/local/bin/etcdutl /usr/local/bin/
etcdctl version
```

### Step 2: take the snapshot

Create a marker first, so that you can prove the restore:

```sh
kubectl create configmap before-backup
etcdctl --endpoints=https://127.0.0.1:2379 \
  --cacert=/etc/kubernetes/pki/etcd/ca.crt \
  --cert=/etc/kubernetes/pki/etcd/server.crt \
  --key=/etc/kubernetes/pki/etcd/server.key \
  snapshot save /root/snapshot.db
etcdutl snapshot status /root/snapshot.db --write-out=table
kubectl create configmap after-backup
```

Output from the test run:

```text
|   HASH   | REVISION | TOTAL KEYS | TOTAL SIZE | VERSION |
| a3cbf0a0 |     3575 |        644 |     7.6 MB |   3.7.0 |
```

### Step 3: stop the control plane

No API server may run during a restore. Move the static pod files away and wait for the containers to stop:

```sh
mkdir -p /root/stopped
mv /etc/kubernetes/manifests/*.yaml /root/stopped/
crictl ps
```

Repeat `crictl ps` until neither `etcd` nor `kube-apiserver` is listed. It took about 30 seconds in the test run.

### Step 4: restore into a new folder

```sh
etcdutl snapshot restore /root/snapshot.db --data-dir /var/lib/etcd-restored
```

A new folder is safer than the old one: `etcdutl` refuses a folder that already has data, and the old data stays available if something goes wrong.

### Step 5: point etcd at the new folder

Edit `/root/stopped/etcd.yaml`. At the bottom, change the `hostPath` of the volume called `etcd-data`:

```yaml
  volumes:
  - hostPath:
      path: /var/lib/etcd-restored
      type: DirectoryOrCreate
    name: etcd-data
```

That one line is enough. Inside the container the path is still `/var/lib/etcd`, so `--data-dir` and `mountPath` stay as they are. If you change `--data-dir` as well, you must change `mountPath` to match, and people often change only one of them.

### Step 6: start it again

```sh
mv /root/stopped/*.yaml /etc/kubernetes/manifests/
kubectl get configmap
```

`kubectl` is refused for a short time. Then `before-backup` is there and `after-backup` is gone. Everything that happened after the snapshot has been undone.

Finish by restarting the kubelet, so that it does not work from old information, and check the system pods:

```sh
systemctl restart kubelet
kubectl get pods -A
```

If this cluster will be upgraded later, also set `etcd.local.dataDir` in the `kubeadm-config` ConfigMap. Otherwise the next upgrade writes a manifest with the old folder.

### Break it

Change only `--data-dir` in the manifest and not the mount. What does `crictl logs` show for etcd, and is your data there?

## With several control plane nodes

A restore starts a new etcd cluster. Every member must be restored from the same snapshot, each with its own `--name`, `--initial-cluster` and `--initial-advertise-peer-urls`. Read the etcd recovery guide rather than relying on memory.

If only **one** member of three is lost, do not restore. Remove the dead member and join a new node, and etcd copies the data itself.

## Checking health

```sh
etcdctl --endpoints=https://127.0.0.1:2379 --cacert=/etc/kubernetes/pki/etcd/ca.crt \
  --cert=/etc/kubernetes/pki/etcd/server.crt --key=/etc/kubernetes/pki/etcd/server.key endpoint health
```

Use `member list` for the members, and `endpoint status --cluster --write-out=table` for sizes and the leader. In clusters where etcd is a normal system service instead of a static pod, look at `systemctl cat etcd` for the flags, and make sure the restored folder belongs to the `etcd` user.

## Common mistakes

| Mistake | Result |
|---|---|
| Using the `peer` certificates or the main cluster's `ca.crt` | Connection refused with a certificate error |
| Restoring while the API server runs | Components keep working from old data |
| Saving the snapshot in `/var/lib/etcd` only | It is lost with the disk |
| Leaving a copy of `etcd.yaml` in the manifests folder | Two etcd pods compete |
| Never testing a restore | You find out it fails on the worst day |

A snapshot contains every Secret. Store it encrypted and limit who can read it.

A snapshot does not contain what is inside your PersistentVolumes. Those need their own backups.

## Check yourself

1. Which tool restores a snapshot in etcd 3.7?
2. After a restore, which line of `etcd.yaml` do you change?
3. Where do you find the certificate paths?

Answers: `etcdutl`; the `hostPath` of the `etcd-data` volume; in `/etc/kubernetes/manifests/etcd.yaml`.

Next: [certificates and kubeconfig](05-Certificates-and-kubeconfig.md).

## Further reading

- [Operating etcd clusters for Kubernetes](https://kubernetes.io/docs/tasks/administer-cluster/configure-upgrade-etcd/)
- [etcd disaster recovery](https://etcd.io/docs/current/op-guide/recovery/)
