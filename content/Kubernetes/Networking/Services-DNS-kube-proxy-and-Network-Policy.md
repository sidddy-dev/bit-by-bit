---
title: "Kubernetes Services and networking: from DNS name to pod"
date: 2026-12-29
tags: kubernetes, networking, services, dns, networkpolicy, interview
---

A pod calls `http://web`. No pod has that name, the address it resolves to is on no network card and the pods behind it change every deployment. Yet the request arrives. How?

The short answer is that cluster DNS turns the Service name into a stable virtual IP, and rules on every node rewrite that IP to one of the ready pod addresses. A list of endpoints, kept up to date by a controller, connects the two.

## Why it matters

"Service A cannot reach service B" is the most common Kubernetes troubleshooting question. You solve it by knowing the chain: DNS, Service, endpoints, node rules, pod network and policy.

This builds on [container networking](../../DevOps/Containers/Container-Networking-Bridges-Port-Mapping-and-CNI.md).

## The pieces involved

```mermaid
flowchart LR
    C["Client pod"] -->|"1 name"| DNS["CoreDNS"]
    C -->|"2 virtual IP"| R["Node rules from kube-proxy"]
    R -->|"3 rewritten to a pod IP"| P["Ready pod"]
    S["Service selector"] --> ES["EndpointSlice"]
    ES --> R
    ES --> DNS
```

## The pod network model

Kubernetes requires that every pod has its own IP, pods reach each other without NAT and nodes can reach pods. A **CNI plugin** implements this. How traffic crosses nodes, by overlay, routing or cloud addresses, depends on the plugin.

## Services

| Type | What you get |
|---|---|
| `ClusterIP` | A virtual IP reachable inside the cluster (the default) |
| `NodePort` | Also a port on every node |
| `LoadBalancer` | Also an external load balancer from the cloud or an add-on |
| Headless (`clusterIP: None`) | No virtual IP; DNS returns the pod addresses |
| `ExternalName` | A DNS alias to an outside name |

A Service selects pods by label. The **EndpointSlice** controller lists the matching pods and whether each is ready. No match means no endpoints.

`port` is what clients use, `targetPort` is where the pod listens and `nodePort` is the port on nodes.

## kube-proxy

kube-proxy watches Services and EndpointSlices and programs each node.

| Mode | How | Note |
|---|---|---|
| iptables | Chains that pick an endpoint at random | Widely used |
| IPVS | Kernel load balancer | Scales better with many Services |
| nftables | Newer successor to iptables | Improving update performance |
| eBPF replacement | Some CNI plugins do this instead | No kube-proxy |

The virtual IP is not on any interface, so it often does not answer `ping`. Balancing happens **per connection**. A long-lived HTTP/2 or gRPC connection stays on one pod; balance those with client side balancing or a mesh.

`externalTrafficPolicy: Local` keeps the client's source address and avoids an extra hop, but sends traffic only to nodes with a local pod.

## DNS

The full name is `service.namespace.svc.cluster.local`. Short names work because of the search list in `/etc/resolv.conf`:

```text
search default.svc.cluster.local svc.cluster.local cluster.local
nameserver 10.43.0.10
options ndots:5
```

`ndots:5` means a name with fewer than five dots is first tried with each search suffix. So looking up `api.example.com` can send several failing queries before the right one. A trailing dot, or a lower `ndots`, avoids that.

At scale, DNS is a frequent bottleneck. A per node DNS cache helps.

## NetworkPolicy

By default every pod can reach every pod. A **NetworkPolicy** selects pods and lists allowed traffic. Once a pod is selected for a direction, everything not allowed in that direction is blocked. Policies add up: there is no deny rule.

Two traps:

- The network plugin must enforce policies. Some do not, and the object is silently ignored.
- Blocking egress also blocks DNS unless you allow it.

## Common mistakes

### Selector and labels do not match

The Service has no endpoints.

### Wrong `targetPort`

