---
title: "Load balancing: algorithms, health checks, draining and consistent hashing"
date: 2026-12-29
tags: networking, load balancing, haproxy, health checks, consistent hashing, interview
---

You have three servers and one address. One server is slow today, one has started returning errors and you need to deploy new code without dropping a single request. What decides where each request goes, and what keeps it away from a bad server?

The short answer is that a load balancer makes a choice for every connection or request, watches the servers to keep that list of choices honest, and lets you take a server out gently. Most trouble comes from the watching.

## Why it matters

Almost every production system has a balancer in front of it, often several. Interviewers ask about layer 4 against layer 7, the algorithms, health checks and consistent hashing. On call, the balancer is where errors first become visible, and sometimes where they are made.

The [scalability article](../Software%20Engineering/System%20Design/Scalability-Building-Blocks.md) places balancers in a design. This one goes inside. It builds on [TCP](TCP-Internals-Handshake-States-and-Congestion-Control.md) and [HTTP](HTTP-1.1-HTTP-2-HTTP-3-and-Caching.md).

## The pieces involved

```mermaid
flowchart TD
    C["Clients"] --> F["Frontend: address and port"]
    F --> A["Choose by rules"]
    A --> P["Pool of backend servers"]
    H["Health checker"] --> P
    O["Operator: drain, add, remove"] --> P
```

| Term | Meaning |
|---|---|
| Frontend or listener | Where the balancer accepts traffic |
| Backend, pool or target group | The servers that can serve it |
| Health check | A repeated test of each server |
| Draining | Stopping new work while current work finishes |
| Stickiness | Sending the same client to the same server |

## Layer 4 and layer 7

A layer 4 balancer works with connections. It sees addresses and ports and picks a server when a connection opens. Everything on that connection goes there.

A layer 7 balancer works with requests. It reads the HTTP, so it can choose per request, route by path or header, retry and add headers.

```mermaid
flowchart LR
    subgraph l4["Layer 4: one connection, one server"]
        A["Requests 1 to 6"] --> S1["Server 1"]
    end
    subgraph l7["Layer 7: each request chosen"]
        B["Requests 1 to 6"] --> T1["Server 1"]
        B --> T2["Server 2"]
        B --> T3["Server 3"]
    end
```

In the lab, six requests on one connection gave `s1 s2 s3 s1 s2 s3` through layer 7 and `s1 s1 s1 s1 s1 s1` through layer 4.

| | Layer 4 | Layer 7 |
|---|---|---|
| Chooses | Per connection | Per request |
| Protocols | Any TCP or UDP | HTTP and others it understands |
| Cost | Low | Higher, must parse and often decrypt |
| Routing | Address and port | Path, host, header, cookie |
| Client address | Can be preserved | Usually passed in a header |

Large systems often use both: layer 4 at the front to spread connections across many layer 7 proxies.

## How the traffic flows

```mermaid
sequenceDiagram
    participant C as Client
    participant L as Layer 7 balancer
    participant S as Server
    C->>L: connection and TLS
    L->>S: its own connection, often reused
    C->>L: request
    L->>S: request with the client address in a header
    S-->>L: response
    L-->>C: response
```

A layer 7 balancer has two separate connections, each with its own timeouts. A layer 4 balancer either rewrites addresses as packets pass, or passes connections through. Some designs let the server reply straight to the client, called direct server return, so the balancer handles only the smaller incoming traffic.

## Choosing a server

| Algorithm | How it picks | Good when | Watch out |
|---|---|---|---|
| Round robin | In turn | Requests and servers are alike | Ignores slowness |
| Weighted round robin | In turn, by weight | Servers differ in size | Weights go stale |
| Least connections | Fewest in progress | Request times vary | A fast failing server attracts traffic |
| Least response time | Fastest recently | Latency varies | Can swing all traffic at once |
| Two random choices | Less busy of two | Many balancers, large pools | Needs a load measure |
| Hash | By a key | The same key should reach the same server | Uneven keys |

In the lab, one server was made slow and 60 requests sent. Round robin gave each server 20 and took about 2 seconds. Least connections gave the slow one only 2 and finished in about half a second.

Two random choices matters when several balancers act independently. If all of them send to whichever server looks least loaded, they all pile onto the same one. Choosing between two random servers avoids that.

## Consistent hashing

