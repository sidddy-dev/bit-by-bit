---
title: "CDNs and the edge: cache keys, invalidation, anycast and DDoS protection"
date: 2026-12-29
tags: networking, cdn, caching, anycast, ddos, web security, interview
---

Your servers are in one region and your users are everywhere. A product launch sends a flood of requests for the same image. Then someone attacks you with far more traffic than your data center can accept. What can stand between you and all of that?

The short answer is a content delivery network, or CDN: many servers close to users that keep copies of your content and absorb traffic before it reaches you. It works well when you tell it exactly what may be copied, under which key and for how long.

## Why it matters

Almost every large site sits behind a CDN, and system design answers that serve media or global users are expected to include one. Interviewers probe cache keys, invalidation and attack handling. A CDN mistake is visible to every user at once.

Read [HTTP and caching](HTTP-1.1-HTTP-2-HTTP-3-and-Caching.md) first for `Cache-Control` and revalidation. This article does not repeat them.

## The pieces involved

```mermaid
flowchart LR
    U1["User in Asia"] --> E1["Edge location nearby"]
    U2["User in Europe"] --> E2["Edge location nearby"]
    E1 --> S["Shield cache"]
    E2 --> S
    S --> O["Your origin"]
```

| Term | Meaning |
|---|---|
| Edge location | A site with cache servers near users, also called a point of presence |
| Origin | Your server, which holds the real content |
| Hit and miss | Served from the edge, or fetched from behind it |
| Cache key | What makes two requests count as the same |
| Purge | Removing a stored copy on purpose |
| Shield | A second cache layer that all edges fetch through |

## Reaching the nearest edge

Two methods send users to a close location.

With anycast, many locations announce the same IP address, and internet routing carries each user to one that is near in network terms, which is not always near on a map. See [IP addressing and routing](IP-Addressing-Subnets-NAT-and-Routing.md).

With DNS, the name resolves to different addresses for different users. See [DNS](DNS-Resolution-Records-Caching-and-Debugging.md).

```mermaid
sequenceDiagram
    participant U as User
    participant E as Edge
    participant O as Origin
    U->>E: TLS and request, short round trip
    E->>O: on a miss, over a reused connection
    O-->>E: response
    E-->>U: response, stored if allowed
```

Even content that cannot be cached often gets faster, because the handshakes happen close to the user and the long haul reuses warm connections.

## What gets cached

| Content | Typical rule |
|---|---|
| Versioned static files | Cache for a year |
| Images and video | Long, keyed by size and format |
| Public pages | Seconds to minutes, with revalidation |
| API responses shared by everyone | Short, deliberately chosen |
| Anything personal | Do not cache at the edge |

Use `s-maxage` to give shared caches a different lifetime from browsers. Do not rely on a provider's default. State the rule in your response, and check the CDN's configuration does not override it.

## Cache keys

The key decides which requests share a copy. It usually includes the host and path, and often the query string and chosen headers.

| Too much in the key | Too little in the key |
|---|---|
| Every user gets a separate copy | Users receive each other's content |
| Low hit ratio, busy origin | Wrong language or format, or data leaks |

Tracking parameters are a common cause of the first. In the lab, ten links that differed only in `utm_source` caused ten origin requests, and one after those parameters were left out of the key.

The rule that keeps you safe: anything that changes the response must be in the key, or the origin must not let it change the response.

### When the rule is broken

```mermaid
flowchart TD
    A["Attacker sends a header that is not in the key"] --> O["Origin copies it into the page"]
    O --> C["Edge stores the response under the normal key"]
    C --> V["Every visitor gets the attacker's version"]
```

This is web cache poisoning. A related trick, cache deception, persuades a cache to store a private page by making its address look like a static file.

## Freshness, stale content and coalescing

Serving a slightly old copy is often better than serving an error or making users wait.

- `stale-while-revalidate` lets the edge answer with the old copy while it fetches a new one.
- `stale-if-error` lets it answer with the old copy when the origin fails.

A popular item that is missing or expired can bring a rush of identical requests to the origin. Request coalescing sends one and makes the rest wait for its answer. In the lab, 20 simultaneous requests reached the origin 20 times without a cache lock and once with it.

```mermaid
flowchart LR
    R["20 requests for one new item"] --> L{"Coalescing?"}
    L -->|No| M["20 origin requests"]
    L -->|Yes| O["1 origin request, 19 wait"]
```

## Invalidation

Removing old content is the hard part.

