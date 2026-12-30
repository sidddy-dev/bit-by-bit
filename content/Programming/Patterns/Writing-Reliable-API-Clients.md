---
title: "Writing reliable API clients"
date: 2026-12-29
tags: api, reliability, retries, python, interview
---

Your tool creates a server through a cloud API. The request times out. Did the server get created? If you retry, will you now have two, and pay for both?

The short answer is that a reliable client limits how long it waits, retries only what is safe, spreads retries out, marks each change so the server can recognise a repeat and knows when to stop.

## Why it matters

Most infrastructure code is a client of something: a cloud API, a Kubernetes API, a payment service. Interviewers ask about timeouts and retries because getting them wrong turns a small problem into an outage.

The server side of pagination and idempotency is in [API design](../../Software%20Engineering/System%20Design/API-Design-REST-gRPC-Pagination-and-Idempotency.md). This article is about the caller.

## The pieces involved

```mermaid
flowchart TD
    A["Send with a timeout"] --> B{"Result?"}
    B -->|Success| C["Return"]
    B -->|"Permanent error"| D["Fail now"]
    B -->|"Temporary error or no answer"| E{"Safe to repeat, attempts and time left?"}
    E -->|No| D
    E -->|Yes| F["Wait with backoff and jitter"]
    F --> A
```

## Timeouts

Every call needs one. Without it, a stuck server holds your threads and connections forever. Many libraries have no default.

| Timeout | Limits |
|---|---|
| Connect | Setting up the connection |
| Read | Waiting for data between reads |
| Overall deadline | The whole operation, including retries |

A read timeout is not a total limit: a server that sends one byte every few seconds never trips it. Set a deadline too.

Choose values from measurements. A timeout a little above the slowest normal responses, such as the 99.9th percentile, is a common starting point. Too short, and you cancel work that would have succeeded and then repeat it.

Pass the remaining time to the services you call, so that they do not work on a request you have abandoned.

## Which failures to retry

| Outcome | Meaning | Retry? |
|---|---|---|
| Connection refused, DNS failure | The request did not arrive | Yes |
| Timeout or connection reset | Unknown: it may have been processed | Only if repeating is safe |
| 429 | Refused for rate | Yes, after waiting |
| 503, 502, 504 | Temporarily unavailable | If safe |
| 500 | Something broke | Sometimes, if safe |
| 400, 404, 422 | The request is wrong | No |
| 401, 403 | Not allowed | No, though one retry after refreshing an expired token makes sense |

The hard case is **unknown**. A timeout tells you nothing about what the server did.

## Idempotency

An operation is idempotent if doing it twice has the same effect as doing it once. `GET`, `PUT` and `DELETE` are defined that way, `POST` is not.

To make a create safe, send a unique **idempotency key** and reuse it for every retry of that one operation. The server stores the key with the result and returns the same result for a repeat.

```mermaid
sequenceDiagram
    participant C as Client
    participant S as Server
    C->>S: POST /orders, key abc
    S->>S: create order 1, remember abc
    S--xC: reply lost
    C->>S: POST /orders, key abc again
    S->>C: order 1, not a second order
```

Generate the key **before** the first attempt. A new key per attempt defeats it. If the server has no such support, give resources a name you choose, or check whether the thing exists before creating it.

## Backoff and jitter

Retrying at once hits a struggling server when it is weakest. Wait longer each time: exponential backoff. If many clients failed together, they also retry together, so add randomness.

```python
wait = random.uniform(0, min(cap, base * 2 ** (attempt - 1)))
```

This is often called full jitter. If the server sends `Retry-After`, wait at least that long.

## Retry storms

Retries multiply. If three layers each try three times, one user request can become 3 × 3 × 3 = 27 calls to the bottom service, exactly when it is failing.

- Retry at one layer, usually the one closest to the user or the one that understands the operation.
- Cap attempts.
- Use a **retry budget**: allow retries only as a small fraction of normal requests.
- Do not retry when the caller's deadline has passed.

### Circuit breakers

After repeated failures, stop calling for a while and fail fast. Then let a probe through to see whether the service has recovered.

```python
import time

class CircuitBreaker:
    def __init__(self, threshold=5, cooldown=30, clock=time.monotonic):
        self.threshold, self.cooldown, self.clock = threshold, cooldown, clock
        self.failures, self.opened_at = 0, None

    def allow(self):
        return self.opened_at is None or self.clock() - self.opened_at >= self.cooldown

    def record(self, succeeded):
        if succeeded:
            self.failures, self.opened_at = 0, None
            return
        self.failures += 1
        if self.failures >= self.threshold:
            self.opened_at = self.clock()
```

This simple form lets every caller through after the cooldown. A fuller one admits a single probe at a time.

## Pagination

Large lists arrive in pages. Follow them all, or you will quietly act on the first hundred items only.

- Prefer cursors over page numbers, which skip or repeat items when data changes.
- Treat the cursor as opaque.
- Yield items as they arrive, not after collecting everything.
- Guard against a cursor that never ends.

## Living with rate limits

