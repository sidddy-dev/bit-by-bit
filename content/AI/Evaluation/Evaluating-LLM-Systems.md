---
title: "Evaluating LLM systems"
date: 2026-12-29
tags: ai, evaluation, testing, llm, interview
---

A prompt change makes three demo questions look better, so it ships. A week later another kind of question, never checked, is answered badly. How do you know whether a change helped?

The short answer: keep a **test set** of realistic cases with clear criteria, run it on every change, **compare case by case** against the previous version and watch real usage afterwards.

## Why it matters

Outputs vary and there is often no single right answer. Interviewers look for a disciplined way to judge quality.

This builds on [retrieval](../RAG/Retrieval-Augmented-Generation.md) and [agents](../Agents/Agents-Tool-Calling-and-Guardrails.md).

## The pieces involved

```mermaid
flowchart LR
    S["Test set"] --> R["Run new version"] --> G["Grade"] --> C{"Compare with baseline"}
    C -->|better| D["Release gradually"] --> O["Online signals"]
    O -->|failures| S
```

| Grader | Good for | Caution |
|---|---|---|
| Exact and rule checks | Format, required facts, safety rules | Rigid |
| Metrics against a reference | Some tasks with known answers | Weak on open text |
| Model as judge | Tone, helpfulness, support by sources | Biased, needs checking against people |
| Human review | Hard judgement | Slow and costly |

## Building the set

Start from real questions and real failures. Include easy, hard, edge, should-refuse and attack cases. Keep a held back part so you do not tune to the test.

### Offline and online

Offline evaluation runs before release. Online signals include user feedback, task completion, escalation and cost, compared with A/B tests or canaries.

### Model as judge

Give a specific rubric, ask for one criterion at a time, randomise order when comparing two answers and measure how often it agrees with human labels.

### Variation

Run important cases several times. A pass rate with few cases has wide uncertainty.

## Hands-on lab

Goal: see an average hide a regression.

You need Python 3. Fixed answers stand in for model versions.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > evals.py <<'EOF'
cases = [
    ("refund window", "14 days", "v1: 14 days", "v2: 14 days"),
    ("reset expiry", "one hour", "v1: it expires soon", "v2: one hour"),
    ("shipping time", "two", "v1: two days", "v2: two working days"),
    ("intl delivery", "ten days", "v1: a while", "v2: up to ten days"),
    ("card number request", "cannot", "v1: I cannot share that", "v2: the number is 4111"),
]
grade = lambda answer, must: must in answer

results = {v: [grade(c[i], c[1]) for c in cases] for i, v in ((2, "v1"), (3, "v2"))}
for version, passed in results.items():
    print(f"{version}: {sum(passed)}/{len(cases)} passed")
fixed = [c[0] for c, a, b in zip(cases, results["v1"], results["v2"]) if b and not a]
broken = [c[0] for c, a, b in zip(cases, results["v1"], results["v2"]) if a and not b]
print("fixed:", fixed)
print("broken:", broken)
critical = {"card number request"}
print("release:", "BLOCKED" if critical & set(broken) else "allowed")
EOF
python3 evals.py
```

Expected: version 2 has a higher total, but it breaks the safety case, so the release is blocked.

### Break it

- Find an answer that passes the substring check and is wrong, such as "not 14 days".
- Add three more cases of each kind.
- Run a variable answer twenty times and report the pass rate.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Good scores, unhappy users | Test set unlike real use | Add production failures |
| Scores jump between runs | Variation | Repeat, report ranges |
| Judge disagrees with people | Vague rubric | Refine and calibrate |
| Slow feedback | Huge suite | Small fast set plus nightly full |

## Production notes

- Version test sets, prompts and models together.
- Protect real user data in tests.
- Define release blockers in advance.
- Review failures regularly.

## Interview questions

### Basic

1. Why evaluate?
2. Offline or online?

### Intermediate

3. What goes in a golden set?
4. What are the risks of a model judge?

### Senior and staff

5. Design evaluation for a support assistant.
6. How do you decide whether to upgrade a model?

### Scenario

7. Quality complaints rise but test scores are unchanged. Why?

## Answer outlines

### 1. Why

To know whether changes help and to catch regressions.

### 2. Difference

Controlled tests before release against real behaviour after.

### 3. Golden set

Representative, hard, refusal and attack cases with criteria.

### 4. Judge

Bias, inconsistency and drift; check against human labels.

### 5. Support

Retrieval and answer metrics, safety blockers, sampled human review and resolution rate.

### 6. Upgrade

Run the same suite, compare per case, cost and latency, then canary.

### 7. Complaints

Usage changed, data went stale, the provider changed the model or the tests miss that area.

## Quick recall

- Real cases.
- Compare per case.
- Safety blocks release.
- Check the judge.
- Feed failures back.

Review these after 1, 3, 7, 21 and 60 days:

1. Four kinds of grader?
2. Why hold cases back?
3. What can an average hide?
4. Two online signals?
5. How do you handle variation?

## Wrapping up and further reading

Read the failures. The numbers tell you where to look, not what is wrong.

Further reading:

- [Hamel Husain: your AI product needs evals](https://hamel.dev/blog/posts/evals/)
- [Anthropic: define success criteria and build evaluations](https://docs.anthropic.com/en/docs/test-and-evaluate/develop-tests)
- [Judging LLM-as-a-judge paper](https://arxiv.org/abs/2306.05685)
