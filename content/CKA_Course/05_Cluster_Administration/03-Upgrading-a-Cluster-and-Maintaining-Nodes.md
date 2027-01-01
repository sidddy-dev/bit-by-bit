---
title: "Upgrading a cluster and maintaining nodes"
date: 2027-01-01
tags: cka, kubernetes, kubeadm, upgrade, drain, maintenance
---

A new Kubernetes version comes out about every four months and is supported for about fourteen. Upgrades are therefore routine work, and a natural exam task, because the steps must be done in the right order.

Exam domain: Cluster Architecture, Installation and Configuration, 25%. Competency: manage the lifecycle of clusters.

## Taking a node out of service

| Command | Effect |
|---|---|
| `kubectl cordon NODE` | No new pods; existing ones stay |
| `kubectl drain NODE` | Cordon, then evict the pods |
| `kubectl uncordon NODE` | Allow new pods again |

```bash
kubectl create deployment web --image=nginx:1.29 --replicas=4
kubectl rollout status deployment web --timeout=90s
kubectl drain cka-worker --ignore-daemonsets --delete-emptydir-data --timeout=120s
kubectl get nodes
kubectl get pods -l app=web -o wide
kubectl uncordon cka-worker
kubectl get pods -l app=web -o wide
kubectl delete deployment web
```

After `uncordon` the pods do not come back. The scheduler places only new pods.

Drain stops and asks for a decision in some cases:

| Message mentions | Add | Meaning |
|---|---|---|
| DaemonSet-managed pods | `--ignore-daemonsets` | Leave them; they would return at once |
| Pods with local storage | `--delete-emptydir-data` | Accept losing `emptyDir` data |
| Pods that declare no controller | `--force` | Accept losing bare pods for good |
| "Cannot evict pod as it would violate the pod's disruption budget" | Nothing | Add replicas or relax the budget; drain keeps trying |

## The version rules

| Component | Compared with the API server |
|---|---|
| `kubelet`, `kube-proxy` | Never newer; up to three minor versions older |
| `kube-controller-manager`, `kube-scheduler` | Never newer; up to one older |
| `kubectl` | One newer or older |
| Several API servers | Within one of each other |

Two consequences:

- **Control plane first, then workers.**
- **One minor version at a time**: 1.36 to 1.37, never 1.35 to 1.37.

## The order

```mermaid
flowchart TB
    A["Point the package repository at the new version"] --> B["First control plane node: upgrade kubeadm"]
    B --> C["kubeadm upgrade plan, then apply"]
    C --> D["Drain it, upgrade kubelet and kubectl, restart kubelet, uncordon"]
    D --> E["Other control plane nodes: the same, with kubeadm upgrade node"]
    E --> F["Each worker: kubeadm, upgrade node, drain, kubelet, uncordon"]
```

Before a real upgrade, back up [etcd](04-etcd-Backup-and-Restore.md) and read the release notes for removed APIs.

## Lab B: upgrade v1.36 to v1.37

This continues [the kubeadm lab](02-Installing-a-Cluster-with-kubeadm.md). In the exam the commands are the same, with `sudo`, after `ssh`.

### Step 1: the first control plane node

Open a shell with `docker exec -it cp1 bash`. The lab image has no package repository yet, so add the one for the new version:

```sh
apt-get update && apt-get install -y gpg curl ca-certificates
mkdir -p -m 755 /etc/apt/keyrings
curl -fsSL https://pkgs.k8s.io/core:/stable:/v1.37/deb/Release.key | gpg --dearmor -o /etc/apt/keyrings/kubernetes-apt-keyring.gpg
echo 'deb [signed-by=/etc/apt/keyrings/kubernetes-apt-keyring.gpg] https://pkgs.k8s.io/core:/stable:/v1.37/deb/ /' > /etc/apt/sources.list.d/kubernetes.list
apt-get update
apt-cache madison kubeadm | head -5
```

On a machine that already has the repository, you change only the version in that file, from `v1.36` to `v1.37`. If the wanted version is not in the `madison` list, that is what you forgot.

Upgrade `kubeadm`, look at the plan and apply it:

```sh
apt-mark unhold kubeadm
apt-get install -y kubeadm='1.37.4-*'
apt-mark hold kubeadm
kubeadm version
kubeadm upgrade plan
kubeadm upgrade apply v1.37.4
```

