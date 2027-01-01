---
title: "Services and EndpointSlices"
date: 2027-01-01
tags: cka, kubernetes, services, endpointslices, kube-proxy, networking
---

Pods come and go, and each new one has a new address. A **Service** is a name and address that stay the same while the pods behind it change.

Exam domain: Services and Networking, 20%. Competency: ClusterIP, NodePort and LoadBalancer Services and endpoints.

## The chain

```mermaid
flowchart LR
    C["Client pod"] -->|"web:80"| S["Service, port 80"]
    S --> E["EndpointSlice: ready pod addresses"]
    E --> P1["Pod, port 8080"]
    E --> P2["Pod, port 8080"]
```

1. The Service has a **selector**.
2. A controller finds the **ready** pods with those labels and writes their addresses into **EndpointSlices**.
3. `kube-proxy` on each node turns this into forwarding rules.

Nothing listens on a Service's address. It exists only as rules in each node's kernel. That is why `ping` to a ClusterIP is not a useful test. Use `curl` on the port.

`Endpoints` is the older form of the same list. It has been deprecated since v1.33, so use EndpointSlices, though `kubectl get endpoints` still works and prints a warning.

## The types

| Type | Reached from | How |
|---|---|---|
| `ClusterIP` | Inside the cluster | A virtual address; the default |
| `NodePort` | Outside, on any node's address | A port from 30000 to 32767 on every node, plus a ClusterIP |
| `LoadBalancer` | Outside, on one address | A cloud or add-on load balancer, plus a NodePort |
| `ExternalName` | Inside | Only a DNS alias to an outside name |
| Headless (`clusterIP: None`) | Inside | DNS returns the pods' own addresses |

Each of the first three includes the one above it.

A `LoadBalancer` Service with no provider stays at `<pending>`. That is expected in kind and on bare metal without an add-on such as MetalLB.

## Three ports, often confused

```yaml
spec:
  type: NodePort
  selector: {app: web}
  ports:
  - port: 80
    targetPort: 8080
    nodePort: 30081
```

| Field | Whose port |
|---|---|
| `port` | The Service's |
| `targetPort` | The container's; may be a named port |
| `nodePort` | Every node's |

If `targetPort` is left out it equals `port`.

## Hands-on lab

### Step 1: a ClusterIP

```bash
kubectl create namespace svc
kubectl -n svc create deployment web --image=nginx:1.29 --replicas=3
kubectl -n svc expose deployment web --port=8080 --target-port=80
kubectl -n svc rollout status deployment web --timeout=90s
kubectl -n svc get service web
kubectl -n svc get endpointslices -l kubernetes.io/service-name=web
kubectl -n svc run client --image=busybox:1.36 --command -- sleep 3600
kubectl -n svc wait --for=condition=Ready pod/client --timeout=90s
kubectl -n svc exec client -- wget -qO- -T 3 http://web:8080 | grep title
```

### Step 2: a NodePort

```bash
kubectl -n svc expose deployment web --name=web-np --type=NodePort --port=80
kubectl -n svc patch service web-np --type=json -p '[{"op":"replace","path":"/spec/ports/0/nodePort","value":30081}]'
kubectl -n svc get service web-np
sleep 3
NODE=$(kubectl get node cka-worker2 -o jsonpath='{.status.addresses[0].address}')
docker exec cka-control-plane curl -s -m 3 "http://$NODE:30081" | grep title
```

Any node answers, even one without a pod. `kubectl expose` has no flag to choose the node port, so patch or edit it afterwards, or use `kubectl create service nodeport web-np --tcp=80:80 --node-port=30081`. That second command sets the selector to `app=web-np`, so check that it matches your pods.

### Step 3: break the selector

```bash
kubectl -n svc patch service web -p '{"spec":{"selector":{"app":"wbe"}}}'
sleep 2
kubectl -n svc get endpointslices -l kubernetes.io/service-name=web
kubectl -n svc exec client -- wget -qO- -T 3 http://web:8080 || true
kubectl -n svc patch service web -p '{"spec":{"selector":{"app":"web"}}}'
```

The slice has no addresses and the connection is refused.

### Step 4: break the port

```bash
kubectl -n svc patch service web --type=json -p '[{"op":"replace","path":"/spec/ports/0/targetPort","value":8888}]'
sleep 2
kubectl -n svc get endpointslices -l kubernetes.io/service-name=web
kubectl -n svc exec client -- wget -qO- -T 3 http://web:8080 || true
kubectl -n svc patch service web --type=json -p '[{"op":"replace","path":"/spec/ports/0/targetPort","value":80}]'
sleep 2
kubectl -n svc exec client -- wget -qO- -T 3 http://web:8080 | grep title
```

Now the slice **has** addresses, but with a port nobody listens on. So check two things in a slice: are there addresses, and is the port right?

### Clean up

```bash
kubectl delete namespace svc --timeout=120s
```

## The order to check a broken Service

1. Does the Service exist, in the namespace you think?
2. Does the EndpointSlice list addresses? If not, compare the selector with `kubectl get pods --show-labels`, and check that the pods are `READY`.
3. Is the port in the slice the one the application listens on?
4. Does the pod answer on its own address?
5. Does it work by ClusterIP but not by name? Then it is [DNS](03-CoreDNS-and-Service-Discovery.md).
6. Is there a [network policy](06-Network-Policies.md)?
7. Do all Services fail from one node? Look at `kube-proxy` there.

## kube-proxy

It runs as a DaemonSet and programs rules with `iptables`, the usual default on Linux, or `nftables`, the newer choice for large clusters. The `ipvs` mode is deprecated: it is due to be off by default in v1.40 and removed in v1.43.

```bash
kubectl -n kube-system get configmap kube-proxy -o jsonpath='{.data.config\.conf}' | grep '^mode'
kubectl -n kube-system get pods -l k8s-app=kube-proxy -o wide
```

An empty mode means the default. Some plugins, such as Cilium, can replace kube-proxy completely.

## Useful extras

- `externalTrafficPolicy: Local` sends outside traffic only to pods on the node that received it. It keeps the client's address, but a node without a pod does not answer.
- `sessionAffinity: ClientIP` keeps one client on one pod.
- A Service without a selector can point to an outside address, if you write the EndpointSlice yourself with the label `kubernetes.io/service-name`.

## Check yourself

1. The slice is empty. Name two causes.
2. What is the difference between `port` and `targetPort`?
3. Why can you not ping a ClusterIP to test a Service?

Answers: the selector does not match the labels, or no matching pod is ready; the first is the Service's port and the second is the container's; the address is only a set of forwarding rules for given ports.

Next: [CoreDNS](03-CoreDNS-and-Service-Discovery.md).

## Further reading

- [Service](https://kubernetes.io/docs/concepts/services-networking/service/)
- [EndpointSlices](https://kubernetes.io/docs/concepts/services-networking/endpoint-slices/)
- [Virtual IPs and service proxies](https://kubernetes.io/docs/reference/networking/virtual-ips/)
- [Debug services](https://kubernetes.io/docs/tasks/debug/debug-application/debug-service/)
