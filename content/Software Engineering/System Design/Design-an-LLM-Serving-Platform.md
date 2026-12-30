---
title: "Design an LLM serving platform"
date: 2026-12-29
tags: system-design, llm, ai-infrastructure, gpu, interview
---

Many teams want to call large language models. Each request can take seconds, needs expensive GPUs and varies in size a hundredfold. How do you serve them quickly without paying for idle hardware?

The short answer: put a **gateway** in front for identity, limits and routing, run models on GPU workers that **batch requests continuously**, scale on queued work and measure both the time to the first token and the speed after it.

## Why it matters

It is an increasingly common design question, and it rewards infrastructure thinking: queues, scheduling, memory and cost.

This builds on [rate limiting](Design-a-Rate-Limiter.md), [autoscaling](../../Kubernetes/Scaling/Autoscaling-Pods-Nodes-and-Events.md) and [object storage](Design-an-Object-Storage-System.md).

## The words you need

| Term | Meaning |
|---|---|
| Token | A piece of text the model reads or writes |
| Prefill | Processing the whole prompt, compute heavy |
| Decode | Producing one token at a time, memory bandwidth heavy |
| KV cache | Stored attention state for each request, held in GPU memory |
| TTFT | Time to first token |

## Requirements

- Chat and completion requests, with streaming.
- Several models and versions.
- Per team quotas, cost tracking and access control.
- Interactive traffic ahead of batch.

Ask about latency targets, context length, data rules and expected tokens a second.

### Estimate

Size in **tokens**, not requests. 100 requests a second with 500 output tokens each is 50,000 output tokens a second. If one replica sustains 5,000 at your latency target (measure it), you need ten, plus spare.

## The high-level design

```mermaid
flowchart LR
    C["Clients"] --> G["Gateway: auth, quotas, routing"]
    G --> Q["Queue with priorities"]
    Q --> R1["Model replica on GPUs"]
    Q --> R2["Model replica on GPUs"]
    M[("Model store")] --> R1
    M --> R2
    R1 --> T["Metrics, traces, usage"]
```

## The deep parts

### Batching

With **static** batching, a batch waits for its longest request. With **continuous** batching, finished requests leave and new ones join at each step, keeping the GPU busy. Servers such as vLLM do this.

### Memory

The KV cache often limits how many requests run at once. Cap context and output length. **Quantisation** shrinks weights at some cost in quality. **Prefix caching** reuses work for shared system prompts.

### Routing

Route by model, and consider sending requests with a common prefix to the same replica. Plain round robin ignores how large requests are.

### Scaling

Loading a large model takes minutes, so keep warm replicas. Scale on queue length, waiting tokens and cache use, not CPU. Plan for GPU shortages.

### Safety and data

Authenticate every call, isolate tenants, filter as required, do not log prompts by default and set token budgets to stop runaway agents.

## Hands-on lab

Goal: compare static and continuous batching.

You need Python 3. Each step produces one token for every request in the batch.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > batching.py <<'EOF'
import random

random.seed(5)
lengths = [random.choice([20, 30, 50, 400]) for _ in range(64)]
SLOTS = 8

def static():
    step, finish = 0, []
    for i in range(0, len(lengths), SLOTS):
        batch = lengths[i:i + SLOTS]
        finish += [step + n for n in batch]
        step += max(batch)
    return step, finish

def continuous():
    waiting, running, step, finish = list(lengths), [], 0, []
    while waiting or running:
        while waiting and len(running) < SLOTS:
            running.append(waiting.pop(0))
        step += 1
        running = [n - 1 for n in running]
        finish += [step] * running.count(0)
        running = [n for n in running if n]
    return step, finish

for name, (steps, finish) in (("static", static()), ("continuous", continuous())):
    print(f"{name:10} total steps {steps:5}   slot use {sum(lengths) / (steps * SLOTS):4.0%}   average finish {sum(finish) / len(finish):6.0f}")
EOF
python3 batching.py
```

Expected: continuous batching finishes the same work in far fewer steps, uses the slots much better and completes the average request sooner.

The model is simplified: real step time grows with batch size and prompt processing competes with decoding.

### Break it

- Make all lengths equal and compare the two.
- Put short requests first in the queue and watch the average.
- Add a limit on total tokens held in memory and admit requests only if they fit.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Failure handling

| Failure | Effect | Answer |
|---|---|---|
| Replica dies mid-stream | Partial answer | Client retry, tell the user |
| GPU out of memory | Requests fail | Admission limits |
| Traffic spike | Long queues | Quotas, priorities, shed batch work |
| Bad model version | Poor answers | Canary with quality checks, rollback |
| Provider outage | No capacity | Fallback model or region |

## Interview questions

### Basic

1. What is a token?
2. Why stream responses?

### Intermediate

3. What is continuous batching?
4. Why is GPU memory the limit?

### Senior and staff

5. How do you share GPUs fairly between teams?
6. Self host or use a provider?

### Scenario

7. Time to first token doubled. What do you check?

## Answer outlines

### 1. Token

The unit a model processes.

### 2. Streaming

Users see output early.

### 3. Batching

Requests join and leave the running batch at each generation step.

### 4. Memory

Weights plus a cache for every active token.

### 5. Fairness

Token based quotas, priority queues, limits and usage reporting.

### 6. Choice

Compare data rules, volume, latency, quality, operating skill and total cost.

### 7. TTFT

Queue wait, prompt length, cache hit rate, prefill competing with decode, replica count and recent changes.

## Quick recall

- Size in tokens.
- Continuous batching.
- Memory limits concurrency.
- Scale on queue.
- Keep replicas warm.

Review these after 1, 3, 7, 21 and 60 days:

1. Prefill or decode?
2. What is in the KV cache?
3. Why not scale on CPU?
4. What does prefix caching save?
5. Two latency measures?

## Wrapping up and further reading

Treat it as a scheduling and memory problem with a model inside, and say how you would measure before sizing.

Further reading:

- [vLLM documentation](https://docs.vllm.ai)
- [PagedAttention paper](https://arxiv.org/abs/2309.06180)
- [NVIDIA: mastering LLM inference optimization](https://developer.nvidia.com/blog/mastering-llm-techniques-inference-optimization/)
