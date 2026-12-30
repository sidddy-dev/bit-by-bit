---
title: "Ingress and Gateway API: getting traffic into the cluster"
date: 2026-12-29
tags: kubernetes, ingress, gateway-api, tls, networking, interview
---

You have twenty services and you want one public address, HTTPS, routing by host and path and a way to send 10% of traffic to a new version. A Service of type `LoadBalancer` for each one is expensive and cannot do most of that. What should sit at the edge?

The short answer is a layer 7 proxy inside the cluster, configured through Kubernetes objects. **Ingress** is the original, small API for this. **Gateway API** is its successor, with clearer ownership, more features and better status reporting.

## Why it matters

Edge routing and TLS are daily platform work, and interviewers ask how a request from the internet reaches a pod. The most widely used controller was also retired recently, so migration questions are current.

This article builds on [Services](../Services-DNS-kube-proxy-and-Network-Policy.md) and [TLS](../../../Networking/TLS-Handshake-SNI-ALPN-and-Mutual-TLS.md).

## The pieces involved

```mermaid
flowchart LR
    U["Client"] --> LB["Cloud load balancer"]
    LB --> P["Proxy pods: the controller"]
    API["Ingress, Gateway and route objects"] -.->|watched by| P
    P --> S1["Pods of service A"]
    P --> S2["Pods of service B"]
```

The objects are only configuration. A **controller** reads them and configures a proxy. Without a controller, they do nothing. Many proxies send straight to pod addresses from EndpointSlices, not through the Service's virtual IP.

## Ingress

```yaml
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata: {name: demo}
spec:
  tls:
  - hosts: [shop.example.com]
    secretName: shop-tls
  rules:
  - host: shop.example.com
    http:
      paths:
      - path: /
        pathType: Prefix
        backend: {service: {name: shop, port: {number: 80}}}
```

Ingress covers host and path routing and TLS. Anything else, such as redirects, header rules or weights, depended on controller specific annotations, so manifests did not move between controllers. The API is stable and supported, but it is not gaining features.

## Gateway API

| Object | Owned by | Describes |
|---|---|---|
| `GatewayClass` | Infrastructure provider | Which controller implements gateways |
| `Gateway` | Cluster operator | Listeners: ports, protocols, hostnames, certificates |
| `HTTPRoute` (and others) | Application team | Matching, filters and backends |

```mermaid
flowchart TD
    GC["GatewayClass"] --> G["Gateway: listeners and TLS"]
    R1["HTTPRoute: team A"] --> G
    R2["HTTPRoute: team B"] --> G
    R1 --> SA["Service A"]
    R2 --> SB["Service B"]
```

The split lets a platform team own the entry point while application teams own their routes. The Gateway decides which namespaces may attach, and a `ReferenceGrant` is needed to point at objects in another namespace.

Routes can match on headers and methods, redirect, rewrite and split traffic by weight, all in the standard. Status conditions such as `Accepted` and `ResolvedRefs` say why a route is not working.

## TLS

| Mode | Where TLS ends | Use |
|---|---|---|
| Terminate | At the gateway | Most web traffic; the gateway can route on content |
| Re-encrypt | At the gateway, with new TLS to the pod | Encryption inside the cluster |
| Passthrough | At the pod | The proxy routes by server name only |

Certificates live in Secrets. Automate issue and renewal, for example with cert-manager, and alert on expiry independently of the automation.

## Behaviour to configure

- **Timeouts** at each hop, longest at the client side.
- **Retries** only for safe requests.
- **Client address:** know whether it arrives in a header or the PROXY protocol, and trust it only from known proxies.
- **Size limits** and rate limits.
- **Draining** during proxy and application rollouts.

## Choosing and migrating

