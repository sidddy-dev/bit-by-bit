---
title: "The Gateway API"
date: 2027-01-01
tags: cka, kubernetes, gateway-api, httproute, networking
---

An Ingress puts everything in one object: the entry point, the certificate and the routes. In a company those belong to different people. The **Gateway API** splits them, and turns what used to be controller annotations into proper fields.

Exam domain: Services and Networking, 20%. Competency: use the Gateway API to manage ingress traffic.

## Three objects, three owners

```mermaid
flowchart TB
    GC["GatewayClass: which controller"] --> G["Gateway: ports, host names, certificates"]
    G --> R1["HTTPRoute: shop"]
    G --> R2["HTTPRoute: blog"]
    R1 --> S1["Service"]
    R2 --> S2["Service"]
```

| Object | Says | Usually owned by |
|---|---|---|
| `GatewayClass` | Which controller handles these gateways; not in a namespace | The provider |
| `Gateway` | Listen on this port, for these hosts, with this certificate | The platform team |
| `HTTPRoute` | Send this host and path to that Service | The application team |

There are also `GRPCRoute` and others. For the exam, know these three.

These are [custom resources](../05_Cluster_Administration/09-CRDs-and-Operators.md). They are not part of a new cluster: you install the definitions and a controller. The [Ingress lesson](04-Ingress.md) did both.

```bash
kubectl get gatewayclass
kubectl api-resources --api-group=gateway.networking.k8s.io
```

## Hands-on lab

### Step 1: two versions of an application

```bash
kubectl create namespace gw
for v in v1 v2; do
  kubectl -n gw create deployment web-$v --image=registry.k8s.io/e2e-test-images/agnhost:2.53 -- /agnhost netexec --http-port=8080
  kubectl -n gw expose deployment web-$v --port=80 --target-port=8080
done
kubectl -n gw rollout status deployment web-v1 --timeout=180s
kubectl -n gw rollout status deployment web-v2 --timeout=180s
```

### Step 2: a Gateway and a route

```bash
kubectl -n gw apply -f - <<'EOF'
apiVersion: gateway.networking.k8s.io/v1
kind: Gateway
metadata:
  name: main
spec:
  gatewayClassName: traefik
  listeners:
  - name: http
    protocol: HTTP
    port: 80
    allowedRoutes:
      namespaces: {from: Same}
---
apiVersion: gateway.networking.k8s.io/v1
kind: HTTPRoute
metadata:
  name: web
spec:
  parentRefs:
  - name: main
  hostnames: [web.example.com]
  rules:
  - matches:
    - path: {type: PathPrefix, value: /}
    backendRefs:
    - {name: web-v1, port: 80}
EOF
sleep 8
kubectl -n gw get gateway,httproute
curl -s -H 'Host: web.example.com' http://localhost:30080/hostname; echo
```

The answer is a `web-v1` pod's name.

### Step 3: split, match and redirect

```bash
kubectl -n gw apply -f - <<'EOF'
apiVersion: gateway.networking.k8s.io/v1
kind: HTTPRoute
metadata:
  name: web
spec:
  parentRefs:
  - name: main
  hostnames: [web.example.com]
  rules:
  - matches:
    - path: {type: PathPrefix, value: /}
      headers:
      - {name: X-Beta, value: "yes"}
    backendRefs:
    - {name: web-v2, port: 80}
  - matches:
    - path: {type: PathPrefix, value: /old}
    filters:
    - type: RequestRedirect
      requestRedirect:
        path: {type: ReplacePrefixMatch, replacePrefixMatch: /hostname}
        statusCode: 302
  - matches:
    - path: {type: PathPrefix, value: /}
    backendRefs:
    - {name: web-v1, port: 80, weight: 80}
    - {name: web-v2, port: 80, weight: 20}
EOF
sleep 5
curl -s -H 'Host: web.example.com' -H 'X-Beta: yes' http://localhost:30080/hostname; echo
curl -s -o /dev/null -w '%{http_code} %{redirect_url}\n' -H 'Host: web.example.com' http://localhost:30080/old
for i in 1 2 3 4 5 6 7 8 9 10; do curl -s -H 'Host: web.example.com' http://localhost:30080/hostname; echo; done | cut -d- -f1,2 | sort | uniq -c
```