| Method | How it works | Trade-off |
|---|---|---|
| Versioned address | New content gets a new URL | Best for static files, needs the page to update |
| Expiry | Wait for the lifetime to end | Simple, not immediate |
| Purge by URL | Ask the CDN to drop one item | Must know every variation |
| Purge by tag | Label responses, purge the label | Powerful, depends on the provider |
| Purge everything | Drop all copies | The origin takes the full load at once |

A purge reaches the CDN. It does not reach copies already in users' browsers. That is why long browser lifetimes belong only on versioned addresses.

## Hit ratio and origin protection

The hit ratio is the share of requests served from cache. Also look at the share of bytes, since a few large files can dominate.

To raise it: longer lifetimes with versioning, a smaller cache key, normalised addresses and a shield so that many edges share one fetch.

An origin behind a CDN is only protected if attackers cannot reach it directly. Accept traffic only from the CDN, by network rules together with a secret header or mutual TLS, and do not publish the origin's address.

## DDoS protection

A distributed denial of service attack uses many machines to exhaust something of yours.

| Kind | Exhausts | Defences |
|---|---|---|
| Volumetric | Network capacity | A very large anycast network that spreads and absorbs it |
| Protocol | Connection state | SYN cookies, provider filtering |
| Application | CPU, database, expensive endpoints | Caching, rate limits, request rules, challenges |

The application kind is hardest because requests can look ordinary. Know which endpoints are expensive, and make sure they cannot be called without limit. Decide in advance what you will switch off under pressure.

Caching is itself a defence: a request answered at the edge costs your origin nothing. An attacker knows this and may add random parameters to force misses, which is one more reason to control the cache key.

## Common mistakes

### Caching signed-in responses

One user's page reaches another. Mark them `private` or `no-store` and test with two users.

### Keying on the whole query string by habit

Marketing parameters destroy the hit ratio.

### Trusting request headers in the origin

Anything not in the key should not change the response.

### Long browser lifetimes on unversioned files

You cannot take them back.

### Purging everything to fix one item

The origin receives the whole load at once.

### Leaving the origin open

Attackers go around the protection.

## Hands-on lab

Goal: run an edge cache in front of an origin, watch the hit ratio change with the key, protect the origin, expire content and poison a cache.

```mermaid
flowchart LR
    C["curl"] --> E["nginx edge 8080"]
    E --> O["Python origin 9000"]
```

You need Docker. No special privileges are needed. Do the poisoning step only here, on your own throwaway setup, never against a site you do not own.

### Setup

```bash
docker run --rm -it ubuntu:24.04 bash
```

Inside the container:

```bash
apt-get update && apt-get install -y nginx curl python3
```

The origin logs each request it receives, so you can count what gets past the edge:

```bash
mkdir -p /lab/cache && cd /lab
echo 1 > version

cat > origin.py <<'PY'
import os
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

class Origin(BaseHTTPRequestHandler):
    def do_GET(self):
        path = urlsplit(self.path).path
        with open("origin.log", "a") as log:
            log.write(self.path + "\n")
        status, cache = 200, "max-age=30"
        if path == "/asset":
            body = f"version {open('version').read().strip()}\n"
        elif path == "/slow":
            time.sleep(1)
            body = "slow answer\n"
        elif path == "/news":
            cache = "max-age=2"
            body = "today's news\n"
            if os.path.exists("broken"):
                status, body = 500, "origin error\n"
        elif path == "/home":
            host = self.headers.get("X-Forwarded-Host", "www.example.test")
            body = f'<script src="https://{host}/app.js"></script>\n'
        else:
            status, body = 404, "not found\n"
        data = body.encode()
        self.send_response(status)
        self.send_header("Cache-Control", cache)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass

ThreadingHTTPServer.request_queue_size = 64
ThreadingHTTPServer(("127.0.0.1", 9000), Origin).serve_forever()
PY

cat > edge.conf <<'EOF'
pid /lab/nginx.pid;
error_log /lab/error.log;
events {}
http {
    access_log /lab/access.log;
    proxy_cache_path /lab/cache keys_zone=edge:1m;
    server {
        listen 8080;
        add_header X-Cache $upstream_cache_status always;
        location / {
            proxy_pass http://127.0.0.1:9000;
            proxy_cache edge;
            proxy_cache_key $host$request_uri;
            proxy_cache_use_stale error timeout updating http_500;
            # lock
            # forwarded-host
        }
    }
}
EOF
python3 origin.py &
sleep 1
nginx -c /lab/edge.conf
get() { curl -s -D - "$@" | tr -d '\r' | grep -iE '^x-cache|^version|^slow|^today|^origin|<script' | paste -sd' '; }
fresh() { rm -rf cache/* origin.log; nginx -c /lab/edge.conf -s reload 2>/dev/null; sleep 1; }
hits() { wc -l < origin.log; }
```