Sometimes a request should reach a particular server, for example the one that has cached that item. Hashing the key and taking the remainder by the number of servers works until the number changes, when most keys move.

Consistent hashing places servers around a ring. Each key goes to the next server along. Removing a server moves only its keys.

```mermaid
flowchart LR
    K["key"] --> R["Position on ring"] --> N["Next server clockwise"]
    N -. "server removed" .-> M["The following server takes over its keys only"]
```

In the lab, taking one of three servers away moved 107 of 300 keys with consistent hashing, all of which had belonged to that server. With the simple method, 196 moved, 97 of them from servers that had not changed.

Two limits: a very popular key still lands on one server, and a variant called bounded loads exists to spill over when a server gets too busy.

Stickiness by cookie is a different tool. It keeps a user on one server, which you need only if the server holds their state. Better to move the state out.

## Health checks

| Kind | How | Finds | Misses |
|---|---|---|---|
| TCP check | Can a connection be opened? | Dead process or host | An application returning errors |
| HTTP check | Does `/health` return success? | A broken application | Problems on other paths |
| Deep check | Also test dependencies | A server that cannot reach them | Nothing, but it can fail everyone at once |
| Passive check | Watch real requests for errors | What users actually see | Servers receiving no traffic |

```mermaid
stateDiagram-v2
    [*] --> Up
    Up --> Down: several checks fail
    Down --> Up: several checks pass
```

Requiring several failures or successes stops a server from flapping. The cost is delay: with a check every second and two failures needed, a dead server receives traffic for a couple of seconds. Retries cover that gap for requests that are safe to repeat.

### When every server looks unhealthy

A deep check on a shared database fails everywhere at once when the database has trouble. In the lab, the balancer then had no server left and returned 503 for everything, including requests that never needed the database.

Some balancers protect against this by failing open. AWS Application Load Balancers send traffic to all targets when all are unhealthy. Envoy has a panic threshold, 50% by default, below which it balances across all hosts. Know which behaviour yours has.

A useful pattern is a shallow check for the balancer, asking whether this server is able to serve, and separate monitoring for dependencies.

## Draining and deployments

Taking a server away abruptly fails the requests on it. Draining stops new requests and lets current ones finish.

```mermaid
sequenceDiagram
    participant O as Deploy tool
    participant L as Balancer
    participant S as Server
    O->>L: drain the server
    L--xS: no new requests
    S-->>L: finish requests in progress
    O->>S: stop, update, start
    L->>S: health checks pass
    L->>S: traffic returns
```

The application has a part too. On a stop signal it should report unready, keep serving for long enough for the balancer to notice, finish its work and only then exit. Give long-lived connections such as WebSockets a limit.

A new server may be slow while caches fill. Slow start sends it a growing share.

## Making the balancer itself reliable

One balancer is a single point of failure. Common answers:

- Two, with a shared address that moves if one fails.
- Several announcing one address, with routers spreading traffic among them.
- DNS returning several addresses, remembering that clients cache.
- A managed cloud balancer, spread across zones.

With zones, decide whether each balancer node sends only to its own zone or across all. Staying local saves cost and latency. Crossing zones evens the load when zones have different numbers of servers.

## Common mistakes

### Checking only that the port is open

A process can accept connections while every request fails. Check something that exercises the application.

### Failing health on a shared dependency

One database problem then removes every server.

### Stopping a server without draining

Deployments cause a burst of errors that "nobody can reproduce".

### Balancing long-lived connections by connection

With HTTP/2, gRPC or database pools, a few connections carry most of the work. New servers stay idle.

### Retrying everything

Retrying non-repeatable requests duplicates work, and retrying during overload adds load.

### Ignoring the timeouts on each side

A backend that closes idle connections before the balancer does causes occasional 502 responses.

## Hands-on lab

Goal: compare layer 4 and 7, see algorithms differ, break health checks in two ways, drain a server and measure consistent hashing.

```mermaid
flowchart LR
    C["curl"] --> H["HAProxy: 8080, 8081, 8082"]
    H --> S1["s1"]
    H --> S2["s2"]
    H --> S3["s3"]
```

You need Docker. No special privileges are needed.

### Setup

```bash
docker run --rm -it ubuntu:24.04 bash
```

Inside the container:

```bash
apt-get update && apt-get install -y haproxy socat curl python3
```

