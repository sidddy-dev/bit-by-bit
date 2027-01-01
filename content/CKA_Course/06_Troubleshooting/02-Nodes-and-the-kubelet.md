---
title: "Nodes and the kubelet"
date: 2027-01-01
tags: cka, kubernetes, troubleshooting, kubelet, nodes, systemd
---

`kubectl get nodes` shows one node as `NotReady`. This is a very likely exam task, and it is nearly always the kubelet.

Exam domain: Troubleshooting, 30%. Competency: troubleshoot clusters and nodes.

## What NotReady means

Each kubelet reports to the API server every few seconds. If the reports stop for about 50 seconds, the node is marked `Unknown`. If the kubelet reports a problem itself, the node is `False`.

```sh
kubectl describe node NODE
```

| `Ready` condition | Meaning |
|---|---|
| `Unknown`, "Kubelet stopped posting node status" | The kubelet is dead or cut off. Go to the node |
| `False`, "container runtime is down" | The kubelet works; containerd does not |
| `False`, "network plugin not ready" | The network plugin is missing or failing |

The other conditions warn about space: `MemoryPressure`, `DiskPressure` and `PIDPressure`. When one is true, the node gets a taint and pods may be evicted.

After about five minutes of `NotReady`, pods on the node are replaced elsewhere if a controller owns them.

## The routine on the node

```sh
ssh NODE
sudo -i
systemctl status kubelet
journalctl -u kubelet --no-pager | tail -30
systemctl status containerd
```

`systemctl status` gives one of three answers:

| State | Next step |
|---|---|
| `inactive (dead)` | Somebody stopped it. `systemctl enable --now kubelet` |
| `activating (auto-restart)`, or failing repeatedly | It cannot start. Read `journalctl`; a setting is wrong |
| `active (running)` | It runs but has another problem: certificates, the API server's address, the runtime |

Always enable as well as start: `start` acts now, and `enable` makes it start after a reboot. A task that says "make sure the change is permanent" is about this.

### The kubelet's files

| File | Contains |
|---|---|
| `/var/lib/kubelet/config.yaml` | Main settings: `clientCAFile`, `staticPodPath`, `cgroupDriver`, `clusterDNS` |
| `/etc/kubernetes/kubelet.conf` | API server address and client certificate |
| `/var/lib/kubelet/kubeadm-flags.env` | Extra flags from kubeadm |
| `/usr/lib/systemd/system/kubelet.service.d/10-kubeadm.conf` | How systemd starts it; on some systems under `/etc/systemd/system` |

`systemctl cat kubelet` prints the unit and all its additions, with their paths. It saves you from remembering the last line.

After editing a unit file, run `systemctl daemon-reload` and then restart. After editing `config.yaml`, a restart is enough.

## Lab: break a node three ways

For each one: break it, wait, find the cause with the routine above, and repair it. Look at the answers only afterwards.

### Fault 1

```bash
docker exec cka-worker systemctl disable --now kubelet
sleep 60
kubectl get nodes
kubectl describe node cka-worker | grep -E '^  Ready' | cut -c1-160
docker exec cka-worker systemctl is-active kubelet || true
```

Repair:

```bash
docker exec cka-worker systemctl enable --now kubelet
kubectl wait --for=condition=Ready node/cka-worker --timeout=90s
```

### Fault 2

```bash
docker exec cka-worker sh -c 'cp /var/lib/kubelet/config.yaml /root/config.bak && sed -i "s#/etc/kubernetes/pki/ca.crt#/etc/kubernetes/pki/wrong.crt#" /var/lib/kubelet/config.yaml && systemctl restart kubelet'
sleep 60
kubectl get nodes
docker exec cka-worker sh -c 'journalctl -u kubelet --no-pager | grep "command failed" | tail -1' | cut -c1-300
```

The log names the missing file. Repair:

