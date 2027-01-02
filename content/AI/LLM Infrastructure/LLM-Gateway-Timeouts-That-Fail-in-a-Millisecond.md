---
title: "LLM gateway 408 timeouts that fail in a millisecond"
date: 2026-12-31
tags: ai, llm, gateway, networking, troubleshooting, interview
---

Your LLM gateway runs on Kubernetes and forwards requests to a managed model provider. Some calls fail with `408 Connection timed out`. The failures are patchy, tools that depend on the gateway are hard to use, and everyone suspects the provider. One log line says `Timeout(connect=5.0, read=600.0, write=600.0, pool=600.0), time taken=0.001 seconds`. Is the fault theirs or yours?

The short answer: do not trust the label. No timer in that list can expire in one millisecond, so something raised a "timeout" without waiting. Find the real exception, check whether the provider ever received the request, then compare pods and connections. Until you have that evidence, every cause is a hypothesis.

## Why it matters

A **gateway** is one shared path to model providers. When it fails, everything behind it fails, and its error messages can hide which side broke. Interviewers like this question because it tests whether you read evidence or repeat the error text.

It builds on [LLM gateway routing and caching](LLM-Gateway-Routing-and-Response-Caching.md), [proxies, timeouts and retries](../../Networking/Proxies-and-API-Gateways-Timeouts-Retries-and-WebSockets.md) and [TCP internals](../../Networking/TCP-Internals-Handshake-States-and-Congestion-Control.md).

## The pieces involved

```mermaid
flowchart LR
    A["Client or agent"] --> G
    subgraph G["Gateway pod"]
        L["LiteLLM"] --> P["Connection pool"]
    end
    P --> N["NAT gateway or VPC endpoint"] --> B["Amazon Bedrock"]
```

A client calls the gateway, here LiteLLM. The gateway takes a connection from its **connection pool**, a limited set of open connections kept for reuse. The request leaves the cluster through a NAT gateway or a VPC endpoint and reaches the provider, here Amazon Bedrock.

Each pod, and each worker process in it, has its own pool. One can be in trouble while the others are healthy, which looks patchy from outside.

## How it works

### The timers

| Timer | What it limits |
|---|---|
| connect | Opening a new connection |
| write | Sending the request |
| read | Waiting for data from the other side |
| pool | Waiting for a free connection |

`Timeout passed=` in your log is the configuration. It does not tell you which timer fired, or that any did.

### Who wrote the 408

HTTP **408** means a request timed out. LiteLLM's own [`Timeout` exception uses 408 by default](https://github.com/BerriAI/litellm/blob/main/litellm/exceptions.py), so the gateway can produce it without any reply from the provider.