The plan lists every component with its current and target version. `apply` replaces the static pod files one by one, renews the certificates and upgrades CoreDNS and kube-proxy. In this course's test run it took about four minutes, mostly downloading images.

It ends with:

```text
[upgrade] SUCCESS! A control plane node of your cluster was upgraded to "v1.37.4".
```

Yet `kubectl get nodes` still says `v1.36.4`. **That column is the kubelet's version**, and you have not upgraded it yet.

### Step 2: the kubelet on that node

```sh
kubectl drain cp1 --ignore-daemonsets
apt-mark unhold kubelet kubectl
apt-get install -y -o Dpkg::Options::=--force-confold kubelet='1.37.4-*' kubectl='1.37.4-*'
apt-mark hold kubelet kubectl
systemctl daemon-reload
systemctl restart kubelet
kubectl uncordon cp1
kubectl get nodes
```

The `--force-confold` option keeps the existing `/etc/default/kubelet`. Without it, `apt` may stop to ask what to do about that file. Answer `N` to keep yours.

After the restart, `kubectl` may answer "connection refused" for up to a minute, because the new kubelet recreates the control plane's pods. Wait. Do not start repairing something that is not broken.

### Step 3: the worker

Drain from the control plane:

```sh
kubectl drain w1 --ignore-daemonsets --delete-emptydir-data
```

Then on the worker, `docker exec -it w1 bash`, add the repository as in step 1, and:

```sh
apt-get install -y kubeadm='1.37.4-*'
kubeadm upgrade node
apt-get install -y -o Dpkg::Options::=--force-confold kubelet='1.37.4-*' kubectl='1.37.4-*'
systemctl daemon-reload
systemctl restart kubelet
```

Back on the control plane:

```sh
kubectl uncordon w1
kubectl get nodes
```

Both nodes are `Ready` on `v1.37.4`.

`kubeadm upgrade apply` is used **once per cluster**, on the first control plane node. Everywhere else it is `kubeadm upgrade node`.

## Joining a new worker that is too old

A common variation: "this node runs an older version; bring it to the cluster's version and join it". Upgrade its `kubeadm`, `kubelet` and `kubectl` packages first, restart the kubelet, then use the join command from `kubeadm token create --print-join-command`. There is no `kubeadm upgrade node`, because the node is not part of the cluster yet.

## Changing cluster settings later

- Control plane flags: edit the files in `/etc/kubernetes/manifests`.
- One node's kubelet: edit `/var/lib/kubelet/config.yaml`, then `systemctl restart kubelet`.
- To make a change last through upgrades, also update it in the ConfigMaps `kubeadm-config` and `kubelet-config` in `kube-system`, because upgrades write the files again from there.

## Troubleshooting

| Symptom | Cause |
|---|---|
| The new version is not offered by `apt` | The repository file still names the old minor version |
| "Specified version to upgrade to is higher than the kubeadm version" | Upgrade the `kubeadm` package first |
| The node still shows the old version | The kubelet package or its restart was missed |
| `SchedulingDisabled` afterwards | You forgot `uncordon` |
| Drain never ends | A disruption budget, or a bare pod |
| Upgrade was interrupted | Run it again; it is safe to repeat. Backups are in `/etc/kubernetes/tmp` |

## Check yourself

1. Why control plane first?
2. Which command upgrades a worker's configuration?
3. `kubectl get nodes` shows the old version after `upgrade apply`. Is something wrong?

Answers: the kubelet must never be newer than the API server; `kubeadm upgrade node`; no, that column shows the kubelet, which you upgrade next.

Next: [etcd backup and restore](04-etcd-Backup-and-Restore.md).

## Further reading

- [Upgrading kubeadm clusters](https://kubernetes.io/docs/tasks/administer-cluster/kubeadm/kubeadm-upgrade/)
- [Upgrading Linux nodes](https://kubernetes.io/docs/tasks/administer-cluster/kubeadm/upgrading-linux-nodes/)
- [Version skew policy](https://kubernetes.io/releases/version-skew-policy/)
- [Cluster upgrades and node draining](../../Kubernetes/Operations/Cluster-Upgrades-Node-Draining-and-Multi-Tenancy.md) in this notebook