### Step 1: miss, then hit

```bash
get http://localhost:8080/asset
get http://localhost:8080/asset
hits
```

Expected: `MISS`, then `HIT`, and one origin request.

### Step 2: the cache key

```bash
fresh
for i in $(seq 10); do curl -s -o /dev/null "http://localhost:8080/asset?utm_source=mail$i"; done
hits
sed -i 's/proxy_cache_key $host$request_uri;/proxy_cache_key $host$uri?v=$arg_v;/' edge.conf
fresh
for i in $(seq 10); do curl -s -o /dev/null "http://localhost:8080/asset?utm_source=mail$i"; done
hits
```

Expected: 10, then 1. The new key keeps only the parameter that changes the response, `v`.

### Step 3: coalescing

```bash
fresh
seq 20 | xargs -P 20 -I{} curl -s -o /dev/null http://localhost:8080/slow
hits
sed -i 's/# lock/proxy_cache_lock on;/' edge.conf
fresh
seq 20 | xargs -P 20 -I{} curl -s -o /dev/null http://localhost:8080/slow
hits
```

Expected: 20 without the lock, 1 with it.

### Step 4: a failing origin

```bash
fresh
get http://localhost:8080/news
touch broken
sleep 3
get http://localhost:8080/news
curl -s -o /dev/null -w 'status %{http_code}\n' http://localhost:8080/news
rm broken
```

Expected: after the copy expires and the origin starts failing, the edge still answers with status 200 and marks it `STALE`.

### Step 5: invalidation by version

```bash
fresh
get 'http://localhost:8080/asset?v=1'
echo 2 > version
get 'http://localhost:8080/asset?v=1'
get 'http://localhost:8080/asset?v=2'
```

Expected: the old address still returns version 1 from cache. The new address returns version 2 at once.

### Break it

The origin builds a script address from a header that the key ignores:

```bash
fresh
get -H 'X-Forwarded-Host: attacker.example' http://localhost:8080/home
get http://localhost:8080/home
```

Expected: the second request sent no such header, yet receives the attacker's script address with `HIT`. Explain how, and think of two fixes before reading on.

One fix is for the edge to overwrite the header, so clients cannot choose it:

```bash
sed -i 's/# forwarded-host/proxy_set_header X-Forwarded-Host $host;/' edge.conf
fresh
get -H 'X-Forwarded-Host: attacker.example' http://localhost:8080/home
get http://localhost:8080/home
```

Expected: both show `localhost`. The other fixes are to stop the origin using the header, which is better still, or to add it to the key.

### Cleanup

Type `exit`. The container and everything in it are removed.

## A real incident: Fastly, 8 June 2021

Fastly, a CDN provider, published a summary. Times are UTC.

Background: a software deployment on 12 May introduced a bug that only certain customer configurations could trigger.

What happened: at 09:47 on 8 June, a customer made a valid configuration change that met those conditions. It caused 85% of the network to return errors.

```mermaid
flowchart LR
    D["12 May: bug deployed, dormant"] --> C["8 June: a valid customer change"]
    C --> E["85% of the network returns errors"]
    E --> X["Configuration disabled"]
    X --> F["95% normal within 49 minutes"]
```

Response: monitoring detected it within a minute. The configuration was identified at 10:27 and disabled, services began recovering at 10:36, and 95% of the network was normal within 49 minutes. A permanent fix began deploying at 17:25.

Lessons:

- A bug can wait weeks for the input that triggers it, so a clean deployment proves little.
- On shared infrastructure, one tenant's input must not be able to affect others.
- Fast detection and a way to disable one configuration limited the damage.
- Your site depends on your CDN. Decide whether you need a way to serve without it.