In [LiteLLM 1.81.0](https://github.com/BerriAI/litellm/blob/v1.81.0-stable/litellm/llms/custom_httpx/http_handler.py), every timeout the HTTP library raises on a model request becomes the same message, beginning `Connection timed out`. A read or pool timeout gets that label too. [Later code](https://github.com/BerriAI/litellm/blob/main/litellm/llms/custom_httpx/http_handler.py) names the phase: `Connection`, `Read`, `Write`, `Connection pool`, or `Request` when it cannot tell. Upgrading makes the next incident easier to read.

The provider can also send a real 408. Bedrock calls it [`ModelTimeoutException`](https://docs.aws.amazon.com/bedrock/latest/APIReference/API_runtime_Converse.html). It arrives with that name and a request ID, after the model has spent time on the request.

### Read the time taken

| Time taken | What it suggests |
|---|---|
| A few milliseconds | Raised inside your gateway or very close to it |
| About the connect value | A new connection cannot be opened |
| About the pool value | No free connection |
| About the read value | The request was sent and no answer came |

With its default [aiohttp transport](https://github.com/BerriAI/litellm/blob/v1.81.0-stable/litellm/llms/custom_httpx/aiohttp_transport.py), LiteLLM passes the pool value to aiohttp as its `connect` timer. So a full pool may be reported as a connection timeout. The time taken still gives it away.

### Investigate

**1. Count the fast failures by pod.**

```bash
kubectl logs -n <namespace> -l app=<gateway> --prefix --since=1h --tail=-1 \
  | grep 'time taken=0\.0' | awk '{print $1}' | sort | uniq -c
kubectl get pods -n <namespace> -l app=<gateway> -o wide
```

One bad pod or node points to your side. All pods failing at once points to something shared.

**2. Ask whether the provider got the request.** Compare the gateway's count of requests with [Bedrock's metrics](https://docs.aws.amazon.com/bedrock/latest/userguide/monitoring-runtime-metrics.html).

```bash
aws cloudwatch get-metric-statistics --namespace AWS/Bedrock \
  --metric-name Invocations --dimensions Name=ModelId,Value=<model-id> \
  --start-time <start> --end-time <end> --period 300 --statistics Sum
```

Check `InvocationServerErrors`, `InvocationClientErrors` and `InvocationThrottles` too. Throttled requests are not counted in `Invocations`. A request that never arrived appears nowhere. That shows it did not get there, not why.

**3. Bypass the gateway.** From a test pod in the same namespace, with the same service account and network rules, send concurrent calls straight to the provider. These calls cost money.

```bash
echo '[{"role":"user","content":[{"text":"Reply OK"}]}]' > messages.json
seq 200 | xargs -P 20 -I{} sh -c 'aws bedrock-runtime converse --model-id <model-id> \
  --messages file://messages.json --inference-config maxTokens=5 >/dev/null || echo failed'
```

If these succeed while the gateway fails at the same moment, the provider is less likely. This does not test your gateway's pool, because each call here opens its own connection.

**4. Look at connections.** Start a debug container, which shares the pod's network:

```bash
kubectl debug -n <namespace> -it <pod> --image=busybox:1.37
# then, inside it
netstat -tan | grep ':443' | awk '{print $6}' | sort | uniq -c
```

`ESTABLISHED` connections stuck at the pool's limit suggest a full pool. Many `SYN_SENT` mean new connections are not being answered. The debug container stays in the pod's description until the pod is replaced.

**5. Check the pool settings.** This prints only the names of variables, not their values:

```bash
kubectl get deployment <gateway> -n <namespace> \
  -o jsonpath='{range .spec.template.spec.containers[*].env[*]}{.name}{"\n"}{end}' | grep AIOHTTP
```

No output means the defaults of your version apply, unless the settings come from somewhere else, such as `envFrom`.

**6. Find the real exception.** The message has replaced it. Set `LITELLM_LOG=DEBUG` briefly, ideally where you can reproduce the fault, because debug logs can contain prompts.

### Possible causes

**A full pool.** Requests wait for a connection to come free. The limits are smaller than you might expect:

| Setting | 1.81.0 | Current code |
|---|---|---|
| `AIOHTTP_CONNECTOR_LIMIT`, all connections in a pool | 300 | 1000 |
| `AIOHTTP_CONNECTOR_LIMIT_PER_HOST`, to one host | 50 | 500 |
| `AIOHTTP_KEEPALIVE_TIMEOUT`, seconds an idle connection is kept | 120 | 15 |

Calls to Bedrock in one region go to one host. Agents make long calls, so 50 at once in one worker can fill a 1.81.0 pool. More replicas mean more pools. Expect slow failures near the pool value, not instant ones.

**A leaked pool.** Connections that are never returned have the same effect until a restart. LiteLLM's [transport code](https://github.com/BerriAI/litellm/blob/main/litellm/llms/custom_httpx/aiohttp_transport.py) describes such a leak after broken streams, which it now guards against.

**A silent connection dropped on the way.** NAT gateways, interface VPC endpoints and Network Load Balancers [drop connections idle for 350 seconds](https://docs.aws.amazon.com/bedrock/latest/userguide/troubleshooting-api-error-codes.html#ts-connection-timeout). LiteLLM closes unused pooled connections sooner than that, as the table shows. A connection waiting for a slow answer is also silent, though. A call that takes more than 350 seconds and does not stream can be cut, even with a read limit of 600.

**Something raising a timeout with no timer.** An instant "timeout" is evidence of this, and only the original exception or the code can explain it.

### Mitigate, fix and verify

Save logs and connection states first. Then reduce harm:

```yaml
router_settings:
  num_retries: 2
```

A retry may repeat work you have already paid for. Retry the model call, not the actions an agent took.

More replicas give you more pools, and a restart empties a stuck one. Both can hide the cause.

```bash
kubectl rollout restart deployment/<gateway> -n <namespace>
```

If the pool is full, raise `AIOHTTP_CONNECTOR_LIMIT_PER_HOST` to fit your peak of concurrent calls per worker, and check your provider quota first.

For long silent calls, stream the response, or send TCP **keep-alive** probes, small packets that show the connection is in use. LiteLLM's current code has `AIOHTTP_SO_KEEPALIVE=True`, with probes after 60 seconds by default. Version 1.81.0 does not. Changing the Linux sysctl `net.ipv4.tcp_keepalive_time` alone does nothing, because it affects only sockets that have keep-alive switched on.

Verify by watching the error rate by type, under similar traffic, for longer than the usual gap between failures.

## Common mistakes

| Wrong | Right | Why |
|---|---|---|
| "408, so the provider is slow" | Find who created the 408 | The gateway creates its own |
| "Connection timed out, so the network" | Compare the time taken with the timers | The label may cover every timeout |
| "Provider sees nothing, so it is the pool" | Prove the pool is full | Many faults stop a request leaving |
| Read logs with `kubectl logs deploy/...` | Select by label with `--prefix` | It reads only one pod |
| Set the keep-alive sysctl and stop | Also switch keep-alive on in the client | The sysctl only sets the timing |
| Add replicas and close the case | Measure before and after | Fewer complaints is not proof |
| Raise timeouts | Find what is being waited for | A longer wait cannot fix an instant failure |

## Hands-on lab

Goal: see that different faults produce the same message, and tell them apart by time.

You need Python 3.10 or later. Everything runs on your machine. A small fake provider answers after 1 second, and a fake "middlebox" silently drops connections that are idle for more than 2 seconds.

```bash
mkdir timeout-lab && cd timeout-lab
python3 -m venv venv && venv/bin/pip install -q httpx

cat > lab.py <<'EOF'
import asyncio, time, httpx

async def provider(reader, writer):
    try:
        while True:
            await reader.readuntil(b"\r\n\r\n")
            await asyncio.sleep(1)
            writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok")
            await writer.drain()
    except (asyncio.IncompleteReadError, ConnectionError):
        pass
    finally:
        writer.close()

async def middlebox(reader, writer):
    up_reader, up_writer = await asyncio.open_connection("127.0.0.1", 9001)
    last, dead = time.monotonic(), False

    async def pipe(source, sink):
        nonlocal last, dead
        while data := await source.read(4096):
            dead = dead or time.monotonic() - last > 2
            if dead:
                continue  # swallow: no reply, no reset
            last = time.monotonic()
            sink.write(data)
        sink.close()

    await asyncio.gather(pipe(reader, up_writer), pipe(up_reader, writer))

class NoTimer(httpx.AsyncBaseTransport):
    async def handle_async_request(self, request):
        raise httpx.TimeoutException("no timer ran", request=request)

def client(connect=2, read=3, write=3, pool=1.5, **kwargs):
    timeout = httpx.Timeout(connect=connect, read=read, write=write, pool=pool)
    return httpx.AsyncClient(timeout=timeout, trust_env=False, **kwargs)

async def call(c, label, port=9001):
    start = time.perf_counter()
    try:
        await c.get(f"http://127.0.0.1:{port}/")
        result = "200"
    except httpx.TimeoutException as e:
        result = f"408 Connection timed out ({type(e).__name__})"
    except httpx.HTTPError as e:
        result = type(e).__name__
    print(f"{label:<14} time taken={time.perf_counter() - start:.3f}  {result}")

async def main():
    await asyncio.start_server(provider, "127.0.0.1", 9001)
    await asyncio.start_server(middlebox, "127.0.0.1", 9002)

    async with client() as c:
        await call(c, "healthy")
        await call(c, "refused", port=1)
    async with client(read=0.5) as c:
        await call(c, "slow provider")
    async with client(pool=0.5, limits=httpx.Limits(max_connections=2)) as c:
        await asyncio.gather(*(call(c, f"pool {i}") for i in range(6)))
    async with client() as c:
        await call(c, "before idle", port=9002)
        await asyncio.sleep(3)
        await call(c, "after idle", port=9002)
        await call(c, "next call", port=9002)
    async with client(connect=5, read=600, write=600, pool=600, transport=NoTimer()) as c:
        print(c.timeout)
        await call(c, "no timer")
    await asyncio.sleep(0.2)

asyncio.run(main())
EOF

venv/bin/python lab.py
```

Expected:

| Line | Result |
|---|---|
| healthy | 200 after about 1 second |
| refused | `ConnectError` in milliseconds |
| slow provider | `ReadTimeout` after about 0.5 seconds |
| pool 0 to 5 | Two succeed, four give up with `PoolTimeout` after about 0.5 seconds |
| before idle | 200 |
| after idle | `ReadTimeout` after about 3 seconds |
| next call | 200, on a new connection |
| no timer | A "timeout" at once |

Four different faults print `408 Connection timed out`: a slow provider, a full pool, a dropped connection and no timer at all. Only the name in brackets and the time tell them apart. The last case is faked on purpose: it shows that a message and a configuration cannot prove that a timer ran.

### Fix it

In `lab.py`, raise `max_connections` to 6. In the idle test, use `client(limits=httpx.Limits(keepalive_expiry=1))`. Run it again: all pool calls succeed, and the call after the pause succeeds, because the client dropped the old connection before the middlebox could.

### Break it

Set `pool=600` on the pool test, keep two connections and make 20 calls. Do they fail or wait?

### Clean up

```bash
cd .. && rm -rf timeout-lab
```

## A practice scenario

Calls through a gateway start failing with 408 for several models. The provider finds no matching errors or throttling. Pod CPU and memory look normal.

The clue is a "connection timeout" that took one millisecond with a five-second connect limit. That removes the obvious reading. It is tempting to call it pool exhaustion, but a full pool with a long pool timeout makes requests wait.

The team can add replicas to reduce harm. To close the case they still need the original exception, connection states from a failing pod and error rates before and after. The lesson: a mitigation and a cause are different things.

## Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| Instant "timeout" | The label hides another error | Original exception |
| Fails near the pool value | Pool full or leaking | Connections per pod, limits, restart history |
| Very long calls fail around 350 seconds | Silent connection dropped | Streaming and keep-alive |
| Fails near the read value | Slow model or lost reply | Provider latency, request ID |
| 429 | Quota | `InvocationThrottles` |
| 503 | Provider capacity | Provider status, another region |
| One pod only | Local state | Its connections and node |

## At scale

- Record the exception type, time taken, pod and model for every failure.
- Send a small request through each pod on a schedule, and alert on errors by type.
- Watch connections per pod and waiting requests, not only CPU and memory.
- Size the pool from peak concurrent calls per worker: request rate multiplied by call duration.
- Set a read limit that fits your longest answers. For streams, set a [stream timeout](https://docs.litellm.ai/docs/proxy/timeout).
- Give retries a limit, backoff and jitter. Retries at several layers multiply load.
- Re-read pool defaults when you upgrade. They have changed between versions.

## Interview questions

Answer each aloud before reading the outlines.

### Core

1. What does HTTP 408 tell you, and what does it not?
2. What is a connection pool, and how can it cause failures?

### Deeper

3. Some calls through your LLM gateway fail with 408 timeouts and people blame the provider. How do you find out whether the fault is theirs or yours?
4. A connection timeout took 1 ms with a 5 s connect limit. What do you conclude?
5. The provider sees no errors. Does that prove the fault is yours?

### Senior and staff

6. More replicas seemed to help. Is the incident solved?
7. How would you design timeouts, pools and retries for a gateway?

## Answer outlines

### 1. The status

A request timed out somewhere. It does not say who created the status or which timer fired.

### 2. Pools

Reused connections with a limit. Too small, leaked or stale connections make requests wait or fail.

### 3. Theirs or yours

Read the time taken and the exception. Break failures down by pod, node and model. Compare requests sent with requests the provider counted. Bypass the gateway from the same network. Inspect connections and pool limits. Mitigate, then verify.

- Follow-up: what would show it is theirs? Request IDs with server errors or model timeouts, and direct calls failing too.

### 4. One millisecond

No configured timer expired. Something raised or relabelled the error at once. Find the original exception.

### 5. No errors at the provider

It suggests the requests did not arrive or were not accepted. The gateway, the network path, DNS and credentials are all still possible.

### 6. Replicas

Not yet. They add pools and restart state. You need the cause, or at least a measured fall over a long enough window, stated as a mitigation.

### 7. Design

Pools sized from concurrency, short connect waits, read and stream limits from real latency, keep-alive or streaming for long calls, retries in one layer with backoff, fallbacks for important uses and errors that keep their original type.

## Quick recall

- Compare the time taken with every timer.
- The gateway can create a 408 itself.
- A full pool usually makes you wait.
- Silent for 350 seconds: a NAT gateway or interface endpoint drops the connection.
- A mitigation is not a diagnosis.

Review these after 1, 3, 7, 21 and 60 days:

1. What does `time taken=0.001` rule out?
2. How do you show a request never reached the provider?
3. What does bypassing the gateway not test?
4. Why can more replicas help a full pool?
5. What do you save before restarting pods?

## Wrapping up and further reading

Treat an error message as a claim made by one component, and check it against the clock.

Further reading:

- [LiteLLM: HTTP handler](https://github.com/BerriAI/litellm/blob/main/litellm/llms/custom_httpx/http_handler.py)
- [LiteLLM: pool and keep-alive defaults](https://github.com/BerriAI/litellm/blob/main/litellm/constants.py)
- [LiteLLM: timeouts](https://docs.litellm.ai/docs/proxy/timeout)
- [Bedrock: API error codes and connection timeouts](https://docs.aws.amazon.com/bedrock/latest/userguide/troubleshooting-api-error-codes.html)
- [Bedrock: runtime metrics](https://docs.aws.amazon.com/bedrock/latest/userguide/monitoring-runtime-metrics.html)
- [AWS: NAT gateway troubleshooting](https://docs.aws.amazon.com/vpc/latest/userguide/nat-gateway-troubleshooting.html)
