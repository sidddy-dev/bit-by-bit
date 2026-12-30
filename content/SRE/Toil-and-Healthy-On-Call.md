---
title: "Toil and healthy on-call"
date: 2026-12-29
tags: sre, toil, on-call, automation, interview
---

A team spends its week restarting a stuck job, granting access by hand and clearing disk space. Nobody has time to fix any of it, so the list grows. How do you get out?

The short answer: **measure** the repetitive work, **remove its causes** before automating it, protect time for engineering and keep on-call load low enough that people can learn from each page.

## Why it matters

Reliability interviews ask how you decide what to automate and how you keep a rotation sustainable.

This builds on [alerting](../Observability/Alerting/Alerting-That-People-Trust.md) and [postmortems](Blameless-Postmortems.md).

## The pieces involved

**Toil** is work that is manual, repetitive, automatable, reactive, of no lasting value and grows with the size of the service. Not all unpleasant work is toil, and some manual work is worth doing once.

```mermaid
flowchart LR
    M["Measure"] --> C["Choose by cost and risk"]
    C --> E["Eliminate, simplify, automate"]
    E --> V["Verify the time came back"]
    V --> M
```

Google's SRE practice aims to keep toil below half of each engineer's time. Treat that as a guide and set your own target.

## Choosing what to remove

In order of preference:

1. **Stop doing it:** nobody needs the report.
2. **Fix the cause:** the job should not get stuck.
3. **Self service:** users do it safely themselves.
4. **Automate:** a tool or controller does it.
5. **Document:** a short runbook while waiting.

Count the full cost of automation: building, testing, maintaining and the harm a bug could do at machine speed.

## Healthy on-call

- Enough people that shifts are rare, often six to eight or follow the sun.
- Pages that are few and actionable.
- A primary and a backup, with a clear escalation path.
- A written handover.
- Time off after a bad night, and fair compensation.
- Training and shadowing before the first shift.

Track pages per shift, night pages, time spent and repeats.

## Hands-on lab

Goal: rank tasks by the time they take and when automation pays back.

You need Python 3.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > tickets.csv <<'EOF'
task,times_per_month,minutes_each,hours_to_automate
grant database access,40,15,30
restart stuck job,25,20,16
clean full disk,8,45,6
rotate one certificate,1,60,40
EOF
cat > toil.py <<'EOF'
import csv

rows = []
for r in csv.DictReader(open("tickets.csv")):
    monthly = int(r["times_per_month"]) * int(r["minutes_each"]) / 60
    rows.append((int(r["hours_to_automate"]) / monthly, monthly, r["task"]))
for payback, monthly, task in sorted(rows):
    print(f"{task:24} {monthly:5.1f} h/month  pays back in {payback:5.1f} months")
total = sum(m for _, m, _ in rows)
print(f"total {total:.1f} h/month, {total / (4 * 140):.0%} of a team of four")
EOF
python3 toil.py
```

Expected: disk cleaning pays back first and the certificate takes 40 months. Time saved is not the only reason: a missed certificate rotation can cause an outage, so automate it anyway and say why.

### Break it

- Add a risk column and include it in the ranking.
- Halve the automation estimate for one task and see if the order changes.
- For disk cleaning, describe a fix for the cause, not the cleanup.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Troubleshooting

| Problem | Likely cause | Fix |
|---|---|---|
| Toil keeps rising | No protected time | Reserve capacity each cycle |
| Automation nobody trusts | No tests or visibility | Dry run, logs, gradual rollout |
| Burnout | Too few people, noisy pages | Fix alerts, grow rotation |
| Same ticket returns | Symptom automated | Fix the cause |

## Production notes

- Label toil in the ticket system so it can be counted.
- Give automation an owner.
- Put limits on destructive actions.
- Review on-call health with managers.

## Interview questions

### Basic

1. What is toil?
2. What makes a good on-call rotation?

### Intermediate

3. How do you decide what to automate?
4. When should you not automate?

### Senior and staff

5. A team is 80% toil. What do you do?
6. How do you make the case for reliability work?

### Scenario

7. The same alert wakes someone every night at 3 a.m. What do you do?

## Answer outlines

### 1. Toil

Repetitive operational work that scales with the service and leaves nothing behind.

### 2. Rotation

Enough people, actionable pages, backup, handover, rest and training.

### 3. Deciding

Time, frequency, risk, interruption cost and effort to build and maintain.

### 4. Not

Rare, changing, judgement heavy tasks, or where a mistake would be costly and hard to test.

### 5. Eighty percent

Measure, pick the few biggest causes, get explicit time and support, reduce incoming work, automate and show the trend.

### 6. Case

Express it in hours, incidents and delayed product work, with a plan and measurable target.

### 7. 3 a.m.

Find the scheduled cause, decide whether it needs a person, fix it or move it and change the alert.

## Quick recall

- Measure first.
- Remove before automating.
- Protect engineering time.
- Few, actionable pages.
- Rest matters.

Review these after 1, 3, 7, 21 and 60 days:

1. Features of toil?
2. Order of options?
3. How is payback computed?
4. What can justify slow payback?
5. Three on-call health measures?

## Wrapping up and further reading

The goal is not to do operations faster but to need less of it.

Further reading:

- [Google SRE book: eliminating toil](https://sre.google/sre-book/eliminating-toil/)
- [Google SRE book: being on-call](https://sre.google/sre-book/being-on-call/)
- [Google SRE workbook: on-call](https://sre.google/workbook/on-call/)
