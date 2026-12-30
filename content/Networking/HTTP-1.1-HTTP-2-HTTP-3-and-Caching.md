---
title: "HTTP/1.1, HTTP/2 and HTTP/3: requests, connections and caching"
date: 2026-12-29
tags: networking, http, http/2, http/3, caching, interview
---

Your browser asks for a page and gets `200 OK`. An API call returns `502` once an hour for no obvious reason. A user logs in and, horrifyingly, sees someone else's account. All three come down to how HTTP moves requests, reuses connections and keeps copies.

The short answer is that HTTP is a simple conversation, a request and a response, with rules for what each part means. The three versions keep the same meaning and change how it travels. Caching adds speed, and with it the responsibility to say who may see each copy.

## Why it matters

Nearly every API, website and internal service speaks HTTP. Interviews test status codes, HTTP/2 against HTTP/1.1, idempotency and caching. On call, you read these headers to decide whether the fault is the client, the proxy or your service.

This builds on [TCP internals](TCP-Internals-Handshake-States-and-Congestion-Control.md) and [UDP and QUIC](UDP-and-QUIC.md).

## The pieces involved

```mermaid
flowchart LR
    B["Client"] --> C["CDN or shared cache"]
    C --> P["Load balancer or reverse proxy"]
    P --> A["Application"]
```

Each hop is its own connection. A CDN or proxy may answer from its cache without asking the application, and may add, change or remove headers.

| Term | Meaning |
|---|---|
| Method | What you want done, such as `GET` |
| Path | Which resource |
| Status code | What happened |
| Header | A named detail about the request or response |
| Body | The content, if any |
| Origin | The server that really owns the content |

## A request and a response

HTTP/1.1 is plain text, so you can read it. This is a real exchange from the lab, with some headers removed:

```console
GET /page HTTP/1.1
Host: localhost
Connection: close

HTTP/1.1 200 OK
Content-Length: 6
ETag: "v1"
Cache-Control: max-age=5

hello
```

The first line of the request has the method, path and version. Headers follow, then an empty line, then any body. `Host` is required in HTTP/1.1, so one address can serve many sites.

The receiver must know where a body ends. `Content-Length` gives the size. Chunked encoding sends it in pieces, ending with an empty one. If a proxy and the server behind it disagree about where a request ends, an attacker can hide a second request inside the first, called request smuggling. Keep proxies and servers up to date and reject ambiguous requests.

HTTP is stateless: each request stands alone. Sessions are built on top, usually with cookies or tokens.

## Methods, safety and idempotency

A safe method does not change anything. An idempotent method can be repeated with the same effect as doing it once.

| Method | Purpose | Safe | Idempotent |
|---|---|---|---|
| GET | Read | Yes | Yes |
| HEAD | Read headers only | Yes | Yes |
| POST | Create or act | No | No |
| PUT | Replace | No | Yes |
| PATCH | Change part | No | Not necessarily |
| DELETE | Remove | No | Yes |

This matters for retries. If a connection drops, you do not know whether the server did the work. Repeating a `PUT` is fine. Repeating a `POST` might charge a card twice, so APIs often accept an idempotency key that lets the server recognise a repeat.

The table states what the standard intends. Your own code has to keep the promise: a `GET` that deletes things will be triggered by crawlers and prefetching.

## Status codes

| Code | Meaning | Note |
|---|---|---|
| 200, 201, 204 | Success, created, success with no body | |
| 301, 308 | Permanent redirect | 308 keeps the method |
| 302, 307 | Temporary redirect | 307 keeps the method |
| 304 | Not modified | Use your cached copy |
| 400 | Bad request | Fix the request |
| 401 | Not authenticated | Who are you? |
| 403 | Not allowed | I know, and no |
| 404 | Not found | |
| 409 | Conflict | State has changed |
| 429 | Too many requests | Slow down, see `Retry-After` |
| 500 | Server error | The application failed |
| 502 | Bad gateway | A proxy got a bad or no reply from the server behind it |
| 503 | Unavailable | Overloaded, or no healthy server |
| 504 | Gateway timeout | The server behind took too long |

Telling 502, 503 and 504 apart saves time on call. Each points at a different place to look, although proxies differ a little in how they use them, so check yours.

## Headers that matter

| Header | Why you care |
|---|---|
| `Host` | Which site |
| `Content-Type` | How to read the body |
| `Authorization` | Credentials. Never log it |
| `Cookie` and `Set-Cookie` | Sessions. Use `Secure`, `HttpOnly` and `SameSite` |
| `Cache-Control` | Who may keep a copy, and for how long |
| `ETag` | A version label for the content |
| `Vary` | Which request headers change the response |
| `Retry-After` | When to try again |
| `X-Forwarded-For` | Client address behind proxies, which can be forged |