The community **ingress-nginx** controller was [retired](https://kubernetes.io/blog/2025/11/11/ingress-nginx-retirement/): maintenance ended in March 2026. Running deployments keep working, but receive no security fixes.

A migration plan:

1. List every Ingress and its annotations. These are the hidden behaviour.
2. Choose a maintained Gateway API implementation.
3. Convert, and compare behaviour in a test environment: paths, rewrites, timeouts, body sizes, headers.
4. Run both side by side on separate addresses.
5. Move traffic gradually by DNS or load balancer weights.
6. Remove the old controller.

## Common mistakes

### An Ingress with no controller

Nothing happens, and there may be no error.

### 404 from the proxy

The host or path did not match; the request never reached your service.

### Certificate in the wrong namespace

The route cannot read it.

### Giving every team the Gateway

Keep listeners and certificates with the platform, and routes with teams.

### Assuming annotations are portable

They belong to one controller.

## Hands-on lab

Goal: route with Ingress, then terminate TLS and split traffic with Gateway API.

You need Docker with about 1 GB free and `openssl`. The cluster runs in one privileged container and uses the Traefik proxy that ships with `k3s`.

```bash
LAB=$(mktemp -d)
cd "$LAB"
docker run -d --name k8s-lab --privileged --tmpfs /run --tmpfs /var/run \
  rancher/k3s:v1.33.5-k3s1 server --disable=metrics-server
k() { docker exec -i k8s-lab kubectl "$@"; }
until k get nodes 2>/dev/null | grep -q ' Ready'; do sleep 3; done

k apply -f - <<'EOF'
apiVersion: helm.cattle.io/v1
kind: HelmChartConfig
metadata: {name: traefik, namespace: kube-system}
spec:
  valuesContent: |-
    providers:
      kubernetesGateway:
        enabled: true
EOF
until k get gatewayclass traefik >/dev/null 2>&1; do sleep 5; done
k -n kube-system rollout status deployment/traefik --timeout=300s
```

### Step 1: two versions of an application

```bash
until k get serviceaccount default >/dev/null 2>&1; do sleep 2; done
for v in v1 v2; do
  k create deployment app-$v --image=hashicorp/http-echo:1.0 -- /http-echo -text=$v -listen=:5678
  k expose deployment app-$v --port=80 --target-port=5678
done
k run client --image=curlimages/curl:8.11.1 -- sleep 3600
k rollout status deployment/app-v1 --timeout=180s
k rollout status deployment/app-v2 --timeout=180s
k wait --for=condition=Ready pod/client --timeout=180s
TRAEFIK=$(k -n kube-system get service traefik -o jsonpath='{.spec.clusterIP}')
```

### Step 2: Ingress

```bash
k apply -f - <<'EOF'
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata: {name: demo}
spec:
  rules:
  - host: ingress.local
    http:
      paths:
      - {path: /, pathType: Prefix, backend: {service: {name: app-v1, port: {number: 80}}}}
EOF
sleep 5
k exec client -- curl -s -H 'Host: ingress.local' http://$TRAEFIK/
k exec client -- curl -s -H 'Host: other.local' http://$TRAEFIK/
```

Expected: `v1`, then "404 page not found" from the proxy for the unknown host.

### Step 3: a Gateway with TLS and weights

```bash
openssl req -x509 -newkey rsa:2048 -nodes -keyout tls.key -out tls.crt -days 1 \
  -subj /CN=demo.local -addext "subjectAltName=DNS:demo.local" 2>/dev/null

k apply -f - <<EOF
apiVersion: v1
kind: Secret
metadata: {name: demo-tls}
type: kubernetes.io/tls
stringData:
  tls.crt: |
$(sed 's/^/    /' tls.crt)
  tls.key: |
$(sed 's/^/    /' tls.key)
---
apiVersion: gateway.networking.k8s.io/v1
kind: Gateway
metadata: {name: demo}
spec:
  gatewayClassName: traefik
  listeners:
  - name: https
    protocol: HTTPS
    port: 8443
    hostname: demo.local
    tls: {mode: Terminate, certificateRefs: [{name: demo-tls}]}
---
apiVersion: gateway.networking.k8s.io/v1
kind: HTTPRoute
metadata: {name: demo}
spec:
  parentRefs: [{name: demo}]
  hostnames: [demo.local]
  rules:
  - backendRefs:
    - {name: app-v1, port: 80, weight: 90}
    - {name: app-v2, port: 80, weight: 10}
EOF
sleep 10
k get gateway demo
k get httproute demo -o jsonpath='{range .status.parents[0].conditions[*]}{.type}={.status}{"\n"}{end}'
k exec client -- curl -skv --resolve demo.local:443:$TRAEFIK https://demo.local/ 2>&1 | grep -E 'subject:|SSL connection|^v[12]'
k exec client -- sh -c "for i in \$(seq 100); do curl -sk --resolve demo.local:443:$TRAEFIK https://demo.local/; done" | sort | uniq -c
```

Port 8443 is the port Traefik listens on inside its pod; its Service maps 443 to it. Expected: `Accepted=True`, `ResolvedRefs=True`, your certificate and about 90 responses of `v1` to 10 of `v2`. `-k` skips verification because the certificate is self-signed; never do that in real clients.

### Step 4: a broken route

```bash
k patch httproute demo --type=merge -p '{"spec":{"rules":[{"backendRefs":[{"name":"missing","port":80}]}]}}'
sleep 5
k get httproute demo -o jsonpath='{range .status.parents[0].conditions[*]}{.type}={.status} {.reason}{"\n"}{end}'
k exec client -- curl -sk -o /dev/null -w '%{http_code}\n' --resolve demo.local:443:$TRAEFIK https://demo.local/
```

Expected: `ResolvedRefs=False BackendNotFound` and HTTP 500. The status says what is wrong.

### Break it

- Put the route in another namespace and make it attach. What must change?
- Delete the Secret and read the Gateway's conditions.
- Route requests with a header `x-canary: true` to `v2` only.

### Clean up

```bash
docker rm -f k8s-lab
cd /
rm -rf "$LAB"
```

## A real incident: IngressNightmare, March 2025

The Kubernetes project [announced](https://kubernetes.io/blog/2025/03/24/ingress-nginx-cve-2025-1974/) critical flaws in ingress-nginx. The most serious, CVE-2025-1974, rated 9.8, let anything on the pod network exploit the controller's validating admission webhook. By default the controller could read every Secret in the cluster, so this could lead to full takeover. Fixes came in 1.11.5 and 1.12.1.

Lessons: the edge proxy is a highly privileged component, limit what it can read, restrict who can reach its admission endpoint and keep a fast upgrade path.

## Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| 404 from the proxy | No rule matched | Host, path and route attachment |
| 502 | Backend refused or closed | Target port and protocol |
| 503 | No ready endpoints | Pods and readiness |
| 504 | Backend too slow | Timeouts and backend latency |
| Wrong certificate | No listener or rule for the name | SNI and Secret |
| Route ignored | Not accepted | Route status conditions |

## At scale

- Run several proxy replicas across zones with disruption budgets.
- Separate public and internal gateways.
- Watch request rate, errors, latency, certificate expiry and configuration reload failures.
- Large route sets and frequent changes stress some proxies: test reload behaviour.
- Put DDoS protection and a web application firewall in front where needed.

## Interview questions

Answer each aloud before reading the outlines.

### Core

1. What is the difference between a Service and an Ingress?
2. What does an ingress controller do?
3. Where can TLS terminate?

### Deeper

4. Why was Gateway API created?
5. How would you do a canary release at the edge?
6. A request returns 503. What does that suggest?

### Senior and staff

7. Design the edge for a multi-team cluster.
8. How would you migrate 300 Ingresses off a retired controller?

### Live

9. "One host started returning certificate errors this morning."

## Answer outlines

### 1. Service and Ingress

A Service gives a stable address inside the cluster; Ingress describes HTTP routing from outside, carried out by a controller.

### 2. Controller

Watches the objects and configures a proxy.

### 3. TLS

At the load balancer or gateway, re-encrypted to pods, or passed through.

### 4. Gateway API

Role separation, standard features in place of annotations, more protocols and clear status.

### 5. Canary

Weighted backends or header matching, with metrics to compare and automatic rollback.

### 6. 503

Usually no healthy backend.

### 7. Multi-team

Platform owns gateways, certificates and limits; teams own routes in their namespaces; attachment rules, reference grants, separate public and private, observability per route.

### 8. Migration

Inventory annotations, choose a controller, convert with tests, run in parallel, shift gradually, keep rollback and set a deadline tied to security risk.

### 9. Certificates

Check what is served with `openssl s_client` and the server name, its dates and names, the Secret, the renewal controller's events and DNS or challenge changes. Restore a valid certificate, then fix renewal and alerting.

## Quick recall

- Objects need a controller.
- Ingress: small and stable.
- Gateway, route, class: three owners.
- Read route status.
- ingress-nginx is retired.
- The edge is privileged.

Review these after 1, 3, 7, 21 and 60 days:

1. Draw the request path.
2. Name the three Gateway API roles.
3. What does passthrough allow and forbid?
4. 502, 503, 504: what differs?
5. What made CVE-2025-1974 so serious?

## Wrapping up and further reading

Think of the edge as a shared, privileged proxy with a configuration API. Run steps 3 and 4, and compare the status messages with what you get from annotations.

Further reading:

- [Kubernetes: Ingress](https://kubernetes.io/docs/concepts/services-networking/ingress/)
- [Gateway API documentation](https://gateway-api.sigs.k8s.io/)
- [Kubernetes blog: ingress-nginx retirement](https://kubernetes.io/blog/2025/11/11/ingress-nginx-retirement/)
- [Kubernetes blog: CVE-2025-1974](https://kubernetes.io/blog/2025/03/24/ingress-nginx-cve-2025-1974/)
- [cert-manager](https://cert-manager.io/docs/)
