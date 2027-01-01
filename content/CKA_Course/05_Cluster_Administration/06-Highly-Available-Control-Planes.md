---
title: "Highly available control planes"
date: 2027-01-01
tags: cka, kubernetes, high-availability, etcd, kubeadm
---

With one control plane node, a single dead disk stops all changes to your cluster. Applications keep running, but nothing heals, scales or deploys. A **highly available** (HA) control plane keeps working when a node is lost.

Exam domain: Cluster Architecture, Installation and Configuration, 25%. Competency: implement and configure a highly available control plane.

## What is duplicated, and how

```mermaid
flowchart TB
    K["kubectl and kubelets"] --> LB["Load balancer, port 6443"]
    LB --> A1["Control plane 1"]
    LB --> A2["Control plane 2"]
    LB --> A3["Control plane 3"]
    A1 --- E1[("etcd")]
    A2 --- E2[("etcd")]
    A3 --- E3[("etcd")]
    E1 --- E2
    E2 --- E3
    E1 --- E3
```

| Part | How several copies work |
|---|---|
| API server | All are active; a load balancer shares the traffic |
| Scheduler, controller manager | One is the leader; the others wait |
| etcd | All hold the data; a majority must agree on each write |

The leader is recorded in a small object called a **Lease**. If the leader stops renewing it, another copy takes over within seconds.

```bash
kubectl -n kube-system get lease kube-scheduler kube-controller-manager
```

## Why three and not two

etcd accepts a write only when a majority of members agree. That majority is the **quorum**.

| Members | Majority | Can lose |
|---|---|---|
| 1 | 1 | 0 |
| 2 | 2 | 0 |
| 3 | 2 | 1 |
| 4 | 3 | 1 |
| 5 | 3 | 2 |

Two members are worse than one: both must be alive. Even numbers add cost and no safety, so use 3 or 5.

When the majority is lost, nothing can be written. In this course's test, creating an object worked with one of three nodes stopped, and failed with two stopped. Pods that are already running carry on.

## Two layouts

| Layout | etcd runs | Good | Bad |
|---|---|---|---|
| Stacked | On the control plane nodes | Fewer machines, simple; kubeadm's default | Losing a node loses both an API server and an etcd member |
| External | On its own machines | Failures are separate | At least three more machines, and more certificates to manage |

## The steps with kubeadm

1. Create a load balancer that passes TCP port 6443 to every control plane node.
2. Initialise the first node, with the **load balancer's** address:

```sh
sudo kubeadm init --control-plane-endpoint "LB_ADDRESS:6443" --upload-certs --pod-network-cidr=192.168.0.0/16
```

After that, install the network plugin, then join each further control plane node with the longer of the two commands that `init` printed:

```sh
sudo kubeadm join LB_ADDRESS:6443 --token TOKEN --discovery-token-ca-cert-hash sha256:HASH \
  --control-plane --certificate-key KEY
```

Workers join as usual, through the load balancer.

- `--control-plane-endpoint` is written into certificates and kubeconfig files, so set it from the start, even with one node. Use a DNS name, so that the address behind it can change.
- `--upload-certs` stores the shared certificates, encrypted, in a Secret for two hours. After that, run `kubeadm init phase upload-certs --upload-certs` for a new key.
- To rebuild the full command later, add `--control-plane --certificate-key KEY` to the output of `kubeadm token create --print-join-command`.

### The load balancer

It should check the health of each API server, and pass TCP through without opening the encryption. An HAProxy example:

```text
defaults
  mode tcp
  timeout connect 5s
  timeout client 1h
  timeout server 1h
frontend api
  bind *:6443
  default_backend control
backend control
  option httpchk GET /readyz
  default-server check check-ssl verify none
  server cp1 10.0.0.11:6443
  server cp2 10.0.0.12:6443
  server cp3 10.0.0.13:6443
```

The long timeouts matter, because `kubectl logs -f` and watches keep connections open. One load balancer is itself a single point of failure. In the cloud, use the provider's. On your own hardware, run two with a shared address, for example with keepalived, or use kube-vip.

## Lab C: three control planes on your laptop