The [scalability article](../Software%20Engineering/System%20Design/Scalability-Building-Blocks.md) explains how to read `X-Forwarded-For` safely.

## Connections: HTTP/1.1, HTTP/2 and HTTP/3

Opening a connection costs a TCP handshake and usually a TLS one. So connections are reused.

```mermaid
flowchart TD
    subgraph one["HTTP/1.1: one request at a time on a connection"]
        A1["Request 1 and reply"] --> A2["Request 2 and reply"]
    end
    subgraph two["HTTP/2: many streams on one connection"]
        B1["Frames of 1, 2 and 3 interleaved"]
    end
    subgraph three["HTTP/3: independent streams over QUIC"]
        C1["A lost packet holds back only its own stream"]
    end
```

| | HTTP/1.1 | HTTP/2 | HTTP/3 |
|---|---|---|---|
| Format | Text | Binary frames | Binary frames |
| Transport | TCP | TCP | QUIC over UDP |
| Requests per connection at once | One, in practice | Many | Many |
| Header compression | None | HPACK | QPACK |
| What one lost packet stalls | That connection's request | All streams | Only affected streams |

In HTTP/1.1, a slow response blocks the ones behind it, called head-of-line blocking. Pipelining was meant to help but is rarely used. Browsers open several connections per site instead.

HTTP/2 splits messages into frames tagged with a stream number, so replies can arrive in any order. It removes the blocking in HTTP, but TCP below still delivers in order. Server push, once a feature, has been dropped by major browsers.

HTTP/3 moves to QUIC, which fixes that lower layer and combines the handshakes. Clients discover it through `Alt-Svc` or DNS and fall back to TCP.

The method, status codes and headers mean the same in all three.

### The keep-alive race

A proxy keeps idle connections to your server for reuse. If the server closes one just as the proxy sends a request on it, the request fails and the client may see a 502. AWS advises checking that a target's keep-alive duration is not shorter than the load balancer's idle timeout. The general rule: the side that receives requests should wait longer than the side that sends them.

## Caching

A response can be stored by the browser, a private cache, or by a CDN or proxy, a shared cache.

### Who may store it, and for how long

| Directive | Meaning |
|---|---|
| `max-age=60` | Fresh for 60 seconds |
| `s-maxage=60` | The same, for shared caches only |
| `private` | Only the user's own cache |
| `public` | Shared caches may store it |
| `no-cache` | May store, but must check with the origin before using |
| `no-store` | Do not keep it |
| `stale-while-revalidate=30` | Serve the old copy briefly while fetching a new one |

`no-cache` does not mean "do not cache". For secrets and personal data use `no-store`, or at least `private`.

### Freshness and revalidation

```mermaid
sequenceDiagram
    participant C as Client
    participant S as Cache
    participant O as Origin
    C->>S: GET /page
    S->>O: GET /page
    O-->>S: 200 with ETag v1, max-age 5
    S-->>C: 200
    C->>S: GET /page, within 5 seconds
    S-->>C: 200 from cache
    C->>S: GET /page, later
    S->>O: GET /page, If-None-Match v1
    O-->>S: 304 Not Modified
    S-->>C: 200 from cache
```

When a copy is stale, the cache asks whether it has changed. A `304` has no body, so it saves the transfer but not the round trip.

### The cache key

A shared cache finds copies by a key, normally the method and URL. If the response also depends on a header, such as language or compression, say so with `Vary`. If it depends on who is logged in, it should not be in a shared cache at all.

For static files, put a version or content hash in the name, such as `app.3f2a.js`, and cache it for a year. A new version gets a new address, so nothing needs purging.

## Common mistakes

### Sending personal data without cache rules

Wrong: relying on the CDN's defaults. Right: mark it `private` or `no-store`, and configure the cache not to override that.

### Ignoring the cache key

A response that varies by language, served to everyone under one key, gives the wrong language to some.

### Retrying POST blindly

Use an idempotency key, or do not retry.

### No timeouts

A client with no timeout waits forever and holds resources.

### Returning 200 for errors

Monitoring and caches then treat failures as success.

### A new connection for every request

It pays the handshake each time and can exhaust ports. Use a pooled client.

## Hands-on lab

Goal: read raw HTTP, see connection reuse and multiplexing, watch a cache work and reproduce a leak of private data.

