---
title: "LLM observability, safety and cost"
date: 2026-12-29
tags: ai, llm, observability, security, cost, interview
---

The model bill doubled, one user's data showed up in a log and someone talked the assistant into ignoring its rules. Normal service dashboards showed everything green. What do LLM applications need that others do not?

The short answer: record each request's **prompt, retrieval, tool calls, tokens, latency and outcome**, protect that data, assume instructions can be **injected**, check inputs and outputs and enforce **token budgets**.

## Why it matters

Running these systems is different from building a demo. Interviewers ask how you know it works, stays safe and stays affordable.

This builds on [tracing](../../Observability/Tracing/Distributed-Tracing-and-OpenTelemetry.md), [agents](../Agents/Agents-Tool-Calling-and-Guardrails.md) and [evaluation](../Evaluation/Evaluating-LLM-Systems.md).

## The pieces involved

```mermaid
flowchart LR
    I["Input"] --> IC["Input checks"] --> M["Model and tools"] --> OC["Output checks"] --> U["User"]
    IC --> T["Trace and metrics"]
    M --> T
    OC --> T
    T --> E["Evaluation and alerts"]
```

## Observability

| Signal | Why |
|---|---|
| Input and output tokens | Cost and limits |
| Time to first token, total time | Experience |
| Model and prompt version | Explain changes |
| Retrieved document IDs, tool calls | Debug answers |
| Refusals, errors, feedback | Quality |

OpenTelemetry has conventions for generative AI that are still evolving. Prompts and outputs often contain personal data: redact, restrict, sample and set short retention.

## Safety

**Prompt injection** is text that tries to override instructions, directly or hidden in documents and web pages. There is no complete filter. Limit what a successful injection can do: least privilege, approvals, no secrets in prompts and controlled outbound actions.

Also check for personal data, unsafe content and unsupported claims. Treat output as untrusted before showing it as HTML or running it.

## Cost

`cost = input tokens × input price + output tokens × output price`

Attribute it to a team and feature, set budgets and limits on output length, shorten prompts, use caching and smaller models where evaluation allows and alert on unusual spend.

## Hands-on lab

Goal: trace calls with redaction and a budget.

You need Python 3. Token counts are approximated and prices invented.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > obs.py <<'EOF'
import json, re

PRICE_IN, PRICE_OUT, BUDGET = 3.0, 15.0, 0.02      # per million tokens, dollars
spent = 0.0
tokens = lambda text: max(1, len(text) // 4)
redact = lambda text: re.sub(r"[\w.+-]+@[\w-]+\.\w+", "[email]", text)

def call(user, prompt, max_output):
    global spent
    worst = (tokens(prompt) * PRICE_IN + max_output * PRICE_OUT) / 1e6
    if spent + worst > BUDGET:
        print(json.dumps({"user": user, "status": "blocked: budget"}))
        return
    reply = "ok " * min(max_output, 200)
    cost = (tokens(prompt) * PRICE_IN + tokens(reply) * PRICE_OUT) / 1e6
    spent += cost
    print(json.dumps({"user": user, "status": "ok", "in": tokens(prompt), "out": tokens(reply),
                      "cost": round(cost, 5), "prompt": redact(prompt)[:40]}))

call("asha", "Summarise the ticket from ben@example.com", 500)
call("batch", "x " * 6000, 500)
call("batch", "x " * 6000, 500)
print(f"spent {spent:.4f} of {BUDGET}")
EOF
python3 obs.py
```

Expected: the email is masked in the log. The first large request is allowed and the second is blocked before it is sent, because its worst case would pass the budget.

### Break it

- Put a phone number or token in the prompt and see what redaction misses.
- Check the budget after the call instead of before.
- Run two calls concurrently and think about reserving the worst case.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Troubleshooting

| Symptom | Likely cause | Check |
|---|---|---|
| Bill spike | Loop, long history, new feature | Tokens by caller |
| Slow responses | Long prompts, provider | Time by stage |
| Quality drop | Model or prompt change | Versions and evaluations |
| Unsafe output | Injection or missing check | Trace of inputs and tools |

## Production notes

- Have a switch to disable a feature or tool.
- Collect user feedback next to traces.
- Red team before release and after changes.
- Define what happens when a check fails.

## Interview questions

### Basic

1. What would you log for an LLM call?
2. What is prompt injection?

### Intermediate

3. How do you control cost?
4. How do you protect logged prompts?

### Senior and staff

5. Design observability for many LLM applications.
6. How do you defend an agent that reads email?

### Scenario

7. Spend rose tenfold overnight. What do you do?

## Answer outlines

### 1. Log

Versions, tokens, latency, retrieved sources, tool calls, outcome, with privacy controls.

### 2. Injection

Input that changes the model's behaviour against the developer's intent.

### 3. Cost

Attribution, budgets, limits, caching, routing and prompt size.

### 4. Protect

Redaction, access control, encryption, short retention.

### 5. Many applications

Shared gateway and SDK, common schema, per team dashboards, evaluation hooks and privacy by default.

### 6. Email

Treat content as untrusted, no automatic sending, limited tools, approvals and monitoring.

### 7. Spike

Find the caller, stop or limit it, check for a loop or stolen key, rotate if needed and add a budget alert.

## Quick recall

- Trace every step.
- Protect the traces.
- Limit what injection can do.
- Reserve before spending.
- Attribute cost.

Review these after 1, 3, 7, 21 and 60 days:

1. Five signals to record?
2. Why can no filter stop all injection?
3. The cost formula?
4. Why check the budget before the call?
5. What is in a red team test?

## Wrapping up and further reading

Design as if the model will one day say or try the wrong thing, and make sure you will see it and it cannot do much.

Further reading:

- [OWASP: top 10 for LLM applications](https://genai.owasp.org/llm-top-10/)
- [OpenTelemetry: generative AI conventions](https://opentelemetry.io/docs/specs/semconv/gen-ai/)
- [NIST AI Risk Management Framework](https://www.nist.gov/itl/ai-risk-management-framework)