The connection is refused by the pod.

### Readiness failing

Pods exist, but none is ready, so none receives traffic.

### Assuming balancing per request

Long-lived connections stick.

### Believing a policy works without testing

Test both that allowed traffic passes and that blocked traffic fails.

## Hands-on lab

Goal: follow a request through DNS, the Service, the rules and a policy.

You need Docker with about 1 GB free. The cluster lives in one privileged container.

```bash
LAB=$(mktemp -d)
cd "$LAB"
docker run -d --name k8s-lab --privileged --tmpfs /run --tmpfs /var/run \
  rancher/k3s:v1.33.5-k3s1 server --disable=traefik --disable=metrics-server
k() { docker exec -i k8s-lab kubectl "$@"; }
until k get nodes 2>/dev/null | grep -q ' Ready'; do sleep 3; done
until k get serviceaccount default >/dev/null 2>&1; do sleep 2; done

k create deployment web --image=nginx:1.27-alpine --replicas=2
k expose deployment web --port=80
k run client --image=busybox:1.36 --labels=role=client -- sleep 3600
k rollout status deployment/web --timeout=180s
k wait --for=condition=Ready pod/client --timeout=120s
```

### Step 1: name and endpoints

```bash
k get service web
k get endpointslices -l kubernetes.io/service-name=web
k exec client -- cat /etc/resolv.conf
k exec client -- nslookup web.default.svc.cluster.local
k exec client -- wget -qO- -T 3 http://web | grep -o '<title>.*</title>'
```

### Step 2: where the virtual IP lives

```bash
CIP=$(k get service web -o jsonpath='{.spec.clusterIP}')
docker exec k8s-lab ip addr | grep -c "$CIP" || true
docker exec k8s-lab iptables-save -t nat | grep "default/web"
```

Expected: the address appears on no interface (a count of 0), but in NAT rules that send each connection to one of two pod addresses, the first with probability 0.5.

### Step 3: break the selector

```bash
k patch service web -p '{"spec":{"selector":{"app":"wrong"}}}'
sleep 3
k get endpointslices -l kubernetes.io/service-name=web
k exec client -- wget -qO- -T 3 http://web
k patch service web -p '{"spec":{"selector":{"app":"web"}}}'
```

Expected: no endpoints, and "Connection refused" at once. DNS still resolves, so check endpoints early.

### Step 4: a policy

```bash
k apply -f - <<'EOF'
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata: {name: web-deny}
spec:
  podSelector: {matchLabels: {app: web}}
  policyTypes: [Ingress]
EOF
sleep 8
k exec client -- wget -qO- -T 3 http://web

k apply -f - <<'EOF'
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata: {name: web-from-client}
spec:
  podSelector: {matchLabels: {app: web}}
  ingress:
  - from: [{podSelector: {matchLabels: {role: client}}}]
    ports: [{port: 80}]
EOF
sleep 8
k exec client -- wget -qO- -T 3 http://web | grep -o '<title>.*</title>'
k run other --image=busybox:1.36 --restart=Never --rm -i -- sh -c 'sleep 6; wget -qO- -T 3 http://web'
```

Expected: blocked by the first policy, allowed for the labelled client after the second and still blocked for any other pod. With this cluster's plugin a blocked connection is refused; with others it may time out.

### Break it

- Set `targetPort: 81` on the Service and compare the symptom with step 3.
- Add an egress policy that allows only port 80 and explain why names stop resolving.
- Make the Service headless and run `nslookup` again.

### Clean up

```bash
docker rm -f k8s-lab
cd /
rm -rf "$LAB"
```

## A real problem: five second DNS delays

In 2018 many clusters saw DNS lookups taking exactly five seconds now and then. Quentin Machu's [write-up](https://blog.quentin-machu.fr/2018/06/24/5-15s-dns-lookups-on-kubernetes/) traced it:

