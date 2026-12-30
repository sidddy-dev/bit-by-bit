---
title: "Proxies and API gateways: timeouts, retries and WebSockets"
date: 2026-12-29
tags: networking, proxy, api gateway, nginx, envoy, websockets, retries, interview
---

A request that should fail after 30 seconds takes 90. One click creates two orders, although the client only sent one. A WebSocket disconnects every 60 seconds on the dot. In each case the client and the application look innocent. What sits between them?

The short answer is one or more proxies: programs that receive a request and make another one on someone's behalf. They add useful things, such as routing and protection, and they make their own decisions about waiting and retrying. Those decisions cause a surprising share of production faults.

## Why it matters

A request often crosses a content delivery network, a load balancer, a gateway and a service mesh sidecar before reaching your code. Interviewers ask about forward and reverse proxies, gateways, timeouts and retry storms. On call, knowing which hop produced an error is half the work.

This builds on [HTTP](HTTP-1.1-HTTP-2-HTTP-3-and-Caching.md), [TLS](TLS-Handshake-SNI-ALPN-and-Mutual-TLS.md) and [load balancing](Load-Balancing-Algorithms-Health-Checks-and-Draining.md).

## The pieces involved

```mermaid
flowchart LR
    U["User in an office"] --> F["Forward proxy"]
    F --> I["Internet"]
    I --> R["Reverse proxy or API gateway"]
    R --> A["Service A"]
    R --> B["Service B"]
```

| Term | Acts for | Typical job |
|---|---|---|
| Forward proxy | Clients | Control and record outgoing traffic |
| Reverse proxy | Servers | Receive requests and pass them to backends |
| API gateway | Your APIs | A reverse proxy with authentication, limits and routing |
| Sidecar proxy | One service | Handle its traffic in a service mesh |
| Upstream | | The server a proxy sends to |

## Forward proxies

A forward proxy sits on the client's side. The client is configured to use it, often with the `HTTPS_PROXY` variable. Companies use one to control and log what leaves the network.

For plain HTTP the proxy sees everything. For HTTPS the client asks it to open a tunnel with `CONNECT`, and then speaks TLS through it.

```mermaid
sequenceDiagram
    participant C as Client
    participant P as Forward proxy
    participant S as Server
    C->>P: CONNECT api.example.com:443
    P->>S: open a TCP connection
    P-->>C: 200, tunnel ready
    C->>S: TLS handshake and requests, through the tunnel
```

The proxy then sees the host and port but not the path or content. Some corporate proxies go further and decrypt: they present their own certificate, which works only because company devices trust the company's authority. A tool with its own trust store then fails with a certificate error.

## Reverse proxies and API gateways

A reverse proxy sits in front of your servers. Clients think they are talking to the service. It can terminate TLS, choose a backend, cache, compress and hide the internal layout.

An API gateway is a reverse proxy focused on APIs. It commonly adds authentication, rate limits, request validation, routing by path or version and usage records.

```mermaid
flowchart TD
    Q["Request"] --> T["End TLS"]
    T --> AU["Check identity"]
    AU --> RL["Apply rate limit"]
    RL --> RT["Choose a route"]
    RT --> UP["Call the upstream, with a timeout"]
```

Keep business rules out of it. A gateway that every team must change becomes a queue for the whole company, and one bad change there affects everything.

## NGINX and Envoy

NGINX is a widely used web server and reverse proxy, configured in files that it reloads. Envoy is a proxy built for service to service traffic, and many service meshes and gateways use it.

| Envoy term | Meaning |
|---|---|
| Listener | Where it accepts connections |
| Filter | A step applied to traffic |
| Route | Rule matching a request to a cluster |
| Cluster | A named group of upstream servers |
| Endpoint | One server in a cluster |

Envoy can receive listeners, routes, clusters and endpoints from a control plane while running, through what are called xDS APIs. That is how a mesh updates thousands of proxies without restarts. It also has outlier detection, which ejects a server that keeps failing real requests.

The split between the control plane, which decides, and the data plane, which carries traffic, is worth naming in an interview. A fault in the control plane can spread to every proxy at once.

## Headers and client identity

A proxy makes a new connection, so the server sees the proxy's address. The original is passed in `X-Forwarded-For`, and the scheme in `X-Forwarded-Proto`.

Each proxy usually appends to the list, so anything the client sent stays on the left. In the lab, a client that sent a made-up address produced:

```text
X-Forwarded-For=203.0.113.66, 127.0.0.1
```

Read from the right, skipping only proxies you control. The same rule applies to any identity header: the edge proxy must remove what arrives from outside before adding its own.