Create three small backends. Files with names such as `slow-s3` or `broken-s2` change how one behaves:

```bash
mkdir -p /lab && cd /lab
touch database

cat > app.py <<'PY'
import os
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

name, port = sys.argv[1], int(sys.argv[2])

class App(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self):
        if os.path.exists(f"slow-{name}"):
            time.sleep(0.5)
        if self.path.startswith("/long"):
            time.sleep(3)
        broken = os.path.exists(f"broken-{name}")
        if self.path == "/health" and not os.path.exists("database"):
            broken = True
        body = f"{name}\n".encode()
        self.send_response(500 if broken else 200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass

class Server(ThreadingHTTPServer):
    def handle_error(self, request, client_address):
        # TCP health checks close abruptly; report everything else
        if not isinstance(sys.exception(), ConnectionResetError):
            super().handle_error(request, client_address)

Server(("127.0.0.1", port), App).serve_forever()
PY

cat > haproxy.cfg <<'EOF'
global
    stats socket /lab/haproxy.sock mode 600 level admin

defaults
    mode http
    timeout connect 1s
    timeout client 30s
    timeout server 30s

frontend layer7
    bind 127.0.0.1:8080
    default_backend app

backend app
    balance roundrobin
    server s1 127.0.0.1:9001 check inter 1s fall 2 rise 2
    server s2 127.0.0.1:9002 check inter 1s fall 2 rise 2
    server s3 127.0.0.1:9003 check inter 1s fall 2 rise 2

frontend layer4
    mode tcp
    bind 127.0.0.1:8081
    default_backend raw

backend raw
    mode tcp
    balance roundrobin
    server s1 127.0.0.1:9001
    server s2 127.0.0.1:9002
    server s3 127.0.0.1:9003

frontend hashed
    bind 127.0.0.1:8082
    default_backend sticky

backend sticky
    balance uri
    hash-type consistent
    server s1 127.0.0.1:9001
    server s2 127.0.0.1:9002
    server s3 127.0.0.1:9003
EOF
```

Start everything and define some helpers:

```bash
for n in 1 2 3; do python3 app.py s$n 900$n & done
sleep 1
haproxy -f haproxy.cfg -D -p haproxy.pid
sleep 2
reload() { haproxy -f haproxy.cfg -D -p haproxy.pid -sf $(cat haproxy.pid); sleep 2; }
admin() { echo "$*" | socat stdio /lab/haproxy.sock; }
state() { admin show stat | awk -F, '$1=="app" && $2 ~ /^s/ {printf "%s=%s ", $2, $18} END {print ""}'; }
```

### Step 1: round robin, and layer 4 against 7

```bash
for i in 1 2 3 4 5 6; do curl -s http://127.0.0.1:8080/; done | paste -sd' '
curl -s 'http://127.0.0.1:8080/?n=[1-6]' | paste -sd' '
curl -s 'http://127.0.0.1:8081/?n=[1-6]' | paste -sd' '
```

The second and third commands each use one connection. Expected: layer 7 rotates through the servers, layer 4 stays on one.

### Step 2: a slow server

```bash
touch slow-s3
load() {
  start=$(date +%s%N)
  seq 60 | xargs -P 6 -I{} curl -s http://127.0.0.1:8080/ | sort | uniq -c | tr '\n' ' '
  echo "in $(( ($(date +%s%N) - start) / 1000000 )) ms"
}
load
sed -i '0,/balance roundrobin/s//balance leastconn/' haproxy.cfg; reload
load
sed -i '0,/balance leastconn/s//balance roundrobin/' haproxy.cfg; rm slow-s3; reload
```

Expected: round robin splits evenly and is slow. Least connections sends little to the slow server and finishes much sooner.

### Step 3: a dead server

```bash
state
kill %2; sleep 4
state
python3 app.py s2 9002 & sleep 4
state
```

Expected: `s2` goes `DOWN`, then returns to `UP` after it is restarted. `kill %2` stops the second background job.

### Break it

One server now returns errors but still accepts connections:

```bash
touch broken-s2; sleep 3
state
for i in $(seq 9); do curl -s -o /dev/null -w '%{http_code} ' http://127.0.0.1:8080/; done; echo
```

Expected: all three show `UP`, yet one request in three returns 500. Explain why, then fix it before reading on.

