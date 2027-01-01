---
title: "How pods connect"
date: 2027-01-01
tags: cka, kubernetes, networking, pods, cni
---

Pod A on one machine opens a connection to `10.244.2.7`, a pod on another machine, and it just works. No port mapping and no address translation. Someone arranged that, and when it breaks you need to know who.

Exam domain: Services and Networking, 20%. Competency: connectivity between pods.

## The rules Kubernetes sets

1. Every pod gets its own IP address.
2. Every pod can reach every other pod, on any node, without address translation.
3. Programs on a node, such as the kubelet, can reach the pods on that node.

Kubernetes states these rules but does not carry them out. A **network plugin** does, through a standard called the **Container Network Interface** (CNI). Calico, Cilium and Flannel are common ones. kind uses its own, called kindnet.

## Three separate address ranges

| Range | Set by | Example in this lab |
|---|---|---|
| Nodes | Your network | `172.18.0.0/16` |
| Pods | `--pod-network-cidr` in kubeadm, or the plugin | `10.244.0.0/16` |
| Services | `--service-cluster-ip-range` on the API server | `10.96.0.0/16` |

They must not overlap with each other or with your company's networks. A pod range that overlaps the node range gives odd, partial failures.

```bash
kubectl get nodes -o custom-columns=NODE:.metadata.name,NODE_IP:.status.addresses[0].address,POD_RANGE:.spec.podCIDR
docker exec cka-control-plane grep -E 'cluster-cidr|service-cluster-ip-range' /etc/kubernetes/manifests/kube-controller-manager.yaml
```

Each node has a slice of the pod range. Some plugins manage addresses themselves and ignore `podCIDR`.

## The path of a packet

```mermaid
flowchart LR
    subgraph N1["Node 1"]
      A["Pod A, eth0"] --> V1["Virtual cable to the node"]
      V1 --> R1["Node routing table"]
    end
    subgraph N2["Node 2"]
      R2["Node routing table"] --> V2["Virtual cable to the pod"]
      V2 --> B["Pod B, eth0"]
    end
    R1 -->|"routed or wrapped"| R2
```

A pod lives in its own **network namespace**, a private copy of the network stack. A pair of virtual interfaces connects it to the node like a cable. The node then sends the packet on in one of two ways:

- **Routing**: nodes know which node owns which pod range, and forward the packet as it is. Kindnet does this, as does Calico in some modes.
- **Overlay**: the packet is wrapped inside another packet between nodes, for example with VXLAN or IP-in-IP. This works on almost any network, but the wrapping makes packets larger, and the extra protocol must be allowed through firewalls.

All containers in one pod share the same network namespace, which is why they can use `localhost`.

## Hands-on lab: follow the path

```bash
kubectl create namespace net
kubectl -n net run a --image=nginx:1.29 --overrides='{"spec":{"nodeName":"cka-worker"}}'
kubectl -n net run b --image=busybox:1.36 --overrides='{"spec":{"nodeName":"cka-worker2"}}' --command -- sleep 3600
kubectl -n net wait --for=condition=Ready pod --all --timeout=90s
kubectl -n net get pods -o wide
IP=$(kubectl -n net get pod a -o jsonpath='{.status.podIP}')
kubectl -n net exec b -- wget -qO- -T 3 "http://$IP" | grep title
kubectl -n net exec b -- ip route
docker exec cka-worker2 ip route
```

The node's table has one line for each other node's pod range, sent `via` that node's address. That line is the whole secret of pod-to-pod traffic in this cluster.

### Break it

Delete the route to the other worker and test again:

```bash
W1=$(kubectl get node cka-worker -o jsonpath='{.spec.podCIDR}')
W1IP=$(kubectl get node cka-worker -o jsonpath='{.status.addresses[0].address}')
docker exec cka-worker2 ip route del "$W1"
IP=$(kubectl -n net get pod a -o jsonpath='{.status.podIP}')
kubectl -n net exec b -- wget -qO- -T 3 "http://$IP" | grep title || echo "failed, as expected"
docker exec cka-worker2 ip route replace "$W1" via "$W1IP"
kubectl -n net exec b -- wget -qO- -T 3 "http://$IP" | grep title
```

The symptom is the one to remember: **traffic within a node works, traffic between nodes does not**. That points to the network plugin or a firewall between nodes, not to your application. If the first test still passes, the plugin has already repaired the route, because it is a control loop too.

## Where the plugin lives on a node

```bash
docker exec cka-worker ls /etc/cni/net.d /opt/cni/bin
kubectl -n kube-system get daemonset
```

| Item | Purpose |
|---|---|
| `/etc/cni/net.d/` | The settings; the runtime uses the first file in alphabetical order |
| `/opt/cni/bin/` | The programs that set up each pod's network |
| A DaemonSet | The plugin's agent on every node |

Without a plugin, nodes stay `NotReady` with the message `cni plugin not initialized`, and CoreDNS stays `Pending`. That is the normal state of a new kubeadm cluster [until you install one](../05_Cluster_Administration/02-Installing-a-Cluster-with-kubeadm.md).

## Troubleshooting

| Symptom | Likely cause |
|---|---|
| Node `NotReady`, "network plugin not ready" | Plugin not installed, or its pod is failing |
| Pod stuck in `ContainerCreating`, `FailedCreatePodSandBox` | The plugin failed for this pod; read the event and the plugin's logs |
| Same node works, other nodes do not | Routes, overlay protocol or firewall between nodes |
| Small requests work, large ones hang | Packet size (MTU) set too high for an overlay |
| Works by IP, not by name | [DNS](03-CoreDNS-and-Service-Discovery.md) |
| Nothing reaches one group of pods | [A network policy](06-Network-Policies.md) |

## Clean up

```bash
kubectl delete namespace net --timeout=120s
```

## Check yourself

1. Who gives a pod its address?
2. Pods on the same node can talk, pods on different nodes cannot. Where do you look?
3. Name the three address ranges of a cluster.

Answers: the network plugin; the plugin's pods, node routes and firewalls between nodes; nodes, pods and Services.

Next: [Services and EndpointSlices](02-Services-and-EndpointSlices.md).

## Further reading

- [Services, load balancing and networking](https://kubernetes.io/docs/concepts/services-networking/)
- [Cluster networking](https://kubernetes.io/docs/concepts/cluster-administration/networking/)
- [Container networking, bridges and CNI](../../DevOps/Containers/Container-Networking-Bridges-Port-Mapping-and-CNI.md) in this notebook
