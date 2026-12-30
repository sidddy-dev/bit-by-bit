---
title: "LLM gateways: routing and response caching"
date: 2026-12-29
tags: ai, llm, gateway, caching, interview
---

Many requests to your models are the same question again, and you pay for each. So you cache answers by similarity, and one customer receives another customer's answer. What went wrong?

The short answer: a **gateway** is one controlled path to model providers. It can **route** requests by need and **cache** repeated work, but a cache key must include everything that changes the answer, above all **who is asking**.

## Why it matters

Gateways are becoming standard platform components. Interviewers ask how you control cost without harming correctness or privacy.

A gateway also holds the provider keys, enforces limits, survives provider failures and tracks spend. It builds on [rate limiting](../../Software%20Engineering/System%20Design/Design-a-Rate-Limiter.md) and [retries](../../Software%20Engineering/Algorithms/Rate-Limiting-and-Retry-with-Backoff.md).

## The pieces involved

```mermaid
flowchart LR
    C["Client"] --> G["Gateway: auth, limits"]
    G --> K{"In cache?"}
    K -->|yes| C
    K -->|no| R{"Route"}
    R --> S["Small model"]
    R --> L["Large model"]
    S --> C
    L --> C
```

## Limits, failover and cost

- **Keys:** each team gets its own gateway key. Provider keys never leave the gateway.
- **Rate limits:** on both requests and tokens per minute, so one team cannot starve the rest.
- **Budgets:** the real cost is known only after the reply. Reserve the worst case first (input plus maximum output), then settle to actual use, or parallel calls can all slip under the limit.
- **Failover:** retry brief errors with backoff and jitter, then use a fallback defined for that use case. Test it with the same evaluations, and check it is allowed to receive the data.
- **Cost tracking:** record tokens, model and price for every call and attribute them to a team and feature.

The gateway is now a dependency of everything behind it. Run several copies, and decide in advance what happens when its database or limit store is down.

## Routing

| Rule | Example |
|---|---|
| By task | Classification to a small model |
| By data rule | Sensitive data only to approved models |
| By need | Long context or tool use to a capable model |
| By health | Away from a failing provider |
| Cascade | Try small, escalate if a check fails |

A cascade saves money only if most requests stay small and the check is reliable. Evaluate every route.

## Three kinds of caching

| Kind | Reuses | Risk |
|---|---|---|
| Exact response cache | Answer for an identical request | Stale answers |
| Semantic cache | Answer for a similar question | **Wrong** answer |
| Prompt prefix cache | Computation for a shared beginning | Little; offered by many providers and servers |

The key needs: tenant or user scope, model and version, all messages and the system prompt, tools, sampling settings and the version of any retrieved data. Do not cache answers that depend on the time or cause actions.

## Hands-on lab

Goal: see a safe key, a leak and a wrong semantic hit.

You need Python 3.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > cache.py <<'EOF'
import hashlib, json, re

calls = 0
def model(tenant, question):
    global calls
    calls += 1
    return f"answer for {tenant}: {question}"

def run(label, key_fields):
    global calls
    calls, cache, wrong = 0, {}, 0
    requests = [("acme", "what is my balance"), ("acme", "what is my balance"), ("globex", "what is my balance")]
    for tenant, question in requests:
        fields = {"tenant": tenant, "question": question, "model": "m1"}
        key = hashlib.sha256(json.dumps([fields[f] for f in key_fields]).encode()).hexdigest()
        if key not in cache:
            cache[key] = model(tenant, question)
        wrong += not cache[key].startswith(f"answer for {tenant}:")
    print(f"{label:22} model calls={calls} answers from another tenant={wrong}")

run("key without tenant", ["question", "model"])
run("key with tenant", ["tenant", "question", "model"])

def similarity(a, b):
    x, y = set(re.findall(r"\w+", a)), set(re.findall(r"\w+", b))
    return len(x & y) / len(x | y)

first = "how do I enable two factor login"
second = "how do I disable two factor login"
print(f"similarity {similarity(first, second):.2f} -> a semantic cache at 0.7 would reuse the answer")
EOF
python3 cache.py
```

Expected: without the tenant in the key there is only one model call, and one answer goes to the wrong customer. With it there are two calls and none leak. "Enable" and "disable" questions look similar although their answers are opposite.

Real semantic caches compare embeddings, which can make the same mistake.

### Break it

- Add an expiry time to entries.
- Leave the model version out of the key, then upgrade the model.
- Raise the similarity threshold and see what hit rate remains.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Stale answers | No expiry or data version | Add both |
| Leaked answers | Key lacks scope | Include identity and permissions |
| Low hit rate | Varying timestamps in prompts | Keep the prefix stable |
| Routing lowers quality | Unevaluated rules | Test each route |

## Production notes

- Start with prefix and exact caching.
- Encrypt and expire cached content.
- Let callers bypass the cache.
- Report hit rate, savings and errors per route.

## Interview questions

### Basic

1. What does an LLM gateway do?
2. Exact or semantic cache?

### Intermediate

3. What goes into a cache key?
4. How does prompt prefix caching save money?

### Senior and staff

5. Halve model spend without harming quality.
6. How do you route sensitive data?

### Scenario

7. A user sees details about someone else in an answer. What do you check?

## Answer outlines

### 1. Gateway

Central authentication, limits, routing, logging and cost control.

### 2. Cache

Identical requests against similar meaning, which can be wrong.

### 3. Key

Everything that affects the answer, including scope and versions.

### 4. Prefix

The shared beginning is processed once and reused.

### 5. Halve

Measure by use case, trim prompts, cache, use smaller models where evaluations pass and set budgets.

### 6. Sensitive

Classify, restrict to approved routes, enforce at the gateway and fail closed.

### 7. Leak

Disable the cache, check key scope and retrieval permissions, purge, then investigate logs and notify.

## Quick recall

- Scope every key.
- Semantic hits can be wrong.
- Prefix caching is low risk.
- Evaluate routes.
- Fail closed for sensitive data.

Review these after 1, 3, 7, 21 and 60 days:

1. Three kinds of caching?
2. Why include the model version?
3. When does a cascade pay off?
4. What should not be cached?
5. First step after a cross-tenant leak?

## Wrapping up and further reading

A cache is another place data lives. Give it the same access rules as the source.

Further reading:

- [LiteLLM: caching](https://docs.litellm.ai/docs/proxy/caching)
- [Anthropic: prompt caching](https://docs.anthropic.com/en/docs/build-with-claude/prompt-caching)
- [OWASP: top 10 for LLM applications](https://genai.owasp.org/llm-top-10/)