Add a request ID at the edge and log it at every hop.

## Timeouts

A proxy waits on the client, to connect to the upstream and for the response. Each has its own setting.

| Error | Meaning |
|---|---|
| 502 | The upstream refused, reset or sent an invalid reply |
| 503 | Nothing available to send to, or a limit reached |
| 504 | The upstream did not answer in time |

Timeouts should shrink as you go inward. If the outer layer gives up after 10 seconds and an inner one waits 60, the inner work continues for nobody.

```mermaid
flowchart LR
    C["Client: 10s"] --> G["Gateway: 8s"] --> S["Service: 6s"] --> D["Database: 4s"]
```

A read timeout usually measures silence, the gap between two reads, not the total time. A slow trickle can run far longer than the number suggests. And a retry gets its own timeout: in the lab, a 1 second read timeout produced a 504 after 2 seconds, because the proxy tried a second backend.

## Retries

Retrying hides brief failures. It also repeats work and adds load exactly when a system is weakest.

### Only retry what is safe

A timeout does not mean the work was not done. NGINX will not retry a `POST` that has already been sent to an upstream unless you allow it with `non_idempotent`. Turning that on in the lab made two requests create three orders.

The rule rests on the method, not on what your code does. A `GET` with side effects will be retried.

### Retries multiply

```mermaid
flowchart LR
    A["Client: 3 tries"] --> B["Gateway: 3 tries"] --> C["Mesh: 3 tries"] --> D["Database: up to 27 calls"]
```

### Keep them under control

- Retry in one layer, usually the one closest to the failure or the one that knows the request is safe.
- Wait longer between tries, with some randomness.
- Set a budget, for example retries no more than a small fraction of requests.
- Stop sending to a failing dependency for a while, which is called circuit breaking.
- Do not retry errors that will not change, such as 400 or 403.

## WebSockets and long-lived connections

A WebSocket starts as an HTTP request asking to upgrade. The server replies `101 Switching Protocols`, and from then on both sides can send at any time.

```mermaid
sequenceDiagram
    participant C as Client
    participant P as Proxy
    participant S as Server
    C->>P: GET with Upgrade: websocket
    P->>S: GET with Upgrade: websocket
    S-->>P: 101 Switching Protocols
    P-->>C: 101 Switching Protocols
    C->>S: messages, both ways
    S->>C: messages, both ways
```

`Upgrade` applies to one hop only, so a proxy does not pass it on by itself. In NGINX you must set the headers. It also closes a connection that stays silent for longer than the read timeout, 60 seconds by default, so send pings more often than that.

Long-lived connections also change operations. Deployments must close them gently, clients must reconnect with random delays and balancing happens only at connection time.

## Common mistakes

### The same timeout at every layer

Wrong: 60 seconds everywhere. Right: shorter as you go inward, leaving room for any retry.

### Retrying in every layer

A small fault becomes a flood.

### Trusting forwarded headers

Anything from outside can be forged.

### Forgetting the upgrade headers

The handshake fails with a 4xx that looks like an application bug.

### Treating a 504 as "nothing happened"

The upstream may have finished after the proxy stopped waiting.

### Rolling out proxy configuration everywhere at once

A shared proxy is a shared way to fail.

## Hands-on lab

Goal: see what a forward proxy can read, forge a header, cause 502 and 504, create a duplicate order with a retry and fix a WebSocket.

```mermaid
flowchart LR
    C["curl"] --> T["tinyproxy 8888"]
    T --> N["nginx 8080 and 8443"]
    C --> N
    N --> A["backend a"]
    N --> B["backend b"]
```

You need Docker. No special privileges are needed.

### Setup

```bash
docker run --rm -it ubuntu:24.04 bash
```

Inside the container:

```bash
apt-get update && apt-get install -y nginx tinyproxy curl openssl python3
```

Make a certificate, two backends and a small WebSocket client:

