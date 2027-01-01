---
title: "Installing a cluster with kubeadm"
date: 2027-01-01
tags: cka, kubernetes, kubeadm, installation, containerd
---

Somebody hands you two empty Linux machines and says "make a cluster". `kubeadm` does most of it in two commands, but only if the machines are ready. Preparing them is where people get stuck.

Exam domain: Cluster Architecture, Installation and Configuration, 25%. Competencies: prepare the infrastructure, and create clusters with kubeadm.

## What kubeadm does, and what it does not

| kubeadm does | You do |
|---|---|
| Checks the machine | Prepare the machine |
| Creates certificates and kubeconfig files | Install a container runtime |
| Writes the control plane's static pod files | Install `kubeadm`, `kubelet` and `kubectl` |
| Installs CoreDNS and kube-proxy | Install a network plugin |
| Prints the command for other nodes to join | Run it on each worker |

## Preparing a real machine

Do this on **every** node. The commands are for Ubuntu or Debian.

### Requirements

- 2 GB of memory or more, and 2 CPUs for a control plane node.
- A unique hostname, MAC address and `product_uuid` on each machine.
- All machines can reach each other.
- cgroup v2. From v1.35 the kubelet refuses to start on cgroup v1 unless you override it. Check with `stat -fc %T /sys/fs/cgroup`, which should print `cgroup2fs`.

Ports that must be open:

| Node | Port | Used by |
|---|---|---|
| Control plane | 6443 | API server |
| Control plane | 2379 to 2380 | etcd |
| Every node | 10250 | kubelet |
| Control plane | 10257, 10259 | Controller manager, scheduler |
| Every node | 10256 | kube-proxy health check |
| Workers | 30000 to 32767 | NodePort Services |

The network plugin needs its own ports as well.

### Step 1: swap

The kubelet does not start when swap is on, unless you configure it to:

```sh
sudo swapoff -a
sudo sed -i '/\sswap\s/ s/^/#/' /etc/fstab
```

The first line acts now. The second keeps swap off after a reboot, and is the half people forget.

### Step 2: IP forwarding

A node passes packets on for its pods, so the kernel must allow forwarding:

```sh
cat <<EOF | sudo tee /etc/sysctl.d/k8s.conf
net.ipv4.ip_forward = 1
EOF
sudo sysctl --system
sysctl net.ipv4.ip_forward
```

`sysctl` settings are kernel options. A file in `/etc/sysctl.d` makes them last. An exam task may list several values to set; the method is the same for each.

Many guides also load the `overlay` and `br_netfilter` modules and set `net.bridge.bridge-nf-call-iptables`. The current Kubernetes guide asks only for forwarding, but some network plugins need the others. Read the plugin's own page:

```sh
printf 'overlay\nbr_netfilter\n' | sudo tee /etc/modules-load.d/k8s.conf
sudo modprobe overlay
sudo modprobe br_netfilter
```

### Step 3: the container runtime

```sh
sudo apt-get update
sudo apt-get install -y containerd
sudo mkdir -p /etc/containerd
containerd config default | sudo tee /etc/containerd/config.toml >/dev/null
sudo sed -i 's/SystemdCgroup = false/SystemdCgroup = true/' /etc/containerd/config.toml
sudo systemctl enable --now containerd
sudo systemctl restart containerd
```

`SystemdCgroup = true` makes containerd and the kubelet use the same **cgroup driver**, the part that manages resource limits. If they disagree, pods restart for no visible reason. After the `sed`, check that the line is really there with `grep SystemdCgroup /etc/containerd/config.toml`.

If a task gives you a `.deb` file for the runtime, install it with `sudo dpkg -i ./file.deb`, then `sudo systemctl enable --now SERVICE`.

### Step 4: the Kubernetes packages

Each minor version has its own package repository, so the version is in the address:

```sh
sudo apt-get install -y apt-transport-https ca-certificates curl gpg
sudo mkdir -p -m 755 /etc/apt/keyrings
curl -fsSL https://pkgs.k8s.io/core:/stable:/v1.37/deb/Release.key | sudo gpg --dearmor -o /etc/apt/keyrings/kubernetes-apt-keyring.gpg
echo 'deb [signed-by=/etc/apt/keyrings/kubernetes-apt-keyring.gpg] https://pkgs.k8s.io/core:/stable:/v1.37/deb/ /' | sudo tee /etc/apt/sources.list.d/kubernetes.list
sudo apt-get update
sudo apt-get install -y kubelet kubeadm kubectl
sudo apt-mark hold kubelet kubeadm kubectl
sudo systemctl enable --now kubelet
```

`hold` stops an ordinary system update from upgrading Kubernetes by surprise. If `crictl` is missing afterwards, install the `cri-tools` package from the same repository.

The kubelet now restarts every few seconds. That is normal: it has no settings until `kubeadm init` or `join` writes them.

## Creating the cluster

### On the control plane node

```sh
sudo kubeadm init --pod-network-cidr=192.168.0.0/16
mkdir -p $HOME/.kube
sudo cp -i /etc/kubernetes/admin.conf $HOME/.kube/config
sudo chown $(id -u):$(id -g) $HOME/.kube/config
```

Choose a pod range that does not overlap your machines' own network. With more than one network card, add `--apiserver-advertise-address`. If you may ever want [several control plane nodes](06-Highly-Available-Control-Planes.md), add `--control-plane-endpoint` now, because it is hard to add later.

### The network plugin

Until you install one, nodes are `NotReady` and CoreDNS is `Pending`:

```sh
kubectl apply -f https://raw.githubusercontent.com/projectcalico/calico/v3.33.1/manifests/calico.yaml
```