Source: [Fastly: summary of the June 8 outage](https://www.fastly.com/blog/summary-of-june-8-outage).

## Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| Low hit ratio | Key too broad, short lifetime, cookies | Key settings, cache status header |
| Old content after a release | Long lifetime on the same address | Versioned names, purge |
| Wrong language or device version | Missing item in the key | `Vary` and key settings |
| Users see another's data | Private response cached | Cache rules, key |
| Origin overloaded after a purge | No coalescing or shield | Purge scope, shield |
| Errors in one country only | A problem at one edge location | Location header, provider status |
| Origin attacked directly | Address exposed | Firewall rules, origin authentication |
| Real visitors blocked | Request rules too strict | Rule logs, observe before blocking |

Most CDNs add headers showing hit or miss and which location answered. Read them first.

## At scale

### Operating a CDN

Keep its configuration in version control, deploy rule changes in stages and test cache behaviour automatically, including with two different signed-in users.

### Capacity behind the cache

Size the origin for the day the cache is empty, or know how you will refill it gradually. A high hit ratio can hide an origin that could never cope alone.

### Compute at the edge

Many providers run small functions at the edge for redirects, header changes, authentication checks and personalisation. It cuts round trips, at the cost of logic in another place with tight limits.

### More than one provider

Two CDNs can survive one provider failing. The costs are two configurations, two sets of behaviour, split caches and a way to switch traffic that you have practised.

### What a staff engineer watches

Hit ratio by requests and bytes, origin request rate, error rate by location, purge volume, latency percentiles by region and alerts on sudden traffic changes.

## Interview questions

Answer each out loud before reading the outlines.

### Basic

1. What does a CDN do for latency and for load?
2. What should and should not be cached at the edge?

### Intermediate

3. What is a cache key, and how can it be wrong in both directions?
4. How do you make a new release visible immediately?
   - Follow-up: what about users who already have the old file?
5. What happens when a very popular item expires?

### Senior and staff

6. Design delivery for a video service used worldwide.
7. How would you protect an origin from a large attack?
   - Follow-up: the attack uses valid-looking requests to search.
8. Your CDN provider is down. What can you do?

### Live troubleshooting

9. "Origin traffic tripled overnight, but visitor numbers did not." Investigate.

## Answer outlines

### 1. Latency and load

Short round trips for connections and cached content, warm connections to the origin, and requests absorbed before reaching it.

### 2. What to cache

Static and public content, with deliberate lifetimes. Not personal or secret responses.

### 3. Cache key

Too broad wastes the cache. Too narrow serves wrong or private content and allows poisoning.

### 4. New release

Hashed file names with long lifetimes and short or revalidated pages that point to them. Old files stay available for users on the old page.

### 5. Popular item expires

A rush to the origin. Use coalescing, stale-while-revalidate, a shield and spread expiry times.

### 6. Video

Split into short segments in several qualities, store in object storage, cache segments long with a shield, let the player choose quality, prefill popular content and authorise with expiring signed links.

### 7. Attack

Anycast CDN in front, origin reachable only from it, caching, rate limits and rules, challenges for suspicious clients, protection of costly endpoints and a plan to degrade features. For search, limit per client and account, cache common queries, cap query cost and require sign in if needed.

### 8. Provider down

Without a plan, wait and communicate. With one, switch DNS to a second provider or directly to an origin that can take the load, remembering DNS caching and certificates.

### 9. Origin traffic tripled

Check the hit ratio and what changed: a key or header rule, a new parameter or cookie, shortened lifetimes, a purge, a bot forcing misses or a release with new file names.

## Quick recall

- A CDN serves copies near users.
- The key must contain all that changes the response.
- Version static files.
- Serve stale rather than fail, when safe.
- Coalesce misses.
- Protect the origin, or the edge protects nothing.
- Purges do not reach browsers.

Review these after 1, 3, 7, 21 and 60 days:

1. How does anycast choose a location?
2. What does `s-maxage` affect?
3. What is web cache poisoning?
4. What does a cache lock do?
5. Name three kinds of DDoS attack.
6. Why can a random query parameter be an attack?
7. What triggered Fastly's outage?

## Wrapping up and further reading

A CDN does exactly what your headers and keys tell it, to millions of people. Decide what each response is, who may share it and how you will take it back. Run the poisoning step once, and you will look at request headers differently.

Further reading:

- [RFC 5861: stale-while-revalidate and stale-if-error](https://www.rfc-editor.org/rfc/rfc5861)
- [nginx: the proxy module, including caching](https://nginx.org/en/docs/http/ngx_http_proxy_module.html)
- [Amazon CloudFront: controlling the cache key](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/controlling-the-cache-key.html)
- [Amazon CloudFront: origin shield](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/origin-shield.html)
- [PortSwigger: web cache poisoning](https://portswigger.net/web-security/web-cache-poisoning)
- [Fastly: summary of the June 8 outage](https://www.fastly.com/blog/summary-of-june-8-outage)