```mermaid
flowchart LR
    C["curl"] --> N["nginx: 8080 and 8443"]
    N --> A["Python app on 9000"]
```

You need Docker. No special privileges are needed, and all users and data are made up.

### Setup

```bash
docker run --rm -it ubuntu:24.04 bash
```

Inside the container:

```bash
apt-get update && apt-get install -y nginx curl openssl python3 bc
```

Make a certificate and a small application. `/slow` takes half a second, `/page` can be cached and `/profile` is private:

```bash
mkdir -p /lab/cache && cd /lab
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -days 1 \
  -keyout key.pem -out cert.pem -subj /CN=localhost -addext subjectAltName=DNS:localhost 2>/dev/null

cat > app.py <<'PY'
import time
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

class App(BaseHTTPRequestHandler):
    def reply(self, status, body=b"", **headers):
        self.send_response(status)
        for name, value in headers.items():
            self.send_header(name.replace("_", "-"), value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.startswith("/slow"):
            time.sleep(0.5)
            self.reply(200, b"done\n")
        elif self.path == "/page":
            headers = {"ETag": '"v1"', "Cache_Control": "max-age=5"}
            if self.headers.get("If-None-Match") == '"v1"':
                self.reply(304, **headers)
            else:
                self.reply(200, b"hello\n", **headers)
        elif self.path == "/profile":
            cookie = SimpleCookie(self.headers.get("Cookie", ""))
            user = cookie["user"].value if "user" in cookie else "nobody"
            self.reply(200, f"private data of {user}\n".encode(), Cache_Control="private")
        else:
            self.reply(404, b"not found\n")

ThreadingHTTPServer(("127.0.0.1", 9000), App).serve_forever()
PY
```

Put nginx in front. Newer nginx versions write `http2 on;` as its own line. The one in Ubuntu 24.04 uses the form below:

```bash
cat > nginx.conf <<'EOF'
pid /lab/nginx.pid;
error_log /lab/error.log;
events {}
http {
    access_log /lab/access.log;
    proxy_cache_path /lab/cache keys_zone=lab:1m;
    server {
        listen 8080;
        listen 8443 ssl http2;
        ssl_certificate /lab/cert.pem;
        ssl_certificate_key /lab/key.pem;
        add_header X-Cache-Status $upstream_cache_status;
        location / {
            proxy_pass http://127.0.0.1:9000;
        }
        location = /page {
            proxy_pass http://127.0.0.1:9000;
            proxy_cache lab;
            proxy_cache_revalidate on;
        }
        location = /profile {
            proxy_pass http://127.0.0.1:9000;
            proxy_cache lab;
            # break-it
        }
    }
}
EOF
python3 app.py >app.log 2>&1 &
sleep 1
nginx -c /lab/nginx.conf
```

### Step 1: speak HTTP by hand

```bash
exec 3<>/dev/tcp/127.0.0.1/8080
printf 'GET /page HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n' >&3
cat <&3
exec 3<&-
curl -sv --cacert cert.pem https://localhost:8443/page
```

Expected: the first prints a readable HTTP/1.1 response. In the second, `ALPN: server accepted h2` shows HTTP/2 being chosen during the TLS handshake.

### Step 2: reuse a connection

```bash
U=https://localhost:8443/page
curl -s --cacert cert.pem -o /dev/null -w 'new connections %{num_connects}, handshake %{time_appconnect}\n' "$U?n=[1-3]"
for i in 1 2 3; do curl -s --cacert cert.pem -o /dev/null -w 'new connections %{num_connects}, handshake %{time_appconnect}\n' "$U"; done
```

Expected: one command opens one connection for three requests. Three commands open three.

### Step 3: multiplexing

```bash
run() {
  start=$(date +%s.%N)
  connections=$(curl -s --cacert cert.pem -o /dev/null -w '%{num_connects}\n' "$@" "https://localhost:8443/slow?n=[1-6]" | paste -sd+ | bc)
  echo "$*: $connections connection(s), $(echo "$(date +%s.%N) - $start" | bc | cut -c1-4) seconds"
}
run --http1.1
run --http2
run --http1.1 --parallel
run --http2 --parallel
```

Expected: about 3 seconds for the first two, because requests go one after another. HTTP/1.1 in parallel takes about half a second with six connections. HTTP/2 does the same with one.

### Step 4: watch the cache

```bash
show() { curl -s --cacert cert.pem -D - -o /dev/null "$@" | grep -iE '^HTTP|x-cache|cache-control|etag' | tr -d '\r' | paste -sd' '; }
rm -rf cache/*
show $U
show $U
sleep 6
show $U
show -H 'If-None-Match: "v1"' $U
```

