---
title: "Model serving and inference optimisation"
date: 2026-12-29
tags: ai, inference, vllm, gpu, interview
---

A model needs 16 GB for its weights and the GPU has 24 GB, so it should fit. It does, until twenty users arrive and it runs out of memory. Where did the rest go?

The short answer: besides weights, every active request keeps a **KV cache** that grows with its length. Serving well means managing that memory, **batching** continuously, and choosing between **latency and throughput**.

## Why it matters

It is core knowledge for AI infrastructure roles. Interviewers ask you to size memory and explain where time goes.

This builds on [how LLMs work](../LLM%20Fundamentals/How-LLMs-Work.md) and the [serving platform design](../../Software%20Engineering/System%20Design/Design-an-LLM-Serving-Platform.md).

## The pieces involved

```mermaid
flowchart LR
    R["Requests"] --> Sch["Scheduler: batching and memory"]
    Sch --> Pre["Prefill"] --> Dec["Decode, token by token"]
    KV[("KV cache")] <--> Dec
    Dec --> Out["Streamed tokens"]
```

### Where memory goes

```text
weights  ≈ parameters × bytes per parameter
KV cache ≈ 2 × layers × KV heads × head size × bytes × tokens held
```

The 2 is one key and one value. "Tokens held" is summed over all active requests.

## Optimisations

| Technique | Helps | Cost |
|---|---|---|
| Continuous batching | Throughput | Individual latency can rise |
| Paged KV cache (as in vLLM) | Less wasted memory | Scheduling complexity |
| Prefix caching | Repeated system prompts | Only shared prefixes |
| Quantisation (8 or 4 bit) | Memory and often speed | Some quality |
| Speculative decoding | Latency, when guesses are good | Extra model and memory |
| Splitting across GPUs | Models too big for one | Communication overhead |

## Measuring

- **Time to first token:** queue plus prefill.
- **Time per output token:** decode speed.
- **Throughput:** total tokens a second.

Benchmark with your own prompt and output lengths. Larger batches raise throughput and can slow each user.

## Hands-on lab

Goal: size memory for a model and see quantisation error.

You need Python 3. The model shape is an example; read yours from its configuration file.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > size.py <<'EOF'
import random

params, layers, kv_heads, head_dim = 8e9, 32, 8, 128
GiB = 1024 ** 3

for bits in (16, 8, 4):
    print(f"weights at {bits:2} bit: {params * bits / 8 / GiB:5.1f} GiB")

per_token = 2 * layers * kv_heads * head_dim * 2      # 16 bit values
print(f"KV cache per token: {per_token / 1024:.0f} KiB")

free = 24 * GiB - params * 2 / GiB * GiB - 2 * GiB    # 24 GiB card, 2 GiB overhead
for length in (1_000, 8_000, 32_000):
    print(f"  {length:6} token requests that fit: {int(free // (per_token * length))}")

random.seed(0)
weights = [random.gauss(0, 1) for _ in range(10_000)]
top = max(map(abs, weights))
for bits in (8, 4):
    step = top / (2 ** (bits - 1) - 1)
    error = sum(abs(w - round(w / step) * step) for w in weights) / len(weights)
    print(f"{bits} bit rounding, mean error: {error:.4f}")
EOF
python3 size.py
```

Expected: 16 bit weights take about 15 GiB, leaving room for only a handful of long requests. Longer requests reduce how many fit in proportion. Four bit rounding has a much larger error than eight bit.

Real quantisation methods are cleverer than this uniform rounding and lose less.

### Break it

- Quantise the weights to 8 bit and recompute how many requests fit.
- Halve the KV values to 8 bit and compare.
- Add a shared 2,000 token system prompt cached once.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Out of memory under load | Cache, long contexts | Limit length and concurrency |
| High first token time | Queue or long prompts | Scale, prefix cache |
| Slow generation | Batch too large, throttling | Tune, check GPU metrics |
| Quality drop | Quantisation | Evaluate before adopting |

## Production notes

- Set maximum input and output lengths.
- Evaluate quality with every optimisation.
- Track preempted or rejected requests.
- Pin model, server and driver versions.

## Interview questions

### Basic

1. What uses GPU memory?
2. What is quantisation?

### Intermediate

3. Why is decode memory bound?
4. What does paged attention solve?

### Senior and staff

5. Size GPUs for a given traffic.
6. Latency or throughput: how do you choose?

### Scenario

7. Long documents crash the server. What do you change?

## Answer outlines

### 1. Memory

Weights, KV cache, activations and runtime overhead.

### 2. Quantisation

Storing numbers with fewer bits.

### 3. Decode

Each step reads the weights to produce one token.

### 4. Paging

Allocates cache in blocks, avoiding large reserved gaps.

### 5. Sizing

Token rates, lengths, concurrency, memory, then benchmark and add headroom.

### 6. Choice

By use: interactive needs low latency, batch wants throughput.

### 7. Long

Enforce limits, admission by memory, chunk or summarise, or use larger memory.

## Quick recall

- Weights plus cache.
- Cache grows with tokens.
- Batch continuously.
- Quantise, then evaluate.
- Benchmark real lengths.

Review these after 1, 3, 7, 21 and 60 days:

1. The KV cache formula?
2. Two latency measures?
3. What does prefix caching reuse?
4. Why can bigger batches hurt users?
5. When to split a model across GPUs?

## Wrapping up and further reading

Do the memory arithmetic first. It rules options in or out before any benchmark.

Further reading:

- [PagedAttention paper](https://arxiv.org/abs/2309.06180)
- [vLLM documentation](https://docs.vllm.ai)
- [Hugging Face: LLM inference optimization](https://huggingface.co/docs/transformers/llm_optims)
