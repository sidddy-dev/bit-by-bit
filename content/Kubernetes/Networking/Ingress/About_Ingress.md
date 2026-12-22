---
title: What is Ingress
date: 2026-11-14
---

# What is Ingress?

> **TL;DR:** An **Ingress** is a Kubernetes object that defines how external **HTTP/HTTPS** traffic reaches Services inside the cluster. It gives you Layer 7 routing, TLS termination, and name-based virtual hosting, all behind a single entry point.

---

## Contents

1. [The Core Idea: Resource vs. Controller](#1-the-core-idea-resource-vs-controller)
2. [The Big Picture: Our Architecture](#2-the-big-picture-our-architecture)
3. [Meet the Controller: Pods and Service](#3-meet-the-controller-pods-and-service)
4. [Case Study: Routing for `code.acquia.com`](#4-case-study-routing-for-codeacquiacom)
5. [Life of a Request: Controller Pod to Backend Pod](#5-life-of-a-request-controller-pod-to-backend-pod)
6. [Key Takeaways](#6-key-takeaways)

---

## 1. The Core Idea: Resource vs. Controller

Ingress has two halves. Confusing them is the most common source of misunderstanding.

| | **Ingress Resource** | **Ingress Controller** |
|---|---|---|
| **Role** | The *rules* | The *engine* |
| **What it is** | A declarative manifest (`kind: Ingress`) | Software running in the cluster (NGINX, Traefik, Envoy, HAProxy, AWS ALB Controller, ...) |
| **What it does** | Says, e.g., "send `api.example.com/users` to `user-service:8080`" | Watches Ingress resources and reconfigures its proxy to match |
| **Works alone?** | No. Without a controller it does nothing | Yes, but it has nothing to route without resources |

> An Ingress resource is a routing *intent*. The controller makes it real.

---

## 2. The Big Picture: Our Architecture

Here is how a request travels from a user's browser to an application pod in our EKS cluster.

```
       ┌────────────────────────────────────────────────────────┐
       │                  External User / Client                │
       │    (e.g., https://gateway.us.ai.acquia.io              │
       │     or https://source.acquia.studio)                   │
       └───────────────────────────┬────────────────────────────┘
                                   │ DNS / HTTPS (Port 443)
                                   ▼
       ┌────────────────────────────────────────────────────────┐
       │                  Acquia Edge / CloudFront              │
       │              (WAF, DDoS Protection, Edge TLS)          │
       └───────────────────────────┬────────────────────────────┘
                                   │
                                   ▼
       ┌────────────────────────────────────────────────────────┐
       │             AWS Load Balancer (ELB / NLB)              │
       │  k8s-edgeingr-nginxing-3f410d1afa-df7006ad7dfc1705...  │
       │      (AWS ELB created for service/nginx-ingress-f5)    │
       └───────────────────────────┬────────────────────────────┘
                                   │
                                   │ TCP Traffic to NodePorts:
                                   │   Port 80  -> NodePort 31272
                                   │   Port 443 -> NodePort 32667
                                   ▼
┌───────────────────────────────────────────────────────────────────────────────┐
│ EKS Cluster: csp-artemis2a7                                                   │
│                                                                               │
│  Namespace: edge-ingress-nginx-f5                                             │
│  ┌─────────────────────────────────────────────────────────────────────────┐  │
│  │                F5 NGINX Ingress Controller Tier (8 Pods)                │  │
│  │                                                                         │  │
│  │   pod/nginx-ingress-f5-controller-57d69464bc-7vr4b                      │  │
│  │   pod/nginx-ingress-f5-controller-57d69464bc-bfd5k                      │  │
│  │   pod/nginx-ingress-f5-controller-57d69464bc-f9grf                      │  │
│  │   pod/nginx-ingress-f5-controller-57d69464bc-kfqgg                      │  │
│  │   pod/nginx-ingress-f5-controller-57d69464bc-pjw8h                      │  │
│  │   pod/nginx-ingress-f5-controller-57d69464bc-pp4sb                      │  │
│  │   pod/nginx-ingress-f5-controller-57d69464bc-q58lr                      │  │
│  │   pod/nginx-ingress-f5-controller-57d69464bc-w66fv                      │  │
│  │                                                                         │  │
│  │   Metrics Service: nginx-ingress-f5-prometheus-service (Port 9113)      │  │
│  │   Target Ingress Class: ingressClassName: nginx-f5                      │  │
│  │   Function:                                                             │  │
│  │     • Terminates TLS at ingress boundary                                │  │
│  │     • Matches Host header (e.g. *.prod.cicd.acquia.io)                  │  │
│  │     • Routes path traffic directly to backend ClusterIP endpoints       │  │
│  └───────────────────────────────────┬─────────────────────────────────────┘  │
│                                      │                                        │
│          ┌───────────────────────────┼────────────────────────────┐           │
│          │ Layer 7 Routing           │ Layer 7 Routing            │           │
│          ▼                           ▼                            ▼           │
│  ┌───────────────────┐      ┌───────────────────┐        ┌──────────────────┐ │
│  │ Namespace:        │      │ Namespace:        │        │ Namespace:       │ │
│  │ ai-gateway-prod-us│      │ acquia-source-... │        │ cs-gitlab-api-...│ │
│  │ Ingress:          │      │ Ingress:          │        │ Ingress:         │ │
│  │ litellm-ingress-f5│      │ *-backoffice-*-f5 │        │ (GitLab / Code   │ │
│  │                   │      │                   │        │  Studio Ingress) │ │
│  │ Service           │      │ Service           │        │ Service          │ │
│  │ (ClusterIP)       │      │ (ClusterIP)       │        │ (ClusterIP)      │ │
│  │       │           │      │       │           │        │       │          │ │
│  │       ▼           │      │       ▼           │        │       ▼          │ │
│  │ LiteLLM Pods      │      │ Backoffice Pods   │        │ App Pods         │ │
│  └───────────────────┘      └───────────────────┘        └──────────────────┘ │
│                                                                               │
│  East-West Service Mesh Tier: kaas-mesh / istio-system                        │
│  (Handles inter-microservice mTLS, tracing, and network policy)               │
└───────────────────────────────────────────────────────────────────────────────┘
```

**How to read it, top to bottom:**

1. **Client** resolves DNS and connects over HTTPS.
2. **Edge / CloudFront** applies WAF, DDoS protection, and edge TLS.
3. **AWS Load Balancer** (created automatically by the `LoadBalancer` Service) forwards TCP to the nodes' NodePorts.
4. **Ingress Controller pods** terminate TLS, match Host and path, and pick a backend.
5. **Application pods** (LiteLLM, Backoffice, GitLab, ...) handle the request.

---

## 3. Meet the Controller: Pods and Service

Let's look at the controller itself in the `edge-ingress-nginx-f5` namespace.

```bash
kubectl get pods,svc -n edge-ingress-nginx-f5
```

```text
NAME                                               READY   STATUS    RESTARTS   AGE
pod/nginx-ingress-f5-controller-57d69464bc-7vr4b   1/1     Running   0          5d8h
pod/nginx-ingress-f5-controller-57d69464bc-bfd5k   1/1     Running   0          25h
pod/nginx-ingress-f5-controller-57d69464bc-f9grf   1/1     Running   0          9d
pod/nginx-ingress-f5-controller-57d69464bc-kfqgg   1/1     Running   0          26h
pod/nginx-ingress-f5-controller-57d69464bc-pjw8h   1/1     Running   0          7h53m
pod/nginx-ingress-f5-controller-57d69464bc-pp4sb   1/1     Running   0          3d8h
pod/nginx-ingress-f5-controller-57d69464bc-q58lr   1/1     Running   0          2d8h
pod/nginx-ingress-f5-controller-57d69464bc-w66fv   1/1     Running   0          9d

NAME                                          TYPE           CLUSTER-IP       EXTERNAL-IP                                                                     PORT(S)                      AGE
service/nginx-ingress-f5-controller           LoadBalancer   172.20.231.100   k8s-edgeingr-nginxing-3f410d1afa-df7006ad7dfc1705.elb.us-east-1.amazonaws.com   80:31272/TCP,443:32667/TCP   155d
service/nginx-ingress-f5-prometheus-service   ClusterIP      None             <none>                                                                          9113/TCP                     155d
```

**What this tells us:**

| Observation | Meaning |
|---|---|
| 8 controller pods, all `Running` | The ingress tier is horizontally scaled for availability |
| `TYPE: LoadBalancer` + ELB hostname | This Service is what provisions the AWS load balancer |
| `80:31272`, `443:32667` | The ELB sends traffic to these NodePorts on the nodes |
| `nginx-ingress-f5-prometheus-service` on `9113` | Metrics endpoint for monitoring (headless `ClusterIP`) |

---

## 4. Case Study: Routing for `code.acquia.com`

Let's trace one real Ingress: the one serving Code Studio (GitLab).

### 4.1 Inspect the Ingress

```bash
kubectl describe ingress gitlab-acquia-webservice-default -n cs-gitlab-system
```

```yaml
Name:             gitlab-acquia-webservice-default
Labels:           acquia.io/bu=dc
                  acquia.io/consumer=codestudio
                  acquia.io/created-by=cs-gitlab-oper
                  acquia.io/created-for=cs-gitlab-oper
                  acquia.io/environment=prod
                  acquia.io/fedramp=false
                  acquia.io/owner=codestudio
                  acquia.io/pci=false
                  acquia.io/stage=codestudio-prod
                  app=webservice
                  app.kubernetes.io/managed-by=Helm
                  chart=webservice-9.11.16
                  cortex.io/tag=acquia.gitlab-service
                  gitlab.com/webservice-name=default
                  helm.sdk.operatorframework.io/chart=code-studio-gitlab
                  heritage=Helm
                  ingressClassName=nginx-f5
                  release=gitlab-acquia
Namespace:        cs-gitlab-system
Address:          k8s-edgeingr-nginxing-3f410d1afa-df7006ad7dfc1705.elb.us-east-1.amazonaws.com
Ingress Class:    nginx-f5
Default backend:  <default>
TLS:
  gitlab-acquia-gitlab-tls-cert terminates code.acquia.com
Rules:
  Host             Path  Backends
  ----             ----  --------
  code.acquia.com
                   /   gitlab-acquia-webservice-default:8181 (10.138.226.66:8181,10.137.26.210:8181)
Annotations:       acme.cert-manager.io/http01-edit-in-place: true
                   cert-manager.io/issuer: letsencrypt-issuer
                   kubernetes.io/ingress.provider: nginx-f5
                   meta.helm.sh/release-name: gitlab-acquia
                   meta.helm.sh/release-namespace: cs-gitlab-system
                   nginx.org/lb-method: least_conn
                   nginx.org/proxy-body-size: 512m
                   nginx.org/proxy-connect-timeout: 15
                   nginx.org/proxy-read-timeout: 600
                   nginx.org/server-snippets:
                     if ($http_x_forwarded_host != "") {
                         return 444;
                     }
                   nginx.org/ssl-redirect: false
Events:            <none>
```

### 4.2 Reading the Output

**Core routing fields**

| Field | Value | Meaning |
|---|---|---|
| Ingress Class | `nginx-f5` | Only the F5 NGINX controller acts on this Ingress |
| Address | ELB hostname | The load balancer fronting the controller |
| TLS | `gitlab-acquia-gitlab-tls-cert` | Secret holding the cert for `code.acquia.com` |
| Rule | `code.acquia.com` + `/` | Host and path to match |
| Backend | `gitlab-acquia-webservice-default:8181` | Target Service and port |

**Annotations that change behavior**

| Annotation | Effect |
|---|---|
| `nginx.org/lb-method: least_conn` | Send each request to the pod with the fewest active connections |
| `nginx.org/proxy-body-size: 512m` | Allow large uploads (Git pushes, artifacts) |
| `nginx.org/proxy-connect-timeout: 15` | Give up connecting to a backend after 15 s |
| `nginx.org/proxy-read-timeout: 600` | Allow slow responses up to 10 minutes (large clones/fetches) |
| `nginx.org/server-snippets` | Return `444` (close connection silently) if an `X-Forwarded-Host` header is present, a guard against host-header spoofing |
| `nginx.org/ssl-redirect: false` | Do not force HTTP-to-HTTPS at this layer (handled upstream) |
| `cert-manager.io/issuer: letsencrypt-issuer` | cert-manager issues and renews the TLS certificate automatically |
| `acme.cert-manager.io/http01-edit-in-place: true` | ACME HTTP-01 challenge is solved by editing this Ingress rather than creating a new one |

### 4.3 Where the Traffic Actually Goes

```text
Host: code.acquia.com
  └── Path: /
        └── Service: gitlab-acquia-webservice-default:8181
              ├── Pod Endpoint 1: 10.138.226.66:8181
              └── Pod Endpoint 2: 10.137.26.210:8181
```

- **Target Service:** `gitlab-acquia-webservice-default` on port `8181`. This is **GitLab Workhorse**, the reverse proxy inside GitLab that handles web requests, Git HTTP pulls/pushes, and buffers large uploads.
- **Active replicas:** 2 pods currently serve traffic (`10.138.226.66` and `10.137.26.210`).

### 4.4 Verify the Backend Pods

```bash
kubectl get pods -n cs-gitlab-system -l app=webservice -o wide
```

```text
NAME                                               READY   STATUS    RESTARTS   AGE     IP              NODE                             NOMINATED NODE   READINESS GATES
gitlab-acquia-webservice-default-7c7fc75fd-c4s58   2/2     Running   0          2d19h   10.138.226.66   ip-10-138-39-58.ec2.internal     <none>           <none>
gitlab-acquia-webservice-default-7c7fc75fd-j52qb   2/2     Running   0          2d19h   10.137.26.210   ip-10-137-146-121.ec2.internal   <none>           <none>
```

The pod IPs match the endpoints listed in the Ingress, so the routing is consistent end to end.

---

## 5. Life of a Request: Controller Pod to Backend Pod

Once the AWS load balancer hands the TCP connection to one of the **Ingress Controller pods** (`nginx-ingress-f5-controller-*`), this is how the request finds its exact backend.

### Step 1: The Controller Builds Its Routing Table (Control Plane)

1. The controller continuously **watches the Kubernetes API server** for `Ingress` resources matching `ingressClassName: nginx-f5`.
2. For `gitlab-acquia-webservice-default` it parses:
   - Host: `code.acquia.com`
   - Path: `/`
   - Backend: `gitlab-acquia-webservice-default:8181`
3. It translates those rules into an internal NGINX config:

```nginx
upstream cs-gitlab-system-gitlab-acquia-webservice-default-8181 {
    least_conn;   # from annotation nginx.org/lb-method
    server 10.138.226.66:8181;
    server 10.137.26.210:8181;
}

server {
    server_name code.acquia.com;
    listen 443 ssl;
    ssl_certificate /etc/nginx/secrets/...;

    location / {
        proxy_pass http://cs-gitlab-system-gitlab-acquia-webservice-default-8181;
    }
}
```

### Step 2: Host and Path Matching (Layer 7 Inspection)

When a browser request arrives through the load balancer:

1. **TLS handshake:** the controller pod terminates SSL using the secret `gitlab-acquia-gitlab-tls-cert`.
2. **Inspect the Host header:**
   ```http
   GET /project/repo HTTP/1.1
   Host: code.acquia.com
   ```
3. **Select the server block:** `Host: code.acquia.com` matches `server_name code.acquia.com`.
4. **Select the location:** the URI `/project/repo` matches `location /`.

### Step 3: Resolving to Real Pod IPs

> **Common misconception:** the controller forwards traffic to the Service's **ClusterIP** (virtual IP). It does **not**.

The controller bypasses `kube-proxy` entirely:

1. It watches the **EndpointSlices** for the Service `gitlab-acquia-webservice-default`.
2. It pulls the real Pod IPs that are currently ready (`10.138.226.66:8181`, `10.137.26.210:8181`, as seen in `kubectl describe`).
3. It inserts those Pod IPs directly into the NGINX `upstream` pool.

**Why?** Skipping `kube-proxy` avoids extra iptables hops and lets NGINX apply Layer 7 balancing algorithms such as the `least_conn` rule in this Ingress.

### Step 4: Routing the Packet via the CNI to the Target Pod

```text
[ Controller Pod in edge-ingress-nginx-f5 ]
           │
           │ NGINX picks 10.138.226.66 via least_conn
           ▼
[ Node Routing / AWS VPC CNI / Calico ]
           │
           │ Routed across the cluster network
           ▼
[ Target Pod: gitlab-acquia-webservice-default ]
  └── Container listening on Port 8181 (GitLab Workhorse)
```

1. NGINX picks one of the healthy pod IPs using its load-balancing algorithm.
2. The controller pod opens a TCP connection directly to `10.138.226.66:8181`.
3. The cluster network layer (AWS VPC CNI / Calico) routes the packet across the EKS node network into the target pod's network namespace.
4. GitLab Workhorse receives the request, processes it with Rails/Puma, and streams the response back along the same path.

---

## 6. Key Takeaways

- **Ingress = rules, Controller = engine.** You need both.
- **One load balancer, many apps.** A single ELB fronts the controller pods, which route to many Services by host and path.
- **TLS terminates at the controller**, using certificates stored in Kubernetes Secrets (here, managed by cert-manager).
- **Annotations tune behavior** per Ingress: load-balancing method, timeouts, body size, custom snippets.
- **The controller talks to pod IPs, not ClusterIPs.** It reads EndpointSlices and skips `kube-proxy`.
- **Debug path:** `kubectl describe ingress` (rules and backends), then `kubectl get pods -o wide` (do pod IPs match?), then controller pod logs.