Expected: `MISS`, then `HIT`, then `REVALIDATED`, then a `304`.

### Break it

Two users ask for their profile:

```bash
P=https://localhost:8443/profile
curl -s --cacert cert.pem -b user=alice $P
curl -s --cacert cert.pem -b user=bob $P
```

Each sees their own data. Now someone "improves performance":

```bash
sed -i 's/# break-it/proxy_ignore_headers Cache-Control; proxy_cache_valid 200 1m;/' nginx.conf
nginx -c /lab/nginx.conf -s reload; sleep 1
curl -s --cacert cert.pem -b user=alice $P
curl -s --cacert cert.pem -b user=bob $P
show -b user=bob $P
```

Expected: Bob receives `private data of alice`, with `x-cache-status: HIT`. Explain why before reading on.

The application said `private`. The new line told nginx to ignore that, and the cache key is only the URL, so the first answer is served to everyone.

Fix it, and clear what was already cached:

```bash
sed -i 's/proxy_ignore_headers Cache-Control; proxy_cache_valid 200 1m;/# break-it/' nginx.conf
rm -rf cache/*
nginx -c /lab/nginx.conf -s reload; sleep 1
curl -s --cacert cert.pem -b user=alice $P
curl -s --cacert cert.pem -b user=bob $P
```

### Cleanup

Type `exit`. The container and everything in it are removed.

## A real incident: Steam shows other people's pages

Valve published an account of 25 December 2015. Times are Pacific.

Background: a denial-of-service attack hit the Steam Store that morning, with traffic reaching 2,000% of the average during a major sale.

What happened: to protect the servers, a caching partner deployed new caching rules. A second configuration, during a second wave of the attack, wrongly cached traffic for signed-in users. Some people were then shown pages generated for others.

Impact: between 11:50 and 13:20, store page requests for about 34,000 users, containing sensitive personal information, may have been returned to other users. Depending on the page, this could include a billing address, an email address, purchase history and some digits of a phone or card number. Valve said full card numbers and passwords were not included.

Response: once identified, Valve took the store down, deployed a new configuration, reviewed all caching rules and purged cached data on the edge servers before bringing it back.

```mermaid
flowchart LR
    A["Attack"] --> R["Emergency caching rules"]
    R --> E["Signed-in pages cached"]
    E --> L["Other users see them"]
    L --> S["Store taken down and caches purged"]
```

Lessons:

- A change made under pressure can cause worse harm than the problem it addresses. Review and test it all the same.
- Test cache rules with two different signed-in users.
- Fail safe: when unsure, do not cache responses to authenticated requests.
- Have a fast way to purge a cache.

