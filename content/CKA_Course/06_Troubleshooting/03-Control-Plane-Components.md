---
title: "Control plane components"
date: 2027-01-01
tags: cka, kubernetes, troubleshooting, apiserver, etcd, control-plane
---

You type `kubectl get pods` and see `The connection to the server was refused`. Your main tool is gone. This lesson is about working without it.

Exam domain: Troubleshooting, 30%. Competency: troubleshoot cluster components.

## Which component is it?

| Symptom | Suspect |
|---|---|
| `kubectl` is refused or times out | API server, or etcd behind it |
| New pods `Pending`, with no events | Scheduler |
| Scaling does nothing; deleted pods are not replaced | Controller manager |
| `kubectl logs` and `exec` fail, everything else works | The API server cannot reach the kubelet, port 10250 |
| Everything is slow, with `etcdserver: request timed out` | etcd: a slow disk or a lost majority |

```sh
kubectl -n kube-system get pods
kubectl get --raw='/readyz?verbose'
```

The second prints the API server's own list of checks. `kubectl get componentstatuses` is deprecated, so do not rely on it.

## Working without kubectl

On the control plane node:

```sh
crictl ps -a
crictl logs CONTAINER_ID
ls /var/log/pods/
tail /var/log/containers/kube-apiserver-*.log
journalctl -u kubelet --no-pager | tail -30
```

The order of thought:

```mermaid
flowchart TB
    A["Is the kubelet running?"] -->|no| K["Repair the kubelet first"]
    A -->|yes| B["Does crictl ps -a list the container?"]
    B -->|no| C["The manifest is invalid or missing: read the kubelet's log"]
    B -->|"yes, Exited"| D["A flag or file is wrong: read crictl logs"]
    B -->|"yes, Running"| E["Wrong address, port or certificate, or etcd is unhealthy"]
```

If the container **does not exist**, the YAML itself is broken, and the kubelet's log says so. If it **exists and exited**, the program started and disliked something, and its own log says what.

## Editing static pods safely

1. Copy the file somewhere **outside** `/etc/kubernetes/manifests`.
2. Edit the original and save. The kubelet notices within about 20 seconds, and the old container may take another 30 to stop.
3. Watch with `watch crictl ps`.
4. If nothing happens after a minute, move the file out, wait until the container is gone, and move it back. Or restart the kubelet.

## Lab: break the control plane

Use a throwaway cluster. Remember that `kubectl` will stop working. Try to find each cause yourself first.

### Fault 1: a wrong flag

```bash
docker exec cka-control-plane sh -c 'cp /etc/kubernetes/manifests/kube-apiserver.yaml /root/kube-apiserver.bak && sed -i "s#- --secure-port=6443#- --secure-port=6443\n    - --no-such-flag=1#" /etc/kubernetes/manifests/kube-apiserver.yaml'
sleep 40
kubectl get nodes --request-timeout=5s || true
docker exec cka-control-plane crictl ps -a --name kube-apiserver
docker exec cka-control-plane sh -c 'crictl logs $(crictl ps -a --name kube-apiserver -q | head -1) 2>&1 | tail -2'
```

`unknown flag: --no-such-flag`. Repair and wait:

```bash
docker exec cka-control-plane sh -c 'cp /root/kube-apiserver.bak /etc/kubernetes/manifests/kube-apiserver.yaml'
for i in $(seq 40); do kubectl get --raw /readyz >/dev/null 2>&1 && break; sleep 3; done
kubectl get nodes
```

### Fault 2: broken YAML

```bash
docker exec cka-control-plane sh -c 'sed -i "s#^kind: Pod#kind Pod#" /etc/kubernetes/manifests/kube-apiserver.yaml'
sleep 75
docker exec cka-control-plane crictl ps --name kube-apiserver
docker exec cka-control-plane sh -c 'journalctl -u kubelet --no-pager | grep -i "manifests" | tail -1' | cut -c1-300
```

There is no container to ask, so the kubelet's log is the only witness. Note the delay: the old container kept running for about 50 seconds in the test run, because the kubelet checks the folder every 20 seconds and then stops the pod politely. A cluster can therefore look healthy just after somebody has broken a file. Repair:

