---
title: "Fine-tuning and training basics"
date: 2026-12-29
tags: ai, fine-tuning, lora, training, interview
---

A model answers support questions but never in your company's format, and it does not know last week's policy change. Someone proposes fine-tuning to solve both. Will it?

The short answer: **fine-tuning** adjusts a model with examples and suits **behaviour**, such as format, tone or a narrow task. **Changing facts** belong in the prompt or retrieval. Try better prompts and retrieval first, and judge every option with the same evaluation.

## Why it matters

Teams often reach for training too early. Interviewers want the decision made on evidence and an understanding of the data pipeline.

This builds on [how LLMs work](How-LLMs-Work.md), [retrieval](../RAG/Retrieval-Augmented-Generation.md) and [evaluation](../Evaluation/Evaluating-LLM-Systems.md).

## The pieces involved

| Option | Changes | Good for | Cost |
|---|---|---|---|
| Prompting | Instructions and examples | Most first attempts | Low |
| RAG | Supplied knowledge | Changing or private facts | Indexing and retrieval |
| Fine-tuning | Model weights | Consistent behaviour | Data, training, upkeep |
| Pretraining | Everything | Very few organisations | Very high |

```mermaid
flowchart LR
    C["Collect examples"] --> Cl["Clean and remove personal data"] --> Sp["Split train and test"] --> T["Train"] --> Ev["Evaluate against baseline"] --> D["Deploy and monitor"]
    Ev -->|not better| C
```

## LoRA

Instead of updating all weights, **LoRA** freezes them and trains two small matrices per chosen layer, whose product is added. That needs far less memory and produces a small adapter file. **QLoRA** also keeps the frozen model quantised.

## Data

Quality matters more than quantity: correct, consistent, representative examples. Keep test data separate, remove duplicates across the split (**leakage** inflates scores) and check licences and consent. A model can repeat what it was trained on.

## Training pitfalls

**Overfitting:** training loss falls while test results worsen. **Forgetting:** other abilities degrade. A new base model means training again.

## Hands-on lab

Goal: count LoRA parameters and catch leakage in a data split.

You need Python 3.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > lora.py <<'EOF'
import random, re

layers, matrices, size, rank = 32, 4, 4096, 16
full = layers * matrices * size * size
lora = layers * matrices * 2 * size * rank
print(f"full update: {full / 1e9:.2f} billion values")
print(f"LoRA rank {rank}: {lora / 1e6:.1f} million values ({lora / full:.2%})")

examples = ["How do I reset my password?", "how do i reset my password", "Where is my order?",
            "Can I get a refund?", "How long is delivery?", "Where is my order ?"]
random.seed(0)
random.shuffle(examples)
train, test = examples[:4], examples[4:]
normal = lambda t: " ".join(re.findall(r"[a-z0-9]+", t.lower()))

print("exact duplicates across split:     ", len(set(train) & set(test)))
print("normalised duplicates across split:", len({normal(t) for t in train} & {normal(t) for t in test}))
unique = list({normal(t): t for t in examples}.values())
print(f"after deduplication: {len(examples)} -> {len(unique)} examples")
EOF
python3 lora.py
```

Expected: LoRA trains under 1% of the values of a full update of those matrices. An exact comparison finds no overlap, while comparing normalised text finds the same question on both sides of the split.

Deduplicate **before** splitting.

### Break it

- Double the rank and see the parameter count.
- Split after deduplication and confirm the overlap is zero.
- Add a paraphrase that normalising cannot catch and decide how you would.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Great test score, poor use | Leakage or unlike data | Clean split, real cases |
| Worse at other tasks | Forgetting | Smaller adapter, broader evaluation |
| Inconsistent output | Inconsistent examples | Fix the data |
| Loss rises or explodes | Learning rate, bad data | Lower rate, inspect |

## Production notes

- Version data, base model, code and adapter together.
- Record where data came from.
- Keep the previous model for rollback.
- Recheck safety after tuning.

## Interview questions

### Basic

1. What is fine-tuning?
2. Fine-tuning or RAG?

### Intermediate

3. How does LoRA work?
4. What is data leakage?

### Senior and staff

5. Design a pipeline to fine-tune and release models.
6. How do you decide it is worth it?

### Scenario

7. The tuned model scores 98% in tests and users complain. Why?

## Answer outlines

### 1. Fine-tuning

Further training of an existing model on chosen examples.

### 2. Choice

Behaviour against knowledge; they can be combined.

### 3. LoRA

Small trainable low rank matrices added to frozen weights.

### 4. Leakage

Test information present in training.

### 5. Pipeline

Data collection and review, deduplication and privacy checks, reproducible training, evaluation gates, registry, canary and monitoring.

### 6. Worth it

Compare gain over the best prompt and retrieval baseline with the cost of data, training, serving and retraining.

### 7. Gap

Leakage, a test set unlike real use or a narrow metric.

## Quick recall

- Prompt and retrieve first.
- Tune behaviour, not fresh facts.
- LoRA trains small matrices.
- Deduplicate before splitting.
- Evaluate against a baseline.

Review these after 1, 3, 7, 21 and 60 days:

1. Which option for changing facts?
2. What does rank control?
3. What is overfitting?
4. Why check licences?
5. What must be versioned?

## Wrapping up and further reading

Have a baseline and a test set before training anything, or you cannot know whether it helped.

Further reading:

- [LoRA paper](https://arxiv.org/abs/2106.09685)
- [QLoRA paper](https://arxiv.org/abs/2305.14314)
- [Hugging Face PEFT documentation](https://huggingface.co/docs/peft)
