---
title: Rate Limiting
date: 2026-11-15
---

# Rate Limiting

> **TL;DR:** Rate limiting caps how many requests a client can make in a time window (for example, 1,000 per minute). Requests over the cap are rejected early, usually with **HTTP 429 (Too Many Requests)**, before they can touch your application servers.

---

## Contents

1. [What is Rate Limiting?](#1-what-is-rate-limiting)
2. [Why Do We Need It?](#2-why-do-we-need-it)
3. [The 4 Most Common Algorithms](#3-the-4-most-common-algorithms)
4. [Where Does Rate Limiting Live?](#4-where-does-rate-limiting-live)
5. [How Does the Server Know *Who* Is Calling?](#5-how-does-the-server-know-who-is-calling)
6. [Scenario: Cloud API and CLI Traffic](#6-scenario-cloud-api-and-cli-traffic)
7. [Key Takeaways](#7-key-takeaways)

---

## 1. What is Rate Limiting?

Rate limiting is a traffic management strategy that controls the rate at which requests are sent to, or accepted by, a network interface or service. It enforces a **hard or soft cap** on the number of operations a client can perform within a time window.

A client can be identified by:

- IP address
- User account
- API key
- Tenant ID

If a client exceeds its allocation, the rate limiter intercepts the request **before it reaches the core application servers**. It typically returns **`HTTP 429 Too Many Requests`**, along with headers describing the quota status.

---

## 2. Why Do We Need It?

| Goal | Why it matters |
|---|---|
| **System stability** | Servers have finite CPU, RAM, database connections, and disk I/O. If 100,000 requests hit a service that can only process 5,000 per second, it falls over (OOM kills, thread-pool starvation, database connection timeouts). |
| **Abuse prevention and security** | Stops **brute-force attacks** (an attacker trying 1,000 passwords per second; limit logins to, say, 5 failed attempts per minute) and **DDoS or scraping** (bots pulling your whole catalog or flooding endpoints). |
| **Cost control** | Many services call paid external APIs (payment, LLM, email providers) or run on auto-scaling compute. Unchecked traffic turns directly into large bills. Rate limiting caps the exposure. |
| **Fair resource allocation** | If User A runs an unoptimized script making thousands of calls, it shouldn't slow things down for Users B, C, and D. |

---

## 3. The 4 Most Common Algorithms

How does a system track time and counts? Here are four common approaches.

### At a glance

| Algorithm | Allows bursts? | Memory use | Main strength | Main weakness |
|---|---|---|---|---|
| **Fixed Window** | At boundaries (unintentionally) | Very low | Simplest to build | Boundary spike |
| **Sliding Window Counter** | Limited | Very low | Smooths out boundary spikes | Approximate count |
| **Token Bucket** | **Yes**, up to the bucket size | Low | Bursts plus a steady average | Needs tuning of two parameters |
| **Leaky Bucket** | **No** | Low | Perfectly smooth output rate | Bursts get queued or dropped |

### A. Fixed Window

**How it works:** time is split into fixed blocks (12:00-12:01, 12:01-12:02, ...). You get, say, 100 requests per block. At 12:01:00 the counter resets to 0.

**The problem, the boundary spike:**

```
        Window 1              Window 2
  |-------------------|-------------------|
                   ▲▲▲  ▲▲▲
              100 requests   100 requests
              at 12:00:59    at 12:01:01
                 = 200 requests in about 2 seconds
```

A client can double the intended rate by straddling the boundary.

### B. Sliding Window Counter

**How it works:** it fixes the boundary spike by smoothing the count. It takes the previous window's count and blends it proportionally with the current window, based on how far into the current window you are.

```
estimated count = (previous window count × fraction of previous window still in range)
                + (current window count)
```

**Why it's popular:** very low memory footprint, and it prevents sudden double-rate spikes at minute boundaries.

### C. Token Bucket

**How it works:** imagine a bucket holding up to, say, **10 tokens**. Every second, **2 new tokens** drop in (the refill rate). Each request takes 1 token.

- Bucket empty: the request is **rejected**.
- User was quiet for a while: the bucket fills to 10, allowing a **brief burst of 10 requests** before throttling begins.

**Why it's popular:** it allows short bursts while keeping the long-term average steady. It is widely used by large API providers such as AWS, GitHub, and Stripe.

### D. Leaky Bucket

**How it works:** imagine a bucket with a small hole in the bottom. Requests pour in at uneven speeds, but they leak out at a **strictly constant rate**.

**Why it's popular:** it's the right choice when you need an extremely smooth, constant processing rate with no bursts, as in packet switching and telecom networks.

---

## 4. Where Does Rate Limiting Live?

Depending on your architecture, you can place it at different layers:

| Layer | Examples | What it protects against |
|---|---|---|
| **1. Edge / CDN** | Cloudflare, CloudFront, Akamai | Malicious DDoS traffic and bots, stopped before they even reach your cloud provider |
| **2. Gateway / Reverse proxy** | NGINX, Envoy, Traefik, Kong | Internal microservices being overwhelmed by public API callers |
| **3. Application code** | Middleware in Go, Node.js, Python | Fine-grained business rules (e.g., "only 3 password resets per email per hour") |

> The further out you enforce the limit, the cheaper it is to reject bad traffic. The further in, the more context you have to make smart decisions. Mature systems usually use more than one layer.

---

## 5. How Does the Server Know *Who* Is Calling?

A limit per user or tenant only works if the server can identify the caller. Here are the common identification methods, from most to least specific.

| # | Method | Typical use | Identity comes from |
|---|---|---|---|
| 1a | Bearer token / JWT | Developer APIs | Signed claims in the token |
| 1b | API key / secret | Developer APIs | Lookup in a fast cache or auth service |
| 1c | HMAC request signing | High-security APIs, AWS-style | Key ID plus a verified signature |
| 2 | Session cookie | Browser web UIs | Session store lookup |
| 3 | Mutual TLS (client cert) | Machine-to-machine, service mesh | Certificate subject (SAN/CN) |
| 4 | Client IP address | Unauthenticated public traffic | Network layer |

### 5.1 Primary method: the `Authorization` header

For almost all developer APIs, clients send credentials with every call.

**A. Bearer tokens / JWT (JSON Web Tokens)**

The client sends:

```http
GET /v1/environments HTTP/1.1
Host: api.example.com
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
```

The token is **cryptographically signed**. Once the gateway decodes and verifies it, the payload contains claims that identify the caller:

```json
{
  "sub": "user_987654321",
  "email": "developer@example.com",
  "account_id": "acct_12345",
  "roles": ["admin"]
}
```

The gateway reads `sub` (user ID) or `account_id` (tenant ID) to know exactly who is calling, and applies the limit to that identity.

**B. API keys / secrets**

The client sends a key in a header (or via basic auth):

```http
X-API-Key: ak_live_a1b2c3d4e5f6
```

The gateway checks a fast cache (e.g., Redis or an in-memory LRU) or an auth service:

```text
ak_live_a1b2c3d4e5f6  →  { "user_id": "usr_42", "tenant_id": "cust_acme_corp", "tier": "enterprise" }
```

If the key is valid, the request is associated with that tenant (and its tier, which can carry a different limit).

**C. HMAC request signing**

Used by AWS Signature v4 and some cloud platform APIs. The client computes an HMAC hash using its **private secret** over the HTTP method, URI, timestamp, and body. The header looks like this (illustrative format):

```http
Authorization: hmac realm="realm",id="4e5f6...",nonce="...",signature="..."
```

The gateway looks up the **public key ID** (`id="4e5f6..."`) in its database to identify the caller, then verifies the signature.

### 5.2 Browser sessions: session cookies

When a person uses a web UI (a cloud console, Jira, an admin panel):

```http
Cookie: session_id=s%3A9f8e7d6c5b4a...
```

The browser attaches the cookie automatically. The server or proxy matches `session_id` in its session store (e.g., Redis or a database) to retrieve the logged-in **User ID** and **Organization ID**.

### 5.3 Mutual TLS (mTLS) / client certificates

For machine-to-machine traffic or high-security internal services (e.g., a Kubernetes service mesh with Istio/Envoy):

1. During the TLS handshake, the client presents an **X.509 certificate**.
2. The server inspects the certificate's Subject Alternative Name (SAN) or Common Name (CN), e.g., `CN=service-pipeline-worker.internal`.
3. Identity is established cryptographically **before any HTTP body is sent**.

### 5.4 Unauthenticated public requests: client IP address

If the caller is not logged in and provides no API key (a public login page, anonymous crawling), the server falls back to the network layer:

| Situation | Where the client IP comes from |
|---|---|
| Direct TCP connection | The remote socket IP |
| Behind Cloudflare | Header `CF-Connecting-IP: 203.0.113.195` |
| Behind standard proxies / load balancers | Header `X-Forwarded-For: 203.0.113.195, 10.0.0.1` (the **leftmost** IP is the original client) |

> **Caution:** only trust these headers when they are set by your own proxy or CDN. A client can send a fake `X-Forwarded-For` itself, and an attacker could use that to dodge or poison per-IP limits.

---

## 6. Scenario: Cloud API and CLI Traffic

When customers, automations, or internal developers run CLI commands (e.g., `mycli api:environments:list`) or trigger custom CI/CD scripts against the public cloud API (`api.example.com`), every request flows through the **Cloudflare edge** and then into the **Cloud API Gateway**.

```
[Developer / CLI / CI Script]
              │
              ▼ (HTTPS Request)
   ┌────────────────────────────────────────────────────────┐
   │ 1. Cloudflare Edge Layer                               │
   │    • Inspects incoming source IP                       │
   │    • Checks rolling 60-second window                   │
   └──────────────────────────┬─────────────────────────────┘
                              │
             ┌────────────────┴────────────────┐
             │ Within Limits                   │ Exceeds Threshold
             │ (< 1,000 req/min)               │ (≥ 1,000 req/min)
             ▼                                 ▼
   ┌───────────────────────┐         ┌─────────────────────────┐
   │ 2. Cloud API Gateway  │         │ Edge Response:          │
   │    • Authenticates    │         │ HTTP 429                │
   │      OAuth token      │         │ Too Many Requests       │
   │    • Proxies to App   │         │ (Blocked for 1 minute)  │
   │      Microservices    │         └─────────────────────────┘
   └───────────────────────┘          (Traffic dropped at Edge;
                                       internal services never touched)
```

### 6.1 The multi-tenant setup

- **Shared fleet:** the Cloud API gateway infrastructure is shared by thousands of customer organizations and developer workstations.
- **The risk:** if an automated deployment script or a Jenkins/GitLab pipeline enters an unconstrained polling loop (e.g., checking task status every 50 ms), it could consume hundreds of database connections and worker threads on the shared gateway.

### 6.2 The rate limit policy

| Setting | Value |
|---|---|
| **Where it's configured** | The production account in Cloudflare |
| **Threshold** | **1,000 requests per minute per IP address** (some endpoints allow up to 2,000 req/min) |
| **Time window** | Rolling 1-minute interval |
| **Identity used** | Source IP (enforced at the edge, before authentication) |

### 6.3 What happens on a breach

When request **#1,001** arrives within that minute from the same source IP:

1. Cloudflare intercepts the request at the nearest **edge Point of Presence (PoP)**.
2. It immediately returns **`HTTP 429 Too Many Requests`**.
3. The caller is placed in a **1-minute cooling-off block**. Normal traffic resumes automatically once the rate falls back below the threshold.

### 6.4 The architectural benefit

Because Cloudflare enforces the limit at the network edge:

- **No added latency on the gateway:** the 429 decision is made at the edge PoP, in well under 1-2 ms, without querying backend databases.
- **Origin protection:** the surging client's requests are dropped before crossing the internal network perimeter, so other customers' calls to the API continue with normal latency.

---

## 7. Key Takeaways

- **Rate limiting = a cap on requests per client per time window**, enforced before requests reach your core services.
- **Over the limit means `429`**, usually with headers describing the quota.
- **Pick the algorithm for the behavior you want:** Fixed Window is simplest, Sliding Window Counter fixes boundary spikes, **Token Bucket** allows bursts, **Leaky Bucket** forces a smooth rate.
- **Enforce as early as you can** (edge first, then gateway, then application) and add finer-grained limits deeper in.
- **A limit is only as good as the caller's identity:** token, API key, HMAC key ID, session, client certificate, or, as a last resort, IP address.
- **Edge limits are cheap and protective:** a limit enforced at the CDN means abusive traffic never touches your origin, and other tenants stay unaffected.