Source: [Valve: update on Christmas issues](https://store.steampowered.com/oldnews/19852).

## Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| Occasional 502 behind a load balancer | Backend closes idle connections first | Keep-alive times on both sides |
| 503 under load | No healthy targets or shedding | Health checks, capacity |
| 504 | Slow backend | Backend latency against proxy timeout |
| Users see old content | Long `max-age`, no versioned names | Cache headers, `Age`, CDN status header |
| Users see someone else's data | Private response cached | Cache key and `Cache-Control` |
| Redirect loop | Proxy and app disagree about HTTPS | `X-Forwarded-Proto`, redirect rules |
| 413 or 431 | Body or headers too large | Limits at each hop, cookie size |
| Load not spreading with HTTP/2 | One long connection per client | Request-level balancing |

`curl -sv`, the response headers and each hop's access log will answer most of these. Give each request an ID and pass it through every hop, so you can follow one request.

## At scale

### Balancing HTTP/2 and gRPC

A connection-level balancer sends everything on one long connection to one server. With HTTP/2 or gRPC, balance per request with a layer 7 proxy or in the client, and limit connection age so new servers receive traffic.

### Protecting the server

Multiplexing lets one connection create much work. In 2023, attackers opened and immediately cancelled streams in very large numbers, known as [HTTP/2 Rapid Reset](https://blog.cloudflare.com/technical-breakdown-http2-rapid-reset-ddos-attack/). Keep servers patched and set limits on streams, header sizes and request rate.

### Timeouts and retries

Each hop should allow a little less than the one before it, so the outer caller does not give up while inner work continues. Retry only what is safe, with backoff and a budget, and in one layer rather than all.

### Caching as capacity

A high cache hit ratio hides how small the origin is. Know what happens after a purge or when a popular item expires, and use request coalescing so that one miss fetches for many.

### What a staff engineer watches

Rate, errors and latency percentiles by route and status; connection reuse; cache hit ratio; upstream connection errors; and request and response sizes.

## Interview questions

Answer each out loud before reading the outlines.

### Basic

1. What is the difference between `PUT` and `POST`?
   - Follow-up: what does idempotent mean, and why care?
2. Explain 401 against 403, and 502 against 504.

### Intermediate

3. What does HTTP/2 improve over HTTP/1.1?
   - Follow-up: what problem remains, and what fixes it?
4. Explain `no-cache`, `no-store` and `private`.
5. How does a conditional request work?

### Senior and staff

6. A service behind a load balancer returns rare 502s. Investigate.
7. After moving to gRPC, one server is far busier than the others. Why?
8. Design caching for a site with static files, public pages and account pages.
9. How would you make a payment API safe to retry?

### Live troubleshooting

10. "A user says they saw another customer's name on their dashboard." What do you do?

## Answer outlines

### 1. PUT and POST

`PUT` replaces a resource at a known address and is idempotent. `POST` asks the server to process or create, and repeating it may create duplicates. Idempotency decides whether a retry is safe.

### 2. Codes

401 means not authenticated, 403 authenticated but not permitted. 502 means a bad or missing reply from the upstream, 504 that the upstream took too long.

### 3. HTTP/2

Multiplexed streams on one connection, binary framing and header compression. A lost TCP packet still stalls every stream. HTTP/3 over QUIC limits that to affected streams.

### 4. Directives

`no-cache` allows storing but requires revalidation. `no-store` forbids storing. `private` allows only the user's own cache.

### 5. Conditional requests

The client or cache sends the `ETag` in `If-None-Match`. If unchanged the server returns 304 with no body, otherwise 200 with new content.

### 6. Rare 502s

Read the balancer logs for the reason. Compare idle and keep-alive timeouts, check backend restarts and deployments without draining, crashes, memory kills, oversized or malformed headers and connection limits.

### 7. gRPC imbalance

Long-lived HTTP/2 connections and connection-level balancing. Use request-level balancing or client-side balancing, and set a maximum connection age.

### 8. Caching design

Static files with hashed names cached for a year. Public pages with short `max-age`, revalidation and purge on change. Account pages `private` or `no-store`, with the CDN set not to cache requests that carry credentials. Test with two users.

### 9. Payments

The client sends a unique idempotency key. The server stores the key with the result in the same transaction as the work, returns the stored result for repeats, rejects a key reused with different content and expires keys after a stated period.

### 10. Another customer's data

Treat it as a security incident: escalate, preserve evidence, stop caching or take the path offline, purge caches, then find the cause, such as a cache rule, a shared variable between requests or an authorization gap. Work out who was affected and follow the notification process.

## Quick recall

- Same meaning across versions, different transport.
- Safe: changes nothing. Idempotent: repeat without extra effect.
- 502 bad reply, 503 unavailable, 504 too slow.
- HTTP/2 multiplexes, TCP still blocks, HTTP/3 does not across streams.
- `no-cache` revalidates, `no-store` forbids.
- Never share-cache signed-in responses.
- Receivers keep idle connections longer than senders.

Review these after 1, 3, 7, 21 and 60 days:

1. Which methods are idempotent?
2. What is the difference between 307 and 302?
3. What does `Vary` do?
4. What does a 304 save?
5. What is request smuggling?
6. Why can HTTP/2 upset load balancing?
7. What does ALPN decide?
8. What caused Steam users to see each other's pages?

## Wrapping up and further reading

When something is wrong over HTTP, read the status, the headers and which hop answered. When you design, decide for every response who may keep it and for how long. Run the leak exercise once, because it makes that second question hard to forget.

Further reading:

- [RFC 9110: HTTP semantics](https://www.rfc-editor.org/rfc/rfc9110)
- [RFC 9111: HTTP caching](https://www.rfc-editor.org/rfc/rfc9111)
- [RFC 9112: HTTP/1.1](https://www.rfc-editor.org/rfc/rfc9112)
- [RFC 9113: HTTP/2](https://www.rfc-editor.org/rfc/rfc9113)
- [RFC 9114: HTTP/3](https://www.rfc-editor.org/rfc/rfc9114)
- [nginx: the proxy module](https://nginx.org/en/docs/http/ngx_http_proxy_module.html)
- [AWS: troubleshoot your Application Load Balancer](https://docs.aws.amazon.com/elasticloadbalancing/latest/application/load-balancer-troubleshooting.html)
- [Valve: update on Christmas issues](https://store.steampowered.com/oldnews/19852)