The check only opens a TCP connection. Ask the application instead:

```bash
sed -i '0,/balance roundrobin/s//balance roundrobin\n    option httpchk GET \/health\n    http-check expect status 200/' haproxy.cfg; reload; sleep 2
state
for i in $(seq 9); do curl -s -o /dev/null -w '%{http_code} ' http://127.0.0.1:8080/; done; echo
rm broken-s2; sleep 3
```

Expected: `s2` is `DOWN` and every request succeeds. Now see the other danger. `/health` also depends on the database:

```bash
rm database; sleep 4
state
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8080/
touch database; sleep 4
state
```

Expected: every server is `DOWN` and the request gets 503, although the servers would have answered it.

### Step 4: drain a server

```bash
reload
for i in 1 2 3; do curl -s http://127.0.0.1:8080/long > long$i.txt & done
sleep 0.5
admin set server app/s1 state drain
state
for i in 1 2 3 4; do curl -s http://127.0.0.1:8080/; done | paste -sd' '
sleep 3
cat long?.txt | sort | paste -sd' '
admin set server app/s1 state ready
```

Expected: `s1` shows `DRAIN` and receives no new requests, while the long request already on it completes.

### Step 5: consistent hashing

```bash
owners() { curl -s 'http://127.0.0.1:8082/item/[1-300]' > $1; }
compare() {
  reload
  owners before.txt
  admin set server sticky/s3 state maint >/dev/null
  owners after.txt
  paste before.txt after.txt | awk '$1!=$2 {moved++; if ($1!="s3") extra++} END {printf "moved %d, of which %d were not on s3\n", moved, extra}'
}
compare
sed -i 's/hash-type consistent/hash-type map-based/' haproxy.cfg
compare
```

Expected: the first moves only keys that were on `s3`. The second moves many more, including keys from the servers that stayed.

### Cleanup

Type `exit`. The container and everything in it are removed.

## A real incident: Slack, 4 January 2021

Slack published an account of this outage. Times are Pacific.

Background: it was the first working day of the year. An AWS network component that linked Slack's networks became overloaded and dropped packets.

What happened: calls from web servers to their dependencies slowed, so servers filled up. Around 7:00, automation marked some instances unhealthy because they could not reach those dependencies, and tried to replace them. Autoscaling first reduced the web tier and then tried to add 1,200 servers in 15 minutes. The service that sets up new instances was itself overwhelmed, hitting an open file limit and a cloud quota.

```mermaid
flowchart TD
    N["Network drops packets"] --> W["Web servers wait and fill up"]
    W --> U["Health checks fail"]
    W --> S["Mass scale up"]
    S --> P["Provisioning overwhelmed"]
    U --> M["Balancers in panic mode use all servers"]
```

Recovery: the load balancers were still seeing many failed health checks, but their panic mode spread requests across all instances. Together with retries and circuit breaking, that brought the service back to degraded, not down, by about 9:15. AWS increased the network capacity, and things returned to normal by 10:40.

Lessons:

- A network fault can look like sick servers. Removing them then makes things worse.
- Fail open behaviour can be what keeps you serving.
- Replacing many instances at once depends on services that may also be struggling.
- Test the scaling path itself, including file limits and quotas.