If the task requires network policies, choose a plugin that enforces them, such as Calico, and not Flannel alone. The plugin's pod range must agree with the one you gave to `kubeadm`.

### On each worker

Use the command that `init` printed:

```sh
sudo kubeadm join 10.0.0.10:6443 --token abcdef.0123456789abcdef --discovery-token-ca-cert-hash sha256:HASH
```

Tokens last 24 hours. To get a new full command, run this on the control plane:

```sh
kubeadm token create --print-join-command
```

That line answers a whole exam task by itself. Learn it.

## Lab B: do it on your laptop

You can practise all of this without virtual machines. The `kindest/node` image contains a small Linux with systemd, containerd, `kubeadm` and the kubelet already installed. Start it as an empty machine and run `kubeadm` yourself.

This lab begins on **v1.36**, so that you can upgrade it in the [next lesson](03-Upgrading-a-Cluster-and-Maintaining-Nodes.md). Delete or stop Lab A first if memory is short.

### Step 1: two empty machines

```sh
docker network create kubeadm-lab
for n in cp1 w1; do
  docker run -d --name $n --hostname $n --network kubeadm-lab --privileged --cgroupns=private \
    --tmpfs /tmp --tmpfs /run --volume /var --volume /lib/modules:/lib/modules:ro \
    kindest/node:v1.36.4
done
docker exec -it cp1 bash
```

### Step 2: see it fail first

Inside `cp1`:

```sh
kubeadm init --kubernetes-version v1.36.4
```

If your Docker machine has swap, as Docker Desktop does, this waits for minutes and then fails while waiting for the control plane. The real reason is in the kubelet's log, not in kubeadm's output:

```sh
journalctl -u kubelet --no-pager | grep -i 'command failed' | tail -1
```

```text
"command failed" err="failed to run Kubelet: running with swap on is not supported, please disable swap or set --fail-swap-on flag to false"
```

This is the most valuable habit of the whole topic: **when kubeadm times out, read the kubelet's log**.

### Step 3: init with a configuration file

You cannot turn swap off for your whole laptop from here, so tell the kubelet to accept it. Clear the failed attempt first:

```sh
kubeadm reset -f
cat > /root/kubeadm.yaml <<'EOF'
apiVersion: kubeadm.k8s.io/v1beta4
kind: ClusterConfiguration
kubernetesVersion: v1.36.4
networking:
  podSubnet: 192.168.0.0/16
---
apiVersion: kubelet.config.k8s.io/v1beta1
kind: KubeletConfiguration
failSwapOn: false
---
apiVersion: kubeproxy.config.k8s.io/v1alpha1
kind: KubeProxyConfiguration
conntrack:
  maxPerCore: 0
EOF
kubeadm config validate --config /root/kubeadm.yaml
kubeadm init --config /root/kubeadm.yaml
mkdir -p /root/.kube && cp /etc/kubernetes/admin.conf /root/.kube/config
kubectl get nodes
```

The kube-proxy part is needed only inside Docker, where it may not change a kernel limit. On a real machine you would leave out the last two documents. One `--config` file replaces most flags, and `kubeadm config print init-defaults` prints a starting point.

### Step 4: network plugin and worker

Still in `cp1`:

```sh
kubectl apply -f https://raw.githubusercontent.com/projectcalico/calico/v3.33.1/manifests/calico.yaml
kubeadm token create --print-join-command
exit
```

Run the printed command in the worker, then look at the result:

```sh
docker exec -it w1 kubeadm join ...
docker exec cp1 kubectl get nodes
docker exec cp1 kubectl get pods -A
```

After a few minutes for the image downloads, both nodes are `Ready` and CoreDNS runs. Keep this lab for the next three lessons.

### Clean up, when you are finished with all of them

```sh
docker rm -f -v cp1 w1
docker network rm kubeadm-lab
```

## Removing a node

```sh
kubectl drain w1 --ignore-daemonsets --delete-emptydir-data
kubectl delete node w1
```

Then, on the node itself, run `sudo kubeadm reset`. It does not remove network plugin files in `/etc/cni/net.d` or your `~/.kube/config`.

## Troubleshooting

| Message or symptom | Cause |
|---|---|
| Timeout while waiting for the control plane | The kubelet is not running; read `journalctl -u kubelet` |
| "running with swap on is not supported" | Swap |
| `/proc/sys/net/ipv4/ip_forward contents are not set to 1` | Step 2 was skipped |
| "container runtime is not running" | containerd is stopped, or its CRI plugin is disabled in `config.toml` |
| "port 6443 is in use" or "file already exists" | An earlier attempt; run `kubeadm reset` |
| Node `NotReady`, CoreDNS `Pending` | No network plugin |
| `join` hangs or says the token is invalid | Expired token, blocked port 6443 or clocks that disagree |

You can pass `--ignore-preflight-errors=...`, but fix the cause unless a task tells you to skip it.

## Check yourself

1. What do you install yourself after `kubeadm init`?
2. The join command is lost. How do you get a new one?
3. `kubeadm init` timed out. Where is the reason?

Answers: a network plugin; `kubeadm token create --print-join-command`; `journalctl -u kubelet`.

Next: [upgrading a cluster and maintaining nodes](03-Upgrading-a-Cluster-and-Maintaining-Nodes.md).

## Further reading

- [Installing kubeadm](https://kubernetes.io/docs/setup/production-environment/tools/kubeadm/install-kubeadm/)
- [Creating a cluster with kubeadm](https://kubernetes.io/docs/setup/production-environment/tools/kubeadm/create-cluster-kubeadm/)
- [Container runtimes](https://kubernetes.io/docs/setup/production-environment/container-runtimes/)
- [Ports and protocols](https://kubernetes.io/docs/reference/networking/ports-and-protocols/)
