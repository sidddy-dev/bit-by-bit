---
title: "Extension interfaces: CNI, CSI and CRI"
date: 2027-01-01
tags: cka, kubernetes, cni, csi, cri, containerd, crictl
---

Kubernetes does not run containers, create networks or make disks. It defines three interfaces and lets other software do that work. When something fails at that level, knowing which interface is involved tells you which program's logs to read.

Exam domain: Cluster Architecture, Installation and Configuration, 25%. Competency: understand extension interfaces.

## The three interfaces

| Interface | For | Who calls it | Examples |
|---|---|---|---|
| **CRI**, Container Runtime Interface | Running containers | kubelet | containerd, CRI-O |
| **CNI**, Container Network Interface | Pod networking | The container runtime | Calico, Cilium, Flannel |
| **CSI**, Container Storage Interface | Volumes | kubelet and helper pods | AWS EBS, Ceph, NFS drivers |

```mermaid
sequenceDiagram
    participant K as kubelet
    participant R as Runtime, by CRI
    participant N as Network plugin, by CNI
    participant S as Storage driver, by CSI
    K->>S: Attach and mount the pod's volumes
    K->>R: Create the pod's sandbox
    R->>N: Add this sandbox to the network
    N-->>R: Address 10.244.1.7
    K->>R: Pull images, start containers
```

A **sandbox** is the pod's shared environment, held by a tiny `pause` container. Its network is set up before any of your containers start.

So where a pod is stuck tells you the interface:

| Event | Interface |
|---|---|
| `FailedCreatePodSandBox` | CNI, usually |
| `FailedMount`, `FailedAttachVolume` | CSI |
| `ErrImagePull`, `RunContainerError` | CRI, or the image itself |

## CRI

The kubelet talks to the runtime through a socket, a file used for local connections. For containerd it is `/run/containerd/containerd.sock`.

```bash
kubectl get nodes -o custom-columns=NODE:.metadata.name,RUNTIME:.status.nodeInfo.containerRuntimeVersion
docker exec cka-worker cat /etc/crictl.yaml
docker exec cka-worker crictl info | head -20
```

`crictl` talks to any CRI runtime. It is your tool when `kubectl` is not working:

| `crictl` command | Shows |
|---|---|
| `crictl ps -a` | Containers, including stopped ones |
| `crictl pods` | Sandboxes |
| `crictl logs ID` | A container's output |
| `crictl inspect ID` | Full details, including the exit code |
| `crictl images` | Images on this node |

If it complains about its endpoint, tell it where the socket is:

```sh
crictl --runtime-endpoint unix:///run/containerd/containerd.sock ps
```

`docker ps` shows nothing of Kubernetes on a containerd node. Docker Engine has needed an extra adapter, `cri-dockerd`, since v1.24.

## CNI

A network plugin has two halves: a program in `/opt/cni/bin` that sets up each pod, and an agent on each node, usually a DaemonSet, that connects the nodes.

```bash
docker exec cka-worker sh -c 'ls /etc/cni/net.d /opt/cni/bin; cat /etc/cni/net.d/*'
```

The runtime reads the first file, in alphabetical order, in `/etc/cni/net.d`. A leftover file from an earlier plugin can therefore win over the new one.

Choosing a plugin:

| Need | Consider |
|---|---|
| Network policies | Calico or Cilium; Flannel alone does not enforce them |
| The simplest setup | Flannel |
| Replacing kube-proxy, detailed visibility | Cilium |

If a task offers two plugins and mentions network policies, that is the deciding hint. Install from the given manifest, make its pod range match the cluster's, and wait for the nodes to be `Ready`. Some manifests are too large for a normal `kubectl apply`; if you see "metadata.annotations: Too long", use `kubectl create -f` or `kubectl apply --server-side -f`.

To find the cluster's pod range:

```bash
kubectl -n kube-system get configmap kubeadm-config -o yaml | grep -i subnet
```

## CSI

A driver usually has two parts: a controller that creates and attaches disks, and a DaemonSet that mounts them on each node.

```bash
kubectl get csidrivers
kubectl get csinodes
kubectl get storageclass
```

A new kind cluster lists no drivers, because its small provisioner does not use CSI. In a cloud cluster you would see one, and its name matches the `provisioner` in the StorageClass.

Old volume types built into Kubernetes, such as `awsElasticBlockStore`, have been replaced by CSI drivers.

If claims stay `Pending` with "waiting for a volume to be created", read the controller's logs. If pods stay in `ContainerCreating` with `FailedMount`, look at the driver's pod **on that node**.

## Two more interfaces worth knowing

- **Device plugins** let nodes offer hardware such as GPUs. **Dynamic Resource Allocation** is the newer, more flexible way.
- **API extension**: [CRDs](09-CRDs-and-Operators.md) add new object types, and aggregated API servers add whole APIs, as the metrics server does.

## Hands-on lab: break CRI

```bash
docker exec cka-worker2 systemctl stop containerd
sleep 60
kubectl get nodes
kubectl describe node cka-worker2 | sed -n '/^Conditions:/,/^Addresses:/p' | cut -c1-200
docker exec cka-worker2 systemctl start containerd
sleep 20
kubectl get nodes
```

The node becomes `NotReady`, and the `Ready` condition names the container runtime. The kubelet is healthy; the thing it depends on is not. Note that containers which were already running keep running.

## Check yourself

1. `kubectl` does not work. How do you see the API server's container?
2. A pod reports `FailedCreatePodSandBox`. Which interface do you suspect?
3. A CSI driver has a controller and a DaemonSet. Which one matters when a mount fails on one node?

Answers: `crictl ps -a` on the control plane node; CNI; the DaemonSet's pod on that node.

Next: [CRDs and operators](09-CRDs-and-Operators.md).

## Further reading

- [Container Runtime Interface](https://kubernetes.io/docs/concepts/containers/cri/)
- [Network plugins](https://kubernetes.io/docs/concepts/extend-kubernetes/compute-storage-net/network-plugins/)
- [Volumes and CSI](https://kubernetes.io/docs/concepts/storage/volumes/#csi)
- [Debugging nodes with crictl](https://kubernetes.io/docs/tasks/debug/debug-cluster/crictl/)
- [Container runtimes, runc, containerd and CRI](../../DevOps/Containers/Container-Runtimes-runc-containerd-and-CRI.md) in this notebook