```bash
docker exec cka-worker sh -c 'sed -i "s#wrong.crt#ca.crt#" /var/lib/kubelet/config.yaml && systemctl restart kubelet'
kubectl wait --for=condition=Ready node/cka-worker --timeout=90s
```

### Fault 3

```bash
docker exec cka-worker sh -c 'cp /etc/kubernetes/kubelet.conf /root/kubelet.conf.bak && sed -i "s#:6443#:6553#" /etc/kubernetes/kubelet.conf && systemctl restart kubelet'
sleep 60
kubectl get nodes
docker exec cka-worker systemctl is-active kubelet
docker exec cka-worker sh -c 'journalctl -u kubelet --no-pager -n 200 | grep -i "connection refused" | tail -1' | cut -c1-300
```

This one is trickier: the service is `active`, and only the log shows that it is calling the wrong port. Find the right address in another node's file, or with `kubectl cluster-info`. Repair:

```bash
docker exec cka-worker sh -c 'sed -i "s#:6553#:6443#" /etc/kubernetes/kubelet.conf && systemctl restart kubelet'
kubectl wait --for=condition=Ready node/cka-worker --timeout=90s
docker exec cka-worker rm -f /root/config.bak /root/kubelet.conf.bak
```

## Reading journalctl well

```sh
journalctl -u kubelet -n 50 --no-pager
journalctl -u kubelet --since '5 min ago' --no-pager | grep -iE 'error|fail'
journalctl -u kubelet -f
```

The kubelet writes a lot, and one failure causes many later errors. When it fails at start, look for the last line with `command failed`. That is the cause, and the rest is noise.

| The log says | Repair |
|---|---|
| `failed to load Kubelet config file ... no such file` | Wrong `--config` path, or the node never joined |
| `unable to load client CA file` | Wrong `clientCAFile` in `config.yaml` |
| `strict decoding error: unknown field` | A typing error in `config.yaml` |
| `running with swap on is not supported` | `swapoff -a`, and the entry in `/etc/fstab` |
| `failed to validate runtime service` or `connection refused` on `containerd.sock` | Start containerd, or correct the socket path |
| `x509: certificate has expired` | Renew it, or join the node again |
| `node "x" not found` | The node's name does not match, or it was deleted |
| `status=203/EXEC` in `systemctl status` | systemd cannot find the kubelet's program; the path in the unit is wrong |

## Disk and memory pressure

```sh
df -h /var/lib/kubelet /var/lib/containerd
df -i /var/lib/kubelet
crictl rmi --prune
journalctl --vacuum-size=200M
free -m
```

When the disk fills, the kubelet deletes unused images and then evicts pods. `df -i` checks inodes: a disk full of tiny files can be "full" with free space left.

## Getting on a node without ssh

```sh
kubectl debug node/NODE -it --image=busybox:1.36
chroot /host
```

This starts a pod on that node with the node's disk at `/host`. It needs a working kubelet, so it does not help when the kubelet is dead. Delete the debug pod afterwards.

## Check yourself

1. The node is `Unknown`. Which two commands do you run first on the node?
2. You started the kubelet, and after a reboot the node is `NotReady` again. What did you miss?
3. The kubelet is `active`, but the node is `NotReady`. Name three possible causes.

Answers: `systemctl status kubelet` and `journalctl -u kubelet`; `systemctl enable kubelet`; containerd is down, the network plugin is not ready, or the kubelet cannot reach the API server or log in to it.

Next: [control plane components](03-Control-Plane-Components.md).

## Further reading

- [Troubleshooting clusters](https://kubernetes.io/docs/tasks/debug/debug-cluster/)
- [Node status](https://kubernetes.io/docs/reference/node/node-status/)
- [Node-pressure eviction](https://kubernetes.io/docs/concepts/scheduling-eviction/node-pressure-eviction/)
- [systemd services](../../Linux/Systemd-Services-Restarts-Timers-and-Resource-Limits.md) in this notebook