This needs about 4 GB of free memory, so stop the other labs first.

Save the HAProxy example as `haproxy.cfg`, with these two changes for Docker. Add this section, so that names are looked up again when containers start later:

```text
resolvers docker
  nameserver dns 127.0.0.11:53
```

And replace the backend's last four lines:

```text
  default-server check check-ssl verify none resolvers docker init-addr libc,none
  server ha1 ha1:6443
  server ha2 ha2:6443
  server ha3 ha3:6443
```

Start the machines:

```sh
docker network create ha-lab
docker run -d --name lb --network ha-lab -v "$PWD/haproxy.cfg:/usr/local/etc/haproxy/haproxy.cfg:ro" haproxy:3.2
for n in ha1 ha2 ha3; do
  docker run -d --name $n --hostname $n --network ha-lab --privileged --cgroupns=private \
    --tmpfs /tmp --tmpfs /run --volume /var --volume /lib/modules:/lib/modules:ro \
    kindest/node:v1.37.0
done
docker exec -it ha1 bash
```

On `ha1`, use the configuration file from [the installation lab](02-Installing-a-Cluster-with-kubeadm.md), with `kubernetesVersion: v1.37.0` and one more line under `ClusterConfiguration`:

```yaml
controlPlaneEndpoint: lb:6443
```

Then:

```sh
kubeadm init --config /root/kubeadm.yaml --upload-certs
export KUBECONFIG=/etc/kubernetes/admin.conf
kubectl apply -f https://raw.githubusercontent.com/projectcalico/calico/v3.33.1/manifests/calico.yaml
```

Run the printed control plane `join` command on `ha2`, wait for it to finish, then run it on `ha3`. Look at the etcd members from `ha1`:

```sh
kubectl get nodes
kubectl -n kube-system exec etcd-ha1 -- etcdctl --cacert=/etc/kubernetes/pki/etcd/ca.crt \
  --cert=/etc/kubernetes/pki/etcd/server.crt --key=/etc/kubernetes/pki/etcd/server.key member list -w table
```

### Break it

From your laptop, stop one node and then a second, trying a write each time:

```sh
docker stop ha3; sleep 20
docker exec ha1 kubectl --kubeconfig /etc/kubernetes/admin.conf create configmap one-down
docker stop ha2; sleep 25
docker exec ha1 kubectl --kubeconfig /etc/kubernetes/admin.conf --request-timeout=20s create configmap two-down
docker start ha2 ha3
```

The first works and the second fails. When the nodes return, the cluster recovers by itself.

### Clean up

```sh
docker rm -f -v ha1 ha2 ha3 lb
docker network rm ha-lab
```

## Removing a control plane node

Remove it from etcd too, or etcd keeps counting a dead member. `kubeadm reset`, run on the node, does this if the node still works. If the node is gone, use `etcdctl member list` and `etcdctl member remove ID`, then `kubectl delete node NAME`.

## Common mistakes

| Mistake | Result |
|---|---|
| Two control plane nodes | Losing either one stops writes |
| `init` without `--control-plane-endpoint` | More control planes cannot join without rework |
| Joining several control planes at the same moment | etcd membership changes can collide; join one at a time |
| All nodes in one zone or on one host | One failure takes them all |
| All CoreDNS pods on the first node | Restart the deployment after joining: `kubectl -n kube-system rollout restart deployment coredns` |

## Check yourself

1. How many members can a five-member etcd lose?
2. What does `--upload-certs` do, and for how long?
3. Do three schedulers schedule three times?

Answers: two; it stores the shared certificates, encrypted, for joining control planes, for two hours; no, only the leader works.

Next: [Helm and Kustomize](07-Helm-and-Kustomize.md).

## Further reading

- [Creating highly available clusters with kubeadm](https://kubernetes.io/docs/setup/production-environment/tools/kubeadm/high-availability/)
- [Options for HA topology](https://kubernetes.io/docs/setup/production-environment/tools/kubeadm/ha-topology/)
- [Load balancer considerations](https://github.com/kubernetes/kubeadm/blob/main/docs/ha-considerations.md)