```bash
mkdir -p /lab && cd /lab
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -days 1 \
  -keyout key.pem -out cert.pem -subj /CN=localhost -addext subjectAltName=DNS:localhost 2>/dev/null

cat > app.py <<'PY'
import base64
import hashlib
import os
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

name, port = sys.argv[1], int(sys.argv[2])

class App(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def reply(self, status, text):
        body = (text + "\n").encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.startswith("/ws"):
            return self.websocket()
        if self.path.startswith("/slow"):
            time.sleep(3)
        if self.path.startswith("/order"):
            self.order()
        self.reply(200, f"{name} X-Forwarded-For={self.headers.get('X-Forwarded-For')}")

    def do_POST(self):
        self.order()
        self.reply(200, f"{name} created")

    def order(self):
        with open("orders.log", "a") as log:
            log.write(f"{name} {self.command}\n")  # the work happens here
        if os.path.exists(f"slow-{name}"):
            time.sleep(3)

    def websocket(self):
        if self.headers.get("Upgrade", "").lower() != "websocket":
            return self.reply(400, "not an upgrade request")
        key = self.headers["Sec-WebSocket-Key"] + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
        self.send_response(101)
        self.send_header("Upgrade", "websocket")
        self.send_header("Connection", "Upgrade")
        self.send_header("Sec-WebSocket-Accept", base64.b64encode(hashlib.sha1(key.encode()).digest()).decode())
        self.end_headers()
        self.rfile.read(1)  # stay open until the other side goes away
        self.close_connection = True

    def log_message(self, *args):
        pass

class Server(ThreadingHTTPServer):
    def handle_error(self, request, client_address):
        # the proxy gives up on slow requests; report everything else
        if not isinstance(sys.exception(), (BrokenPipeError, ConnectionResetError)):
            super().handle_error(request, client_address)

Server(("127.0.0.1", port), App).serve_forever()
PY

cat > ws_client.py <<'PY'
import base64
import os
import socket
import time

conn = socket.create_connection(("127.0.0.1", 8080), timeout=15)
key = base64.b64encode(os.urandom(16)).decode()
conn.sendall(
    "GET /ws HTTP/1.1\r\nHost: localhost\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
    f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n".encode()
)
status = conn.recv(1000).split(b"\r\n")[0].decode()
print(status)
if "101" in status:
    start = time.time()
    while conn.recv(1000):
        pass
    print(f"closed after {time.time() - start:.0f}s of silence")
PY
```

Configure both proxies and start everything. The timeouts are very short so you can see them:

```bash
cat > nginx.conf <<'EOF'
pid /lab/nginx.pid;
error_log /lab/error.log;
events {}
http {
    log_format hops '$request_method $uri status=$status upstream=$upstream_addr upstream_status=$upstream_status';
    access_log /lab/access.log hops;
    upstream pair {
        server 127.0.0.1:9001 max_fails=0;
        server 127.0.0.1:9002 max_fails=0;
    }
    server {
        listen 8080;
        listen 8443 ssl;
        ssl_certificate /lab/cert.pem;
        ssl_certificate_key /lab/key.pem;
        proxy_http_version 1.1;
        proxy_connect_timeout 1s;
        proxy_read_timeout 1s;

        location / {
            proxy_pass http://pair;
            proxy_set_header Host $host;
            proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
            proxy_next_upstream error timeout;
        }
        location /dead {
            proxy_pass http://127.0.0.1:9999;
        }
        location /ws {
            proxy_pass http://127.0.0.1:9001;
            proxy_read_timeout 3s;
            # upgrade
        }
    }
}
EOF
cat > tinyproxy.conf <<'EOF'
Port 8888
Listen 127.0.0.1
Allow 127.0.0.1
LogFile "/lab/tinyproxy.log"
LogLevel Connect
ConnectPort 8443
EOF

python3 app.py a 9001 & python3 app.py b 9002 &
sleep 1
nginx -c /lab/nginx.conf
tinyproxy -c /lab/tinyproxy.conf
sleep 1
```

### Step 1: what a forward proxy sees

```bash
curl -s -x http://127.0.0.1:8888 'http://127.0.0.1:8080/headers?token=abc'
curl -s -x http://127.0.0.1:8888 --cacert cert.pem 'https://localhost:8443/headers?token=xyz'
grep -oE '(GET|CONNECT) [^ ]+ HTTP/1.1' tinyproxy.log
```

Expected: the log has the full URL, token included, for HTTP. For HTTPS it has only `CONNECT localhost:8443`. It is also a reason not to put secrets in URLs.

### Step 2: forge a client address

```bash
curl -s http://127.0.0.1:8080/headers
curl -s -H 'X-Forwarded-For: 203.0.113.66' http://127.0.0.1:8080/headers
```

Expected: the made-up address appears first in the list the backend receives.

### Step 3: timeouts

```bash
curl -s -o /dev/null -w 'slow backend: %{http_code} after %{time_total}s\n' http://127.0.0.1:8080/slow
curl -s -o /dev/null -w 'no backend:   %{http_code} after %{time_total}s\n' http://127.0.0.1:8080/dead
```

Expected: 504 after about 2 seconds, although the timeout is 1, and 502 almost at once.

### Step 4: what gets retried

Make backend `a` slow after it has done its work:

```bash
touch slow-a
rm -f orders.log
for i in 1 2; do curl -s -o /dev/null -w 'GET %{http_code}\n' http://127.0.0.1:8080/order; done
sleep 3; sort orders.log | uniq -c
rm -f orders.log
for i in 1 2; do curl -s -o /dev/null -w 'POST %{http_code}\n' -X POST http://127.0.0.1:8080/order; done
sleep 3; sort orders.log | uniq -c
tail -4 access.log
```

Expected: both `GET` calls succeed but the work ran three times. One `POST` returns 504 and is not retried, so the work ran twice. The access log shows two upstream addresses where a retry happened. Notice that the failed `POST` still did its work.

### Break it

Someone wants to get rid of those 504s:

```bash
sed -i 's/proxy_next_upstream error timeout;/proxy_next_upstream error timeout non_idempotent;/' nginx.conf
nginx -c /lab/nginx.conf -s reload; sleep 1
rm -f orders.log
for i in 1 2; do curl -s -o /dev/null -w 'POST %{http_code}\n' -X POST http://127.0.0.1:8080/order; done
sleep 3; sort orders.log | uniq -c
tail -2 access.log
```

Expected: two requests, two successes and three orders. The errors are gone and the data is wrong. Put it back, and think about how an idempotency key would make this safe:

```bash
sed -i 's/ non_idempotent;/;/' nginx.conf
nginx -c /lab/nginx.conf -s reload; sleep 1
rm slow-a
```

### Step 5: fix a WebSocket

```bash
python3 ws_client.py
sed -i 's|# upgrade|proxy_set_header Upgrade $http_upgrade;\n            proxy_set_header Connection "upgrade";|' nginx.conf
nginx -c /lab/nginx.conf -s reload; sleep 1
python3 ws_client.py
```

Expected: first `400 Bad Request`, then `101 Switching Protocols`, closed after 3 seconds of silence. To keep it open, the two sides would need to send pings more often than that.

### Cleanup

Type `exit`. The container and everything in it are removed.

## A real incident: one rule stops Cloudflare's proxies

Cloudflare published a detailed account of 2 July 2019. Times are UTC.

Background: its proxies run a web application firewall whose rules inspect requests. Rule changes were allowed to reach the whole network at once, unlike software releases, which went out in stages.

What happened: at 13:42 a new rule was deployed. It contained a regular expression that backtracked enormously, exhausting the CPU on the cores serving web traffic worldwide. Visitors saw 502 errors. The rule was in a mode that only observed, but it still had to run.

```mermaid
flowchart TD
    R["New firewall rule"] --> G["Sent everywhere in seconds"]
    G --> C["CPU exhausted"]
    C --> E["502 errors worldwide"]
    E --> T["Internal tools behind the same service also hard to reach"]
```

Detection and response: alerts fired within minutes. At 14:07 the team switched off the firewall globally, and traffic was back to normal by 14:09. Reaching the control to do it was slowed because some internal tools depended on Cloudflare's own services. The firewall was re-enabled at 14:52.

Contributing factors the post names include tests that did not check CPU use and a process that allowed this kind of change to go global immediately.

Lessons:

- Configuration is code. Roll it out in stages.
- A proxy's per-request work is a shared resource. Bound it.
- Keep an emergency switch, and make sure you can reach it when your own product is down.
- Test for resource use, not only correct answers.

