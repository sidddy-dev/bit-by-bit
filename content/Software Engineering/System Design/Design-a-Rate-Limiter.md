---
title: "Design a rate limiter"
date: 2026-12-29
tags: system-design, rate-limiting, redis, reliability, interview
---

One customer's script starts calling your API in a tight loop. Within a minute, everyone else is seeing errors. You add a limit of 100 requests a minute. But you run fifty servers, so who does the counting? And what happens when the counter itself fails?

The short answer is to count in a shared, fast store with atomic updates, usually with a token bucket, to reject early with a clear response and to decide in advance whether a broken limiter should let traffic through or block it.

## Why it matters

"Design a rate limiter" is a standard system design question. It is small, but it touches algorithms, distributed state, failure modes and fairness. In operations, limits are one of the main defences against abuse and overload.

This article covers the algorithms, where callers are identified, distributed counting, failure, code and trade-offs.

## Step 1: requirements

| Question | Assumption used here |
|---|---|
| What is limited? | Calls to a public HTTP API |
| Per what? | Per account, with a separate limit per address for unauthenticated calls |
| Are bursts allowed? | Yes, short ones |
| How exact must it be? | Small overshoot is acceptable |
| How many rules? | Per plan and per endpoint, changeable without a deployment |
| What if the limiter fails? | Serve traffic, except for a few sensitive endpoints |

Quality targets: add less than 2 ms at the 99th percentile, stay available when a cache node fails and tell clients clearly when and why they were limited.

Say what a limit is **for**, because it changes the design. Protecting capacity tolerates error. Enforcing billing or stopping password guessing does not tolerate much.

## Step 2: estimates

Assume a peak of 100,000 requests a second and 1 million active accounts.

| Quantity | Estimate |
|---|---|
| Limit checks | 100,000 a second, more if each request checks several rules |
| State per account and rule | About 100 bytes including overhead |
| Total memory | About 100 MB per rule |
| Bandwidth to the store | About 200 bytes a check, so about 20 MB a second |

Memory is trivial. Operations per second and latency are the real constraints, so plan several shards of the counting store.

## Step 3: API and rules

The limiter is usually called inside a gateway or as middleware:

```text
check(key, rule, cost) -> allowed, remaining, retry_after
```

A rule, stored as configuration:

```yaml
- name: api-default
  match: { plan: free }
  key: account
  capacity: 20        # largest burst
  refill_per_second: 5
  on_failure: allow
- name: login
  match: { path: /login }
  key: address_and_username
  capacity: 5
  refill_per_second: 0.1
  on_failure: deny
```

`cost` lets an expensive call use more than one token.

### The response

```text
HTTP/1.1 429 Too Many Requests
Retry-After: 2
Content-Type: application/json

{"error": "rate_limited", "rule": "api-default"}
```

429 is defined for this purpose, and `Retry-After` tells the client how long to wait. Many APIs also send headers showing the limit and what remains. Their names vary, and a standard is still being drafted, so document yours.

Well behaved clients wait, then retry with backoff and random jitter, so that they do not all return at the same instant.

## Step 4: high-level design

```mermaid
flowchart LR
    C["Client"] --> E["Edge or CDN"]
    E --> G["API gateway with limiter"]
    G --> R["Redis shards"]
    G --> S["Services"]
    CFG["Rule store"] --> G
    G --> M["Metrics and logs"]
```

1. The edge drops obvious floods by address, before they reach you.
2. The gateway authenticates the caller and picks the rules.
3. It asks the shared store to take a token, in one atomic step.
4. If refused, it returns 429. Otherwise it forwards the request.
5. Rules are cached in the gateway and refreshed, so the rule store is not on the request path.

## Deep dive 1: the algorithm

| Algorithm | State per key | Behaviour | Use when |
|---|---|---|---|
| Fixed window | One counter | Allows twice the limit across a boundary | Rough limits |
| Sliding window log | One timestamp per request | Exact, memory heavy | Low limits that must be exact |
| Sliding window counter | Two counters | Close approximation | A limit "per minute" |
| Token bucket | Tokens and a time | Bursts, then a steady rate | Most APIs |
| Leaky bucket queue | A queue | Smooths output by delaying | Protecting a slow consumer |