```bash
docker exec cka-control-plane sh -c 'cp /root/kube-apiserver.bak /etc/kubernetes/manifests/kube-apiserver.yaml'
for i in $(seq 40); do kubectl get --raw /readyz >/dev/null 2>&1 && break; sleep 3; done
kubectl get nodes
```

### Fault 3: the API server cannot reach etcd

```bash
docker exec cka-control-plane sh -c 'sed -i "s#127.0.0.1:2379#127.0.0.1:2389#" /etc/kubernetes/manifests/kube-apiserver.yaml'
sleep 60
docker exec cka-control-plane crictl ps -a --name 'kube-apiserver|etcd'
docker exec cka-control-plane sh -c 'crictl logs $(crictl ps -a --name kube-apiserver -q | head -1) 2>&1 | grep -E "2389" | tail -1' | cut -c1-300
```

etcd is running and healthy, but the API server calls the wrong port. etcd's client port is 2379, and 2380 is for members talking to each other. Mixing them up is a classic fault. Repair:

```bash
docker exec cka-control-plane sh -c 'cp /root/kube-apiserver.bak /etc/kubernetes/manifests/kube-apiserver.yaml'
for i in $(seq 60); do kubectl get --raw /readyz >/dev/null 2>&1 && break; sleep 3; done
kubectl get nodes
```

### Fault 4: a component that is quietly missing

```bash
docker exec cka-control-plane sh -c 'cp /etc/kubernetes/manifests/kube-controller-manager.yaml /root/kcm.bak && sed -i "s#controller-manager.conf#controller-manger.conf#" /etc/kubernetes/manifests/kube-controller-manager.yaml'
sleep 45
kubectl create deployment lost --image=nginx:1.29
sleep 5
kubectl get deployment,replicaset,pods -l app=lost
kubectl -n kube-system get pods | grep controller-manager
```

A deployment with no ReplicaSet points at the controller manager. Its pod may be missing, stuck or restarting; look at its events and logs. Repair:

```bash
docker exec cka-control-plane sh -c 'cp /root/kcm.bak /etc/kubernetes/manifests/kube-controller-manager.yaml'
kubectl wait --for=condition=Available deployment/lost --timeout=180s
kubectl delete deployment lost
docker exec cka-control-plane rm -f /root/kcm.bak /root/kube-apiserver.bak
```

## Common faults and their messages

| Component | Message | Cause |
|---|---|---|
| API server | `connection refused` to `127.0.0.1:2379` | etcd is down, or the port in `--etcd-servers` is wrong |
| API server | `open /etc/kubernetes/pki/...: no such file or directory` | Wrong certificate path, or the volume is not mounted |
| API server | `unknown flag` | A typing error |
| API server | Container never appears | YAML is invalid; see the kubelet's log |
| API server | Killed again and again, with no error of its own | The liveness probe's port or address is wrong, or the node is too small |
| Scheduler, controller manager | `stat ...conf: no such file or directory` | Wrong kubeconfig path |
| etcd | `permission denied`, or starts empty | Wrong data folder or owner |
| Any | `x509: certificate has expired` | [Renew the certificates](../05_Cluster_Administration/05-Certificates-and-kubeconfig.md) |
| Any | Cannot be scheduled or started, `Insufficient cpu` or `OutOfcpu` | Requests in the manifest are larger than the node |

A cluster moved to a new machine or address often shows several of these together: `--etcd-servers` in the API server's manifest, then the addresses in the kubeconfig files. Repair one, look again, and continue.

## Check yourself

1. `kubectl` is refused, and `crictl ps -a` shows no API server container. Where is the reason?
2. Deployments produce no pods. Which component is at fault?
3. Which etcd port does the API server use?

Answers: in the kubelet's log, because the manifest cannot be read; the controller manager; 2379.

Next: [Services, DNS and networking](04-Services-DNS-and-Networking.md).

## Further reading

- [Troubleshooting clusters](https://kubernetes.io/docs/tasks/debug/debug-cluster/)
- [Troubleshooting kubectl](https://kubernetes.io/docs/tasks/debug/debug-cluster/troubleshoot-kubectl/)
- [Troubleshooting kubeadm](https://kubernetes.io/docs/setup/production-environment/tools/kubeadm/troubleshooting-kubeadm/)