- Read the limit and remaining headers, and slow down before you are refused.
- Limit your own concurrency.
- Honour `Retry-After`.
- Batch requests where the API allows, and cache what rarely changes.
- Ask for changes by events or a "since" filter instead of polling everything.

See [designing a rate limiter](../../Software%20Engineering/System%20Design/Design-a-Rate-Limiter.md) for the other side.

## Connections, errors and logging

- Reuse connections with a session or pool. A new connection per request wastes handshakes.
- Keep certificate verification on.
- Return errors that say what failed, with the status and the server's request ID.
- Log the method, path, status, duration and attempt. Never log tokens or full bodies with personal data.
- Refresh credentials before they expire.

Where an official SDK exists, use it. It usually implements much of this, but check its defaults.

## Common mistakes

### No timeout

One slow dependency stops everything.

### Retrying every error

Bad requests are repeated for nothing.

### Retrying a create without a key

Duplicates, duplicate charges, orphaned resources.

### Fixed delays

Clients return in step.

### Reading one page

The cleanup misses most of the resources.

## Hands-on lab

Goal: run a client against an unreliable server and watch each protection work.

You need Python 3.

```bash
LAB=$(mktemp -d)
cd "$LAB"
```

### Step 1: an unreliable server

```bash
cat > server.py <<'EOF'
import json
import time
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

calls, orders, keys = Counter(), [], {}

class Handler(BaseHTTPRequestHandler):
    def reply(self, status, body, headers=()):
        data = json.dumps(body).encode()
        self.send_response(status)
        for name, value in headers:
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        url = urlsplit(self.path)
        calls[url.path] += 1
        if url.path == "/flaky" and calls[url.path] <= 2:
            return self.reply(503, {"error": "busy"})
        if url.path == "/limited" and calls[url.path] == 1:
            return self.reply(429, {"error": "slow down"}, [("Retry-After", "1")])
        if url.path == "/items":
            start = int(parse_qs(url.query).get("cursor", ["0"])[0])
            following = start + 3 if start + 3 < 7 else None
            return self.reply(200, {"items": list(range(start, min(start + 3, 7))),
                                    "next": following})
        if url.path == "/orders":
            return self.reply(200, {"count": len(orders)})
        self.reply(200, {"ok": True, "calls": calls[url.path]})

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length", 0)))
        key = self.headers.get("Idempotency-Key")
        if key in keys:
            return self.reply(200, keys[key])
        order = {"order": len(orders) + 1}
        orders.append(order)
        if key:
            keys[key] = order
        time.sleep(1.5)  # done, but the reply is too slow for the client
        try:
            self.reply(201, order)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def log_message(self, *args):
        pass

ThreadingHTTPServer(("127.0.0.1", 8942), Handler).serve_forever()
EOF
python3 server.py &
SERVER=$!
sleep 1
```

### Step 2: the client

```bash
cat > client.py <<'EOF'
import json
import random
import time
import urllib.error
import urllib.request

RETRYABLE = {429, 500, 502, 503, 504}

class Client:
    def __init__(self, base, timeout=1.0, attempts=4, backoff=0.2):
        self.base, self.timeout = base, timeout
        self.attempts, self.backoff = attempts, backoff

    def request(self, method, path, body=None, key=None, deadline=10.0):
        safe = method in ("GET", "HEAD", "PUT", "DELETE") or key is not None
        headers = {"Content-Type": "application/json"}
        if key:
            headers["Idempotency-Key"] = key
        data = None if body is None else json.dumps(body).encode()
        started = time.monotonic()

        for attempt in range(1, self.attempts + 1):
            status, retry_after = None, None
            try:
                request = urllib.request.Request(
                    self.base + path, data=data, headers=headers, method=method)
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    return json.load(response)
            except urllib.error.HTTPError as error:
                if error.code not in RETRYABLE:
                    raise
                status, retry_after = error.code, error.headers.get("Retry-After")
                problem = error
            except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
                problem = error

            # A 429 means the request was not processed.
            if not (safe or status == 429) or attempt == self.attempts:
                raise problem
            wait = random.uniform(0, self.backoff * 2 ** (attempt - 1))
            if retry_after and retry_after.isdigit():
                wait = max(wait, int(retry_after))
            if time.monotonic() - started + wait > deadline:
                raise problem
            print(f"  attempt {attempt} failed ({status or type(problem).__name__}), "
                  f"waiting {wait:.2f} s")
            time.sleep(wait)

    def items(self, path):
        cursor = 0
        while cursor is not None:
            page = self.request("GET", f"{path}?cursor={cursor}")
            yield from page["items"]
            cursor = page["next"]
EOF
```

### Step 3: use it

```bash
cat > demo.py <<'EOF'
import uuid

from client import Client

client = Client("http://127.0.0.1:8942")

print("flaky:", client.request("GET", "/flaky"))
print("limited:", client.request("GET", "/limited"))
print("items:", list(client.items("/items")))

try:
    client.request("POST", "/orders", body={"item": "disk"})
except TimeoutError:
    print("no key: timed out and not retried")
print("orders now:", client.request("GET", "/orders")["count"])

key = str(uuid.uuid4())
print("with key:", client.request("POST", "/orders", body={"item": "disk"}, key=key))
print("orders now:", client.request("GET", "/orders")["count"])
EOF
python3 demo.py
kill $SERVER
```

