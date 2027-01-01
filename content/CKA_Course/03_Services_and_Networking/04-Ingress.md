---
title: "Ingress"
date: 2027-01-01
tags: cka, kubernetes, ingress, tls, networking
---

You have ten web applications. Giving each its own load balancer is wasteful. An **Ingress** lets one entry point serve them all, choosing the application by host name and path.

Exam domain: Services and Networking, 20%. Competency: Ingress controllers and Ingress resources.

## Two separate things

- An **Ingress resource** is a set of rules, stored in the API. On its own it does nothing.
- An **Ingress controller** is a running proxy that reads those rules and carries traffic. Kubernetes does not include one.

If you create an Ingress and nothing happens, the first question is whether a controller is installed and whether this Ingress is addressed to it.

```mermaid
flowchart LR
    U["Browser"] --> C["Ingress controller"]
    C -->|"shop.example.com/"| S1["Service web"]
    C -->|"shop.example.com/api"| S2["Service api"]
    S1 --> P1["Pods"]
    S2 --> P2["Pods"]
```

### Where Ingress stands today

The Ingress API is stable but frozen: it stays, with no new features. The Kubernetes project recommends the [Gateway API](05-Gateway-API.md) for new work. The popular community controller, Ingress NGINX, was **retired in March 2026** and gets no more fixes, so do not start anything new on it. The exam still lists both Ingress and Gateway API, so learn both.

This lab uses Traefik, which supports both.

## Install a controller

First the Gateway API's object types, which the next lesson also needs, then Traefik:

```sh
kubectl apply --server-side -f https://github.com/kubernetes-sigs/gateway-api/releases/download/v1.7.1/standard-install.yaml
helm repo add traefik https://traefik.github.io/charts
```

Save as `traefik-values.yaml`:

```yaml
service:
  spec:
    type: NodePort
ports:
  web:
    port: 80
    nodePort: 30080
  websecure:
    port: 443
    nodePort: 30443
providers:
  kubernetesGateway:
    enabled: true
gateway:
  enabled: false
```

```sh
helm upgrade --install traefik traefik/traefik --version 43.4.0 \
  --namespace traefik --create-namespace -f traefik-values.yaml --wait
```

Check the result:

```bash
kubectl -n traefik get pods,service
kubectl get ingressclass
curl -s -o /dev/null -w '%{http_code}\n' http://localhost:30080
```

It answers `404`, which is correct: the proxy is up and has no rules yet.

An **IngressClass** names a controller. An Ingress chooses one with `ingressClassName`. If exactly one class is marked as the default, you may leave the field out.

## Hands-on lab

### Step 1: two applications

```bash
kubectl create namespace ing
kubectl -n ing create deployment web --image=nginx:1.29
kubectl -n ing create deployment api --image=registry.k8s.io/e2e-test-images/agnhost:2.53 -- /agnhost netexec --http-port=8080
kubectl -n ing expose deployment web --port=80
kubectl -n ing expose deployment api --port=80 --target-port=8080
kubectl -n ing rollout status deployment web --timeout=120s
kubectl -n ing rollout status deployment api --timeout=180s
```

### Step 2: route by host and path

```bash
kubectl -n ing create ingress shop --class=traefik \
  --rule='shop.example.com/=web:80' \
  --rule='shop.example.com/hostname*=api:80'
sleep 5
kubectl -n ing get ingress shop -o yaml | sed -n '/^spec:/,/^status:/p'
curl -s -H 'Host: shop.example.com' http://localhost:30080/ | grep title
curl -s -H 'Host: shop.example.com' http://localhost:30080/hostname; echo
curl -s -o /dev/null -w '%{http_code}\n' -H 'Host: other.example.com' http://localhost:30080/
```

The first goes to nginx, the second prints the `api` pod's name, and the third is `404`, because no rule has that host.

In `kubectl create ingress`, a `*` at the end of the path means `Prefix`, and no star means `Exact`. So `/=web:80` matches only `/` itself. For "everything else", write `/*=web:80`.

| `pathType` | `/api` matches |
|---|---|
| `Exact` | Only `/api` |
| `Prefix` | `/api`, `/api/` and `/api/users`, but not `/apis` |
| `ImplementationSpecific` | Whatever the controller decides |

When several paths match, the longest wins.

The `-H 'Host: ...'` header saves you from editing `/etc/hosts`. Another way, which also works for HTTPS, is `curl --resolve shop.example.com:30443:127.0.0.1`.

### Step 3: add TLS

A certificate goes into a Secret of type `kubernetes.io/tls`, in the same namespace as the Ingress:

```bash
openssl req -x509 -newkey rsa:2048 -nodes -days 30 -keyout /tmp/tls.key -out /tmp/tls.crt \
  -subj '/CN=shop.example.com' -addext 'subjectAltName=DNS:shop.example.com' 2>/dev/null
kubectl -n ing create secret tls shop-tls --cert=/tmp/tls.crt --key=/tmp/tls.key
kubectl -n ing patch ingress shop --type=merge -p '{"spec":{"tls":[{"hosts":["shop.example.com"],"secretName":"shop-tls"}]}}'
sleep 5
docker exec cka-control-plane curl -skv --resolve shop.example.com:30443:127.0.0.1 https://shop.example.com:30443/ 2>&1 | grep -E 'subject:|title'
```

The `subject` line shows your certificate. If you see the controller's own default certificate instead, the Secret name, its namespace or the host does not match.

### Break it

- Change the backend Service name to one that does not exist and read the controller's logs.
- Set `ingressClassName` to a class nobody handles. What error do you get? (None, which is the point.)

### Clean up

```bash
kubectl delete namespace ing --timeout=120s
rm -f /tmp/tls.key /tmp/tls.crt
```

Leave Traefik installed for the next lesson.

## Troubleshooting

| Symptom | Likely cause |
|---|---|
| `ADDRESS` stays empty | No controller has picked it up; check the class |
| `404` from the controller | Host or path does not match any rule |
| `502` or `503` | The rule matched, but the Service has no working endpoints |
| Wrong certificate | TLS Secret name, namespace or host is wrong |
| Works with `/` only | The path type is `Exact` |

Work from the inside out: pod, then Service, then Ingress. If the Service does not answer from inside the cluster, the Ingress cannot either.

## Controller annotations

Settings such as path rewriting are not in the Ingress standard. Each controller has its own annotations, which begin with its own prefix and are ignored by others. That limit is a main reason the Gateway API exists.

## Check yourself

1. You create an Ingress and nothing answers. What are the first two checks?
2. What kind of Secret holds a certificate for an Ingress?
3. Does the prefix `/api` match `/apis`?

Answers: is a controller running, and does `ingressClassName` match it; `kubernetes.io/tls`, in the same namespace; no.

Next: [the Gateway API](05-Gateway-API.md).

## Further reading

- [Ingress](https://kubernetes.io/docs/concepts/services-networking/ingress/)
- [Ingress controllers](https://kubernetes.io/docs/concepts/services-networking/ingress-controllers/)
- [Ingress, Gateway API and TLS at the edge](../../Kubernetes/Networking/Ingress/Ingress-Gateway-API-and-TLS-at-the-Edge.md) in this notebook