- The resolver sent the A and AAAA queries in parallel from the same socket.
- A race in the kernel's connection tracking, while rewriting the DNS Service address, caused one packet to be dropped.
- The resolver waited its five second timeout and retried.

It was found by following a suspicious, round delay down to a kernel counter, `insert_failed`. Mitigations included resolver options, a node local DNS cache and, later, kernel fixes.

The lesson: a delay of exactly some seconds usually means a timeout and a retry. Find which layer has that number.

## Troubleshooting

Work down the chain.

| Check | Command | If it fails |
|---|---|---|
| Does the name resolve? | `nslookup` in a pod | CoreDNS pods, policy blocking DNS |
| Are there endpoints? | `kubectl get endpointslices` | Selector, readiness |
| Does the pod IP answer? | `wget` to pod IP and port | Application, `targetPort`, policy |
| Does the Service IP answer? | `wget` to cluster IP | kube-proxy on that node |
| Only across nodes failing? | Test from another node | CNI, firewall, MTU |

## At scale

- Watch DNS latency and errors, and connection tracking table use.
- Spread traffic for long-lived connections deliberately.
- Prefer topology aware routing to cut cross zone cost where it fits.
- Start namespaces with a default deny policy and explicit allows.
- Plan pod and service address ranges early.

## Interview questions

Answer each aloud before reading the outlines.

### Core

1. What is a Service?
2. What are the Service types?
3. How does a pod resolve a Service name?

### Deeper

4. What does kube-proxy do?
5. Why can gRPC traffic be unbalanced?
6. How does NetworkPolicy work?

### Senior and staff

7. How would you secure traffic between services in a shared cluster?
8. DNS latency is hurting the cluster. What do you do?

### Live

9. "Service A gets timeouts calling service B."

## Answer outlines

### 1. Service

A stable name and virtual IP over a changing set of ready pods.

### 2. Types

ClusterIP, NodePort, LoadBalancer, headless and ExternalName.

### 3. Resolution

Search list and CoreDNS returning the cluster IP, or pod IPs for headless.

### 4. kube-proxy

Programs node rules that map Service addresses to endpoints.

### 5. gRPC

One connection carries many requests, and balancing is per connection.

### 6. Policy

Allow lists on selected pods, additive, enforced by the plugin.

### 7. Securing

Default deny, explicit allows including DNS, namespace separation, mutual TLS by mesh or application, egress control and auditing.

### 8. DNS

Measure query volume and failures, scale CoreDNS, add node caching, reduce search expansion and fix noisy clients.

### 9. Timeouts

Scope which pods and nodes, resolve the name, list endpoints, call a pod IP directly, then the Service IP, check policy and recent changes, compare across nodes and capture if needed.

## Quick recall

- DNS, virtual IP, rules, pod.
- No endpoints: selector or readiness.
- Balancing is per connection.
- `ndots:5` multiplies lookups.
- Policy: allow only, plugin enforced.
- Allow DNS in egress rules.

Review these after 1, 3, 7, 21 and 60 days:

1. Draw the request path.
2. Why does a cluster IP not answer ping?
3. What is headless for?
4. What caused the five second delays?
5. In what order do you debug?

## Wrapping up and further reading

A Service is a name, an address and a list. When something breaks, check them in that order, then the pod and the policy. Run steps 2 to 4 and the machinery stops being mysterious.

Further reading:

- [Kubernetes: Services](https://kubernetes.io/docs/concepts/services-networking/service/)
- [Kubernetes: virtual IPs and service proxies](https://kubernetes.io/docs/reference/networking/virtual-ips/)
- [Kubernetes: DNS for services and pods](https://kubernetes.io/docs/concepts/services-networking/dns-pod-service/)
- [Kubernetes: network policies](https://kubernetes.io/docs/concepts/services-networking/network-policies/)
- [5 to 15 second DNS lookups on Kubernetes](https://blog.quentin-machu.fr/2018/06/24/5-15s-dns-lookups-on-kubernetes/)