Source: [Cloudflare: details of the outage on July 2, 2019](https://blog.cloudflare.com/details-of-the-cloudflare-outage-on-july-2-2019/).

## Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| Error page looks unlike your app | A proxy produced it | Server header, request ID, each hop's log |
| Takes longer than any timeout | Retries, or a silence-based timeout | Upstream addresses in the log |
| Duplicate actions | Retry at a proxy or client | Attempts per request ID |
| WebSocket fails to connect | Upgrade headers dropped or blocked | Status of the handshake |
| Disconnects at regular intervals | An idle or maximum duration timeout | Each hop's timeout |
| Certificate error only on work machines | Proxy that decrypts traffic | Certificate issuer |
| Works without the proxy variable | Forward proxy rules | Proxy log, `NO_PROXY` |
| 413 or 431 | Size limits | Body and header limits per hop |

## At scale

### Gateways as shared infrastructure

Everyone depends on it, so run several across zones, limit what one tenant or route can consume, and separate critical traffic where it matters. Deploy configuration gradually and be able to roll it back fast.

### Service mesh

A sidecar next to each service gives mutual TLS, retries, timeouts and metrics without changing code. It adds a hop, memory, a control plane to operate and one more place to look. It pays off when many teams and languages need the same behaviour.

### What a staff engineer watches

Requests, errors and latency by route and upstream; the ratio of retries to requests; upstream connection failures; configuration version on each proxy; and proxy CPU and memory.

### Trade-offs

| Choice | You gain | You pay |
|---|---|---|
| Central gateway | One place for policy | A shared failure point and a bottleneck for change |
| Sidecars | Per service control | Resources and complexity |
| Library in each service | No extra hop | One version per language to maintain |

## Interview questions

Answer each out loud before reading the outlines.

### Basic

1. What is the difference between a forward and a reverse proxy?
2. What does an API gateway add to a reverse proxy?
   - Follow-up: what should not go in it?

### Intermediate

3. How would you set timeouts across four layers?
4. Which requests may a proxy retry?
   - Follow-up: what is a retry storm?
5. Why might a WebSocket fail through a proxy?

### Senior and staff

6. A brief database slowdown turned into a long outage. How could retries be the reason?
7. Do you need a service mesh?
8. How do you roll out a risky gateway rule safely?

### Live troubleshooting

9. "Clients see 504, but the orders are being created." Explain and fix.

## Answer outlines

### 1. Forward and reverse

A forward proxy acts for clients going out. A reverse proxy acts for servers receiving. For HTTPS, a forward proxy tunnels with `CONNECT` unless it decrypts.

### 2. Gateway

Authentication, rate limits, routing, validation and usage records. Not business logic, which would make it a shared bottleneck.

### 3. Timeouts

Start from the user's limit and give each inner layer less, allowing for retries. Know whether each timeout measures total time or silence, and pass deadlines on where the protocol allows.

### 4. Retries

Idempotent requests, or ones with idempotency keys, on transient errors, with backoff, jitter and a budget, in one layer. A retry storm is many layers or clients retrying together and multiplying load.

### 5. WebSocket

Upgrade headers not forwarded, a forward proxy or firewall blocking it, an idle timeout or a balancer that does not support it.

### 6. Slowdown to outage

Timeouts trigger retries while the first attempts still run, so load multiplies, queues grow and recovery is prevented. Fix with deadlines, budgets, circuit breaking and shedding.

### 7. Mesh

Say what problem it solves. With few services and one language, libraries or the gateway may be enough. With many teams needing mutual TLS and uniform traffic control, it can earn its cost.

### 8. Risky rule

Version it, test behaviour and resource use, run it observing on a small slice, expand in stages with automatic rollback, and keep a global switch that does not depend on the gateway.

### 9. 504 with orders created

The upstream finishes after the proxy stops waiting. Make creation idempotent, align timeouts with real latency, or accept the request and process it later with a status to check. Do not simply turn on retries.

## Quick recall

- Forward acts for clients, reverse for servers.
- 502 bad reply, 504 no reply in time.
- Timeouts shrink inward.
- Retry only what is safe, in one layer, with a budget.
- A 504 does not mean nothing happened.
- WebSockets need upgrade headers and pings.
- Roll out proxy configuration in stages.

Review these after 1, 3, 7, 21 and 60 days:

1. What does `CONNECT` do?
2. Which end of `X-Forwarded-For` can be trusted?
3. Why can a response take longer than the timeout?
4. How many calls can three layers with three tries make?
5. What does an Envoy cluster mean?
6. What status completes a WebSocket upgrade?
7. Why did Cloudflare's rule reach everywhere at once?

## Wrapping up and further reading

When something fails through a chain of proxies, find which hop answered, what it was waiting for and whether it tried again. When you design one, write the timeout and retry rule for each hop. The duplicate order exercise shows why those lines deserve review.

Further reading:

- [nginx: the proxy module](https://nginx.org/en/docs/http/ngx_http_proxy_module.html)
- [nginx: WebSocket proxying](https://nginx.org/en/docs/http/websocket.html)
- [Envoy: HTTP routing](https://www.envoyproxy.io/docs/envoy/latest/intro/arch_overview/http/http_routing)
- [Envoy: dynamic configuration](https://www.envoyproxy.io/docs/envoy/latest/intro/arch_overview/operations/dynamic_configuration)
- [Envoy: outlier detection](https://www.envoyproxy.io/docs/envoy/latest/intro/arch_overview/upstream/outlier)
- [RFC 6455: the WebSocket protocol](https://www.rfc-editor.org/rfc/rfc6455)
- [Google SRE book: addressing cascading failures](https://sre.google/sre-book/addressing-cascading-failures/)
- [Cloudflare: details of the outage on July 2, 2019](https://blog.cloudflare.com/details-of-the-cloudflare-outage-on-july-2-2019/)
