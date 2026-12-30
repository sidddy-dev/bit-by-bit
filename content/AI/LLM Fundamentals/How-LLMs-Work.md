---
title: "How large language models work"
date: 2026-12-29
tags: ai, llm, fundamentals, interview
---

Ask a model the same question twice and you get two different answers. Give it a long document and it forgets the start, or refuses the request. Why does software behave like that?

The short answer: a **large language model** predicts the next **token** from the tokens before it, one at a time. It chooses from a **probability distribution**, so output can vary, and it can only see what fits in its **context window**.

## Why it matters

Infrastructure and platform roles now run and integrate these models. Interviewers expect a clear, high-level explanation without hand waving.

This is the base for [retrieval](../RAG/Retrieval-Augmented-Generation.md) and [serving](../LLM%20Infrastructure/Model-Serving-and-Inference-Optimization.md).

## The pieces involved

```mermaid
flowchart LR
    T["Text"] --> K["Tokens"] --> E["Vectors"] --> L["Transformer layers"] --> P["Probabilities for next token"] --> S["Sample"]
    S -->|append and repeat| E
```

| Term | Meaning |
|---|---|
| Token | A word or part of a word, as a number |
| Embedding | A list of numbers representing a token |
| Attention | Lets each position weigh other positions |
| Parameters | The learned numbers in the model |
| Context window | Maximum tokens seen at once, input plus output |

### Attention, at a high level

For each token, the model asks which earlier tokens are relevant and mixes in their information. Many such **heads** and layers build up meaning. In the basic form, work grows with the square of the length.

## Training and using

- **Pretraining:** predict the next token over huge amounts of text.
- **Instruction tuning and feedback:** make it follow requests.
- **Inference:** use the fixed model. It does not learn from your prompt afterwards.

## Sampling

| Setting | Effect |
|---|---|
| Temperature | Higher flattens probabilities: more variety |
| Top-k | Choose only among the k most likely |
| Top-p | Choose from the smallest set reaching probability p |

Temperature near zero is close to always taking the top choice, though results may still differ slightly on real systems.

## Limits to remember

It can produce fluent, false statements (**hallucination**), has a training cut-off, may be weak at exact arithmetic without tools and cannot reliably tell instructions from data, which enables prompt injection.

## Hands-on lab

Goal: build a tiny next-token model and change the sampling.

You need Python 3. A word pair model is vastly simpler than a transformer, but the generation loop is the same idea.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > tiny.py <<'EOF'
import math, random
from collections import Counter, defaultdict

text = ("the server is down . the server is slow . the server is up . "
        "the server is down . the database is slow . the server is down .")
words = text.split()
model = defaultdict(Counter)
for a, b in zip(words, words[1:]):
    model[a][b] += 1

def probabilities(word, temperature):
    scores = {w: math.log(c) / temperature for w, c in model[word].items()}
    total = sum(math.exp(s) for s in scores.values())
    return {w: math.exp(s) / total for w, s in scores.items()}

for t in (0.2, 1.0, 3.0):
    p = probabilities("is", t)
    print(f"temperature {t}: " + ", ".join(f"{w} {v:.0%}" for w, v in sorted(p.items(), key=lambda x: -x[1])))

random.seed(4)
for t in (0.2, 3.0):
    out = ["the"]
    for _ in range(12):
        p = probabilities(out[-1], t)
        out.append(random.choices(list(p), weights=list(p.values()))[0])
    print(f"t={t}:", " ".join(out))
EOF
python3 tiny.py
```

Expected: at low temperature "down" dominates strongly; at high temperature the three choices move closer together and the generated text varies more.

### Break it

- Add top-k sampling with k equal to 2.
- Use two previous words as the context and see text improve and data run short.
- Ask it to continue a word it never saw.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Troubleshooting

| Symptom | Likely cause | Try |
|---|---|---|
| Answers vary | Sampling | Lower temperature |
| Cut off mid sentence | Output token limit | Raise the limit |
| Early instructions ignored | Context too long | Trim or summarise |
| Confident wrong facts | No source | Supply documents and check |

## Production notes

- Count tokens before sending.
- Pin model versions and test before upgrading.
- Treat output as untrusted input.
- Keep a human check where mistakes are costly.

## Interview questions

### Basic

1. What is a token?
2. What is a context window?

### Intermediate

3. What does attention do?
4. What does temperature change?

### Senior and staff

5. Why do models hallucinate and how do you reduce harm?
6. Why is long context expensive?

### Scenario

7. The same prompt worked last month and fails now. Why?

## Answer outlines

### 1. Token

The unit of text the model processes.

### 2. Window

How much the model can consider at once.

### 3. Attention

Weighs earlier information when producing each representation.

### 4. Temperature

How spread out the choice probabilities are.

### 5. Hallucination

It generates likely text, not verified facts. Ground with sources, ask for citations, validate and evaluate.

### 6. Cost

More computation and more memory for each active request.

### 7. Change

Model version, system prompt, retrieval content, sampling settings or truncation. Compare logged inputs.

## Quick recall

- Predict, sample, repeat.
- Tokens, not words.
- Window limits memory.
- Temperature spreads choices.
- Fluent is not true.

Review these after 1, 3, 7, 21 and 60 days:

1. Steps from text to next token?
2. What is an embedding?
3. Top-k or top-p?
4. What does inference not do?
5. Why check outputs?

## Wrapping up and further reading

Keep the loop in mind. Most behaviour you will debug follows from it.

Further reading:

- [Attention Is All You Need](https://arxiv.org/abs/1706.03762)
- [The Illustrated Transformer](https://jalammar.github.io/illustrated-transformer/)
- [Andrej Karpathy: micrograd and neural network lectures](https://karpathy.ai/zero-to-hero.html)