A token bucket holds up to `capacity` tokens and gains `refill_per_second` each second. A request takes tokens or is refused. There is no background job: compute the refill when a request arrives.

```python
class TokenBucket:
    def __init__(self, capacity, rate):
        self.capacity = capacity
        self.rate = rate
        self.buckets = {}

    def allow(self, key, now, cost=1):
        tokens, last = self.buckets.get(key, (self.capacity, now))
        tokens = min(self.capacity, tokens + (now - last) * self.rate)
        if tokens < cost:
            self.buckets[key] = (tokens, now)
            return False
        self.buckets[key] = (tokens - cost, now)
        return True
```

Passing `now` in makes it easy to test.

## Deep dive 2: counting across many servers

If each of 50 servers keeps its own counter, a client can get up to 50 times the limit. A shared store fixes that, but reading and then writing is a race:

```mermaid
sequenceDiagram
    participant A as Server A
    participant R as Redis
    participant B as Server B
    A->>R: read, used is 49 of 50
    B->>R: read, used is 49 of 50
    A->>R: increment to 50, allow
    B->>R: increment to 51, allow
```

Make the check and the change one operation. Redis runs a Lua script atomically, so nothing else happens in the middle.

```lua
-- KEYS[1] bucket; ARGV capacity, refill per second, cost
local t = redis.call('TIME')
local now = t[1] + t[2] / 1000000
local capacity, rate, cost = tonumber(ARGV[1]), tonumber(ARGV[2]), tonumber(ARGV[3])

local data = redis.call('HMGET', KEYS[1], 'tokens', 'time')
local tokens = tonumber(data[1]) or capacity
local last = tonumber(data[2]) or now
tokens = math.min(capacity, tokens + math.max(0, now - last) * rate)

local allowed = 0
if tokens >= cost then
  tokens = tokens - cost
  allowed = 1
end

redis.call('HSET', KEYS[1], 'tokens', tokens, 'time', now)
redis.call('EXPIRE', KEYS[1], math.ceil(capacity / rate) + 1)
return { allowed, math.floor(tokens) }
```

- The time comes from Redis, so differences between server clocks do not matter.
- The expiry removes idle keys. An expired bucket and a full one mean the same.
- Scripts block other commands while they run, so keep them short.

### Sharding and hot keys

Hash the account to a shard. One very busy account lands on one shard. Options: let gateways reject locally once that key is known to be over its limit, or split its limit into several sub-keys, accepting less accuracy.

### Saving round trips

A gateway can take a batch of tokens from the shared bucket and spend them locally. This cuts load and latency, at the cost of accuracy: unused tokens in one gateway are not available to others.

| Approach | Accuracy | Latency and load |
|---|---|---|
| Shared check for every request | High | One round trip each |
| Local batches from a shared bucket | Medium | Much lower |
| Local limits only, divided by server count | Low with uneven traffic | None |

## Deep dive 3: when the limiter fails

Decide this before it happens, per rule.

- **Fail open**, allow the request: right for general API limits. A broken limiter should not take down the product.
- **Fail closed**, refuse: right where the limit is a security control, such as login attempts or an action that costs money.

Either way:

- Give the store call a short timeout, such as a few milliseconds, and stop calling it for a while after repeated errors.
- Keep a rough local limit as a fallback.
- Alert, because failing open silently means you have no protection.
- Validate rule changes, roll them out gradually and keep a way to switch a rule off.

If a Redis primary fails over to a replica, recent counts can be lost, so a client may briefly get more than its limit. For capacity protection that is fine.

## Deep dive 4: identifying the caller

Use the account from a verified credential when there is one. An address is a weak identity: many users can share one, and attackers can use many.

Behind proxies, read `X-Forwarded-For` **from the right**. Each proxy appends the address it saw, so only entries added by proxies you trust are reliable. Anything further left was supplied by the client and can be invented.