About eight in ten go to `v1`. None of this needed an annotation.

Watch the indentation in `matches`. Conditions inside **one** list item are joined with **and**; separate items are joined with **or**.

### Step 4: HTTPS

```bash
openssl req -x509 -newkey rsa:2048 -nodes -days 30 -keyout /tmp/gw.key -out /tmp/gw.crt \
  -subj '/CN=web.example.com' -addext 'subjectAltName=DNS:web.example.com' 2>/dev/null
kubectl -n gw create secret tls web-tls --cert=/tmp/gw.crt --key=/tmp/gw.key
kubectl -n gw patch gateway main --type=json -p '[{"op":"add","path":"/spec/listeners/-","value":{"name":"https","protocol":"HTTPS","port":443,"hostname":"web.example.com","tls":{"mode":"Terminate","certificateRefs":[{"kind":"Secret","name":"web-tls"}]}}}]'
sleep 8
docker exec cka-control-plane curl -skv --resolve web.example.com:30443:127.0.0.1 https://web.example.com:30443/hostname 2>&1 | grep -E 'subject:|web-v'
```

With `mode: Terminate`, the gateway handles HTTPS and speaks plain HTTP to the pods.

## Moving from Ingress

A likely task gives you a working Ingress and asks for the same behaviour with a Gateway and an HTTPRoute.

| Ingress | Gateway API |
|---|---|
| `ingressClassName` | `gatewayClassName` on the Gateway |
| `tls.secretName` | `listeners[].tls.certificateRefs` on the Gateway |
| `tls.hosts` | `listeners[].hostname` on the Gateway |
| `rules[].host` | `hostnames` on the HTTPRoute |
| `pathType: Prefix` | `matches[].path.type: PathPrefix` |
| `backend.service` | `backendRefs` |
| Annotations | `filters` and proper fields |

Work in this order: read the old Ingress with `-o yaml`, look up the class with `kubectl get gatewayclass`, create the Gateway, create the route, test, and only then delete the Ingress if asked.

## When a route does not work

The status explains a lot:

```bash
kubectl -n gw get httproute web -o jsonpath='{range .status.parents[0].conditions[*]}{.type}={.status} {.reason}{"\n"}{end}'
kubectl -n gw get gateway main -o jsonpath='{range .status.conditions[*]}{.type}={.status} {.reason}{"\n"}{end}'
```

| Condition | False means |
|---|---|
| Gateway `Accepted` | The class or the settings are wrong |
| Gateway `Programmed` | The controller has not set it up |
| Route `Accepted` | The Gateway refused it, for example because of `allowedRoutes` or a host name that does not fit the listener |
| Route `ResolvedRefs` | A backend Service or Secret was not found |

Two rules catch people out:

- A Gateway accepts routes only from its own namespace, unless `allowedRoutes.namespaces.from` is `All` or `Selector`.
- A route that uses a Service in **another** namespace needs a `ReferenceGrant` there.

## Clean up

```bash
kubectl delete namespace gw --timeout=120s
rm -f /tmp/gw.key /tmp/gw.crt
```

You can keep Traefik, or remove it with `helm -n traefik uninstall traefik`.

## Check yourself

1. Which object holds the certificate reference?
2. A route in namespace `app` is not accepted by a Gateway in namespace `infra`. What is the likely fix?
3. How do you send 10% of traffic to a new version?

Answers: the Gateway, in its listener; set `allowedRoutes.namespaces.from` to `All` or a matching selector, and give the route's `parentRefs` the Gateway's namespace; two `backendRefs` with weights 90 and 10.

Next: [network policies](06-Network-Policies.md).

## Further reading

- [Gateway API in the Kubernetes docs](https://kubernetes.io/docs/concepts/services-networking/gateway/)
- [Gateway API site](https://gateway-api.sigs.k8s.io/), which is allowed during the CKA