Expected: two retries for `/flaky`, a wait of at least one second for `/limited`, seven items, and one order created although the client saw a timeout. With a key, the retry returns the second order instead of creating a third.

### Break it

- Generate a new key inside the retry loop and count the orders.
- Lower `attempts` to 1. Which calls fail?
- Make the server always return 503 and work out the longest the client can take.
- Add the circuit breaker to `Client`.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## A real incident: DynamoDB, September 2015

AWS [described](https://aws.amazon.com/message/5467D2/) a disruption in its US East region:

- Storage servers periodically ask an internal metadata service which partitions they hold.
- A newer index feature had made some of those lists much larger, so some responses took longer than the servers were willing to wait.
- Servers that did not get an answer retried, and stopped accepting requests in the meantime.
- The retries added to the load on the metadata service, which made more requests time out.
- AWS recovered by pausing requests to the metadata service, which reduced the retry activity and relieved the load.

Lessons: a timeout that was generous can become too short as data grows, retries can keep a system down after the first cause and you need a way to shed or pause load.

## Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| Duplicate resources | Retrying without a key | Whether the key is reused across attempts |
| Hangs | Missing timeout or deadline | Every call path |
| Outage grows after a small fault | Retry storm | Attempts per layer and backoff |
| Only some items processed | Pagination ignored | Cursor handling |
| Constant 429 | Too much concurrency | Rate headers and `Retry-After` |
| Failures after an hour | Expired token | Refresh before expiry |
| Intermittent reset on first use | Pooled connection closed by the server | Idle timeouts on both sides |

## At scale

- Measure requests, errors, retries, latency and breaker state for each dependency.
- Alert on the retry rate: it rises before errors reach users.
- Share one well tested client library between teams.
- Set deadlines at the edge and pass them down.
- Test failure on purpose: add latency and errors in a test environment.
- Decide what happens when the dependency is gone: serve cached data, queue the work or fail clearly.

## Interview questions

Answer each aloud before reading the outlines.

### Core

1. Why set a timeout?
2. Which errors would you retry?
3. What is exponential backoff with jitter?

### Deeper

4. A create request timed out. What do you do?
5. What is a retry storm?
6. How does a circuit breaker work?

### Senior and staff

7. How would you design a client library used by fifty teams?
8. A dependency slowed down and your whole service failed. Why, and how do you prevent it?

### Live

9. "Write a function that deletes all old snapshots through a paginated, rate limited API."

## Answer outlines

### 1. Timeout

To free resources and give a bounded answer. Distinguish per attempt limits from an overall deadline.

### 2. Retries

Temporary and safe ones: connection failures, 429, some 5xx and unknown outcomes of idempotent operations.

### 3. Backoff

Waits that grow and are randomised, with a cap, so that clients do not arrive together.

### 4. Create timeout

The outcome is unknown. Retry with the same idempotency key, or look the resource up by a client chosen identifier before trying again.

### 5. Storm

Retries from many clients and layers multiply load on a failing service. Limit layers, attempts and budget.

### 6. Breaker

Closed, open after repeated failures, then a probe. Fail fast while open and have a fallback.

### 7. Shared client

Safe defaults for timeouts and retries, idempotency built in, pagination helpers, metrics and tracing, configuration with limits, clear errors and versioning.

### 8. Cascade

Calls piled up and held threads or connections. Add timeouts, separate pools per dependency, a breaker, load shedding and fallbacks.

### 9. Snapshots

Iterate all pages, select by a pure function, dry run by default, delete with bounded concurrency, treat "not found" as success, honour 429, record failures, stop if too many match and report.

## Quick recall

- A timeout on every call and a deadline overall.
- Retry only what is safe.
- One key for all attempts.
- Backoff with jitter.
- Retry at one layer.
- Follow every page.
- Alert on retries.

Review these after 1, 3, 7, 21 and 60 days:

1. Why is a timeout an unknown outcome?
2. Which HTTP methods are idempotent by definition?
3. Write the full jitter line from memory.
4. How many calls can three layers of three attempts make?
5. What states does a circuit breaker have?
6. How did retries prolong the DynamoDB disruption?

## Wrapping up and further reading

A good client assumes the network and the server will misbehave, and behaves well when they do. Run the lab, then check one tool you use for a timeout, a retry rule and pagination.

Further reading:

- [Amazon Builders' Library: timeouts, retries and backoff with jitter](https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/)
- [RFC 9110: idempotent methods](https://www.rfc-editor.org/rfc/rfc9110.html#name-idempotent-methods)
- [Google SRE book: handling overload](https://sre.google/sre-book/handling-overload/)
- [AWS: summary of the DynamoDB disruption](https://aws.amazon.com/message/5467D2/)