```python
import ipaddress

TRUSTED = [ipaddress.ip_network("10.0.0.0/8")]

def client_address(peer, forwarded_for):
    """peer is the address on the other end of the TCP connection."""
    chain = [part.strip() for part in forwarded_for.split(",") if part.strip()]
    for address in reversed(chain + [peer]):
        ip = ipaddress.ip_address(address)
        if not any(ip in network for network in TRUSTED):
            return str(ip)
    return peer
```

With IPv6, limit by a prefix such as `/64`, since one user often controls a whole block.

## Rate limiting is not the only protection

| Tool | Limits | Decides by |
|---|---|---|
| Rate limiter | Requests per time | Who is calling |
| Concurrency limiter | Requests in progress | Who is calling, or the endpoint |
| Load shedder | Whatever the system cannot handle | System health and request priority |

Stripe [describes](https://stripe.com/blog/rate-limiters) running four kinds together: a request rate limiter using token buckets, a concurrent request limiter, and two load shedders that protect capacity for critical requests. A rate limit set for one client does not save you when every client is within its limit and the total is too much.

## Bottlenecks and failures

| Failure | Effect | Response |
|---|---|---|
| A store shard is down | Its keys cannot be counted | Replica failover, then the failure policy |
| Store latency rises | Every request slows | Short timeout and circuit breaker |
| A bad rule is published | Good traffic is refused | Validate, stage, instant rollback |
| A gateway restarts | Local batches are lost | Harmless, at most a few tokens |
| Clock differences | Wrong refill | Use the store's time |
| Retry storm after limiting | Load returns in waves | `Retry-After`, backoff and jitter |

### Several regions

A global counter adds cross-region latency to every request. Usually each region enforces its own share, or counts are exchanged in the background. State that a client spreading calls across regions can exceed the global limit for a short time.

## Trade-offs

| Choice | Gain | Cost |
|---|---|---|
| Token bucket | Bursts and little memory | Two settings to tune |
| Shared store | One view of usage | A network dependency |
| Local caching | Speed | Overshoot |
| Fail open | Availability | No protection during failure |
| Edge enforcement | Cheap rejection | Less knowledge about the caller |

## Presenting it in 45 minutes

| Minutes | Do |
|---|---|
| 0 to 5 | What is limited, why, and the failure behaviour |
| 5 to 10 | Estimates and the check interface |
| 10 to 20 | Design diagram and a request walk through |
| 20 to 35 | Algorithm, atomic updates, then sharding |
| 35 to 45 | Failures, regions, monitoring and trade-offs |

## Common mistakes

### Counting on each server without saying so

The real limit then depends on the number of servers.

### Read, then write

Concurrent requests pass together.

### No failure decision

"Redis is highly available" is not an answer.

### Trusting client headers

A client can claim any address.

### Limiting only by address

It blocks shared networks and misses distributed abuse.

### Rejecting without guidance

Without `Retry-After` and a clear error, clients retry immediately.

## Hands-on lab

Goal: compare algorithms at a window boundary, break a limit with a race and fix it atomically.

You need Python 3 and Docker.

```bash
LAB=$(mktemp -d)
cd "$LAB"
```

### Step 1: the boundary

```bash
cat > algorithms.py <<'EOF'
LIMIT, WINDOW = 100, 60

def fixed(times):
    counts, allowed = {}, 0
    for now in times:
        slot = int(now // WINDOW)
        if counts.get(slot, 0) < LIMIT:
            counts[slot] = counts.get(slot, 0) + 1
            allowed += 1
    return allowed

def sliding(times):
    counts, allowed = {}, 0
    for now in times:
        slot = int(now // WINDOW)
        overlap = 1 - (now % WINDOW) / WINDOW
        if counts.get(slot - 1, 0) * overlap + counts.get(slot, 0) < LIMIT:
            counts[slot] = counts.get(slot, 0) + 1
            allowed += 1
    return allowed

def bucket(times):
    tokens, last, allowed = LIMIT, times[0], 0
    for now in times:
        tokens = min(LIMIT, tokens + (now - last) * LIMIT / WINDOW)
        last = now
        if tokens >= 1:
            tokens -= 1
            allowed += 1
    return allowed

times = [59.9] * 100 + [60.1] * 100
for name, limiter in (("fixed window", fixed), ("sliding counter", sliding), ("token bucket", bucket)):
    print(f"{name:<16} allowed {limiter(times)} of 200 within 0.2 seconds")
EOF
python3 algorithms.py
```

It prints:

```text
fixed window     allowed 200 of 200 within 0.2 seconds
sliding counter  allowed 101 of 200 within 0.2 seconds
token bucket     allowed 100 of 200 within 0.2 seconds
```

### Step 2: break a limit with a race

```bash
docker run -d --rm --name rl-lab redis:7-alpine
sleep 2
docker exec rl-lab redis-cli set used 0
docker exec rl-lab sh -c 'for i in $(seq 200); do
  ( n=$(redis-cli get used); [ "$n" -lt 50 ] && redis-cli incr used >/dev/null && echo yes ) &
done; wait' | wc -l
```

The limit is 50. More requests are allowed, because many read the same value before any of them increments it. One run allowed 101.

### Step 3: make it atomic

```bash
cat > limit.lua <<'EOF'
local used = tonumber(redis.call('GET', KEYS[1]) or '0')
if used >= tonumber(ARGV[1]) then return 0 end
redis.call('INCR', KEYS[1])
redis.call('EXPIRE', KEYS[1], ARGV[2], 'NX')
return 1
EOF
docker cp limit.lua rl-lab:/limit.lua
docker exec rl-lab sh -c 'for i in $(seq 200); do redis-cli --eval /limit.lua fixed , 50 60 & done; wait' | grep -c 1
```

Expected: exactly 50.

### Step 4: a token bucket in Redis

```bash
cat > bucket.lua <<'EOF'
local t = redis.call('TIME')
local now = t[1] + t[2] / 1000000
local capacity, rate, cost = tonumber(ARGV[1]), tonumber(ARGV[2]), tonumber(ARGV[3])
local data = redis.call('HMGET', KEYS[1], 'tokens', 'time')
local tokens = tonumber(data[1]) or capacity
local last = tonumber(data[2]) or now
tokens = math.min(capacity, tokens + math.max(0, now - last) * rate)
local allowed = 0
if tokens >= cost then
  tokens = tokens - cost
  allowed = 1
end
redis.call('HSET', KEYS[1], 'tokens', tokens, 'time', now)
redis.call('EXPIRE', KEYS[1], math.ceil(capacity / rate) + 1)
return { allowed, math.floor(tokens) }
EOF
docker cp bucket.lua rl-lab:/bucket.lua
docker exec rl-lab sh -c 'take() { redis-cli --eval /bucket.lua user1 , 10 2 1 | head -1; }
for i in $(seq 15); do printf "%s " $(take); done; echo
sleep 1.1
for i in $(seq 5); do printf "%s " $(take); done; echo'
```

Expected: ten ones and then zeros. After about a second, two more are allowed.

### Break it

- Stop the container and decide what your code should do on each endpoint.
- Change the cost to 3 and predict the first line.
- In step 1, move the second batch to `90.0` and explain each result.

### Clean up

```bash
docker rm -f rl-lab
cd /
rm -rf "$LAB"
```

## A real incident: Google Cloud, June 2025

This was not a rate limiter alone, but the service that performs authorization, policy and quota checks for Google's APIs, and it shows what failing closed can cost. Google [reported](https://status.cloud.google.com/incidents/ow5i3PPK96RduMcb1SsW):

- A new quota checking path had been released without proper error handling or a feature flag. The rollout never exercised it.
- A policy change with blank fields was replicated around the world within seconds.
- The blank fields hit the untested path, a null pointer crashed the service and it went into a crash loop in every region. API requests were rejected.
- The team disabled the path, with recovery starting within about 40 minutes.
- In a large region, restarting tasks overloaded the database behind them, because they did not back off with randomness. Recovery there took much longer.

Google said it would make the checks fail open, put such changes behind flags that are off by default and use randomized exponential backoff.

Lessons for your design: treat rules as risky deployments, validate them, roll them out gradually, fail open where safety allows and make restarts gentle.

## Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| Clients exceed the limit | Per-server counting or a race | Where the state lives and whether updates are atomic |
| Good users blocked | Shared address or a wrong rule | The key used and recent rule changes |
| Everyone limited at once | Limiter counting the proxy's address | How the client address is derived |
| Latency up on all requests | Slow store | Store latency and timeouts |
| Bursts of 429 on the minute | Fixed windows resetting | Use a bucket or sliding window |
| Limits reset unexpectedly | Failover or eviction | Store events and memory policy |

## What senior and staff answers add

- Separate the goals: abuse, fairness, cost and capacity need different limits.
- State the failure policy per rule, and how you would know the limiter is not working.
- Run new limits in a report-only mode first, to see who would be blocked.
- Give customers visibility: headers, dashboards and a way to ask for more.
- Track the rate of refusals by rule and account, the latency added and the fallback use.
- Plan adaptive limits that react to system health, and say why they are harder to explain to users.

## Likely follow-up questions

### Core

1. Why a token bucket?
2. What do you return to a limited client?
3. Where would you enforce the limit?

### Deeper

4. How do you stop two servers both allowing the last request?
5. What happens if Redis is down?
6. How do you handle one enormous customer?

### Senior and staff

7. How would you enforce a global limit across three regions?
8. How do you introduce a limit without breaking customers?

### Live

9. "Customers report 429 errors although they say they are within their limit."

## Answer outlines

### 1. Token bucket

Allows bursts up to a set size, holds a steady average and needs only two values per key.

### 2. Response

429, `Retry-After`, a machine readable reason and the documented quota headers.

### 3. Placement

Coarse limits at the edge, per account limits at the gateway and business rules in the application.

### 4. Atomicity

A script or atomic command in the shared store, so check and update cannot interleave.

### 5. Store down

Timeout, circuit breaker, then allow or deny by rule, with a local fallback and an alert.

### 6. Large customer

Own limits, possibly a dedicated shard, local batches and a conversation about capacity.

### 7. Global limit

Choose between latency and accuracy: a home region per account, a share per region adjusted over time or asynchronous exchange of counts. State the possible overshoot.

### 8. Rollout

Measure current use, set limits above normal peaks, run in report-only mode, tell affected users, enable gradually and keep a switch.

### 9. Unexpected 429

Ask for examples with times and request IDs. Find which rule refused, by which key. Check client concurrency and retries, several keys sharing one account, address derivation behind proxies, boundary effects and recent rule changes. Compare your count with theirs, then fix or explain.

## Quick recall

- Say why you are limiting.
- Token bucket for most APIs.
- Check and update atomically.
- Use the store's clock.
- Choose fail open or closed per rule.
- 429 with `Retry-After`.
- Read forwarded addresses from the right.
- Rules are deployments.

Review these after 1, 3, 7, 21 and 60 days:

1. Why can a fixed window allow twice the limit?
2. Write a token bucket from memory.
3. What makes the Lua script safe?
4. When would you fail closed?
5. How do local batches trade accuracy for speed?
6. What turned Google's crash into a long outage in one region?

## Wrapping up and further reading

The algorithm is the easy part. The strong answer explains who is counted, where the count lives, what happens at the edges and what happens when the limiter itself breaks. Present the design aloud, then run steps 2 and 3 until the race is obvious to you.

Further reading:

- [Stripe: scaling your API with rate limiters](https://stripe.com/blog/rate-limiters)
- [RFC 6585: status code 429](https://www.rfc-editor.org/rfc/rfc6585#section-4)
- [Redis: scripting with Lua](https://redis.io/docs/latest/develop/programmability/eval-intro/)
- [IETF draft: RateLimit header fields](https://datatracker.ietf.org/doc/draft-ietf-httpapi-ratelimit-headers/)
- [Google Cloud: June 2025 incident report](https://status.cloud.google.com/incidents/ow5i3PPK96RduMcb1SsW)