Source: [Slack Engineering: Slack's outage on January 4th 2021](https://slack.engineering/slacks-outage-on-january-4th-2021/).

## Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| One server gets most traffic | Long-lived connections, stickiness or weights | Connections per server, config |
| Errors during every deployment | No draining, or app exits too early | Drain delay, shutdown handling |
| Occasional 502 | Idle timeout mismatch or crashing backend | Both timeouts, backend logs |
| 503 for everything | No healthy servers | Why checks fail, fail open setting |
| Server flaps up and down | Check too strict or server overloaded | Check timeout and thresholds |
| Healthy checks, failing users | Shallow check | Error rate by server |
| Client addresses all the same | Proxy address seen by the app | Forwarded header or PROXY protocol |
| New servers stay idle | Connections not being renewed | Maximum connection age |

## At scale

### Overload

A balancer can protect servers: limit concurrent requests per server, keep a short queue and reject early when full. Without limits, a slow server collects work until it fails, and its share moves to the others, which then fail in turn.

### Very large fleets

Each balancer keeping connections to every server does not scale. Subsetting gives each one a portion of the pool, chosen so load stays even.

### Observability

Watch per server request rate, error rate, latency and active connections, healthy server count, queue length and retries. Alert when healthy capacity nears what you need, not only when it reaches zero.

### Trade-offs

| Choice | You gain | You pay |
|---|---|---|
| Aggressive checks | Fast removal | False removals under load |
| Cross-zone balancing | Even load | Transfer cost and latency |
| Retries at the balancer | Hides brief failures | Extra load, duplicate risk |
| Client-side balancing | No extra hop | Logic in every client |

## Interview questions

Answer each out loud before reading the outlines.

### Basic

1. What is the difference between layer 4 and layer 7 load balancing?
   - Follow-up: which would you use for a database?
2. Name three algorithms and when each fits.

### Intermediate

3. How should a health check be designed?
   - Follow-up: what if all servers fail it at once?
4. How do you deploy without dropping requests?
5. What problem does consistent hashing solve?

### Senior and staff

6. You add servers and they receive no traffic. Why?
7. How do you make the load balancer itself highly available?
8. One server is slow but passing health checks. What happens, and what do you change?
9. How can a load balancer make an outage worse?

### Live troubleshooting

10. "After a deploy, 1% of requests return 502." Investigate.

## Answer outlines

### 1. Layers

Layer 4 chooses per connection from addresses and ports, layer 7 per request from content. A database usually needs layer 4, or a proxy that understands its protocol.

### 2. Algorithms

Round robin for uniform work, least connections for varying request times, hashing for cache locality, two random choices for many independent balancers.

### 3. Health checks

Cheap, exercising the application, with thresholds, without failing on shared dependencies. Decide between failing open and closed for the case where all fail.

### 4. Zero downtime

Drain, wait, stop, update, pass checks, return gradually. The application handles the stop signal and reports unready first. Do a few at a time and watch errors.

### 5. Consistent hashing

Keeps most keys on the same server when the pool changes. Virtual points even the load. Hot keys need other handling.

### 6. Idle new servers

Long-lived connections were balanced before the servers existed, stickiness pins users, checks still failing or wrong zone settings. Set a maximum connection age or balance per request.

### 7. Balancer availability

Redundant instances across zones behind a floating address, shared route or DNS, and test failover.

### 8. Slow server

Round robin keeps sending it a full share and latency percentiles rise. Use least connections or outlier ejection, limit requests per server and time out.

### 9. Making it worse

Removing all servers on a shared fault, moving load onto survivors until they fail, retry storms and sending everything to a server that fails fast.

### 10. 502s after a deploy

Check whether they coincide with instances stopping, then draining delay and shutdown handling. Also check for crashes, timeout mismatch, header size or protocol changes in the new version, and errors by server.

## Quick recall

- Layer 4 per connection, layer 7 per request.
- Least connections handles uneven request times.
- A TCP check cannot see application errors.
- A deep check can remove everything at once.
- Drain before you stop.
- Consistent hashing moves only the lost server's keys.

Review these after 1, 3, 7, 21 and 60 days:

1. Why do HTTP/2 connections upset layer 4 balancing?
2. What does two random choices avoid?
3. What is fail open?
4. Why require several failed checks?
5. What must the application do on shutdown?
6. What is direct server return?
7. What kept Slack serving while checks were failing?

## Wrapping up and further reading

A balancer is only as good as its picture of the servers. Ask how it learns that one is bad, what it does if all look bad and how you remove one on purpose. The lab answers each in a few minutes.

Further reading:

- [HAProxy 2.8 configuration manual](https://docs.haproxy.org/2.8/configuration.html)
- [Envoy: panic threshold](https://www.envoyproxy.io/docs/envoy/latest/intro/arch_overview/upstream/load_balancing/panic_threshold)
- [AWS: health checks for target groups](https://docs.aws.amazon.com/elasticloadbalancing/latest/application/target-group-health-checks.html)
- [Amazon Builders' Library: implementing health checks](https://aws.amazon.com/builders-library/implementing-health-checks/)
- [Google SRE book: load balancing in the datacenter](https://sre.google/sre-book/load-balancing-datacenter/)
- [Slack Engineering: Slack's outage on January 4th 2021](https://slack.engineering/slacks-outage-on-january-4th-2021/)
