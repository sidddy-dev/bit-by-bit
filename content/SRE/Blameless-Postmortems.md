---
title: "Blameless postmortems"
date: 2026-12-29
tags: sre, postmortem, reliability, interview
---

A review ends with "root cause: human error. Action: be more careful." Three months later the same thing happens to someone else. What went wrong with the review?

The short answer: a **blameless postmortem** assumes people acted sensibly with what they knew, asks what in the **system** made the mistake easy and the damage large, and produces **owned, dated actions** that get finished.

## Why it matters

Learning from failure is central to reliability work. Interviewers ask how you run a review and how you make actions happen.

This builds on [incident response](Incident-Response.md).

## The pieces involved

```mermaid
flowchart LR
    T["Timeline of facts"] --> F["Contributing factors"]
    F --> A["Actions with owners"]
    A --> R["Review and share"]
    R --> C["Track to completion"]
```

| Section | Content |
|---|---|
| Summary | What happened, in a few lines |
| Impact | Users, duration, numbers |
| Timeline | Facts with times |
| Contributing factors | Conditions that allowed it |
| What went well, what was luck | Both matter |
| Actions | Owner, date, priority |

Decide in advance what triggers a review, such as user impact above a level, data loss or a near miss.

## Finding causes

Complex failures have **several** contributing factors, so avoid stopping at one. Ask "how" rather than "who" or "why did you":

- How did the change get to production?
- How could we have noticed sooner?
- How did the damage spread?
- What made recovery slow?

"Five whys" is a useful start but follows a single chain. Watch for **hindsight bias**: what is obvious now was not obvious then.

## Good actions

| Weak | Strong |
|---|---|
| Be more careful | Pipeline rejects configuration that fails validation |
| Improve monitoring | Alert on checkout failures, tested by date |
| Add documentation | Runbook step linked from the alert, owner named |

Stronger actions remove the hazard or make it impossible; weaker ones rely on memory. Cover **prevention, detection, mitigation and recovery**. A few finished actions beat a long ignored list.

## Hands-on lab

Goal: lint a postmortem for missing parts and blame.

You need Python 3.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > review.md <<'EOF'
# Checkout outage

## Summary
Ravi carelessly deployed a bad config.

## Timeline
14:00 deploy. 14:09 alert. 14:41 rollback.

## Actions
- Be more careful.
- Add config validation to the pipeline (owner: platform, due: 2027-01-15)
EOF
cat > lint.py <<'EOF'
import re, sys

text = open(sys.argv[1]).read()
for section in ("Summary", "Impact", "Timeline", "Contributing factors", "Actions"):
    if f"## {section}" not in text:
        print("missing section:", section)
for word in ("careless", "should have", "human error", "negligent", "obviously"):
    if word in text.lower():
        print("blame or hindsight language:", word)
for line in text.split("## Actions")[-1].splitlines():
    if line.startswith("- ") and not re.search(r"owner: .+due: \d{4}-\d{2}-\d{2}", line):
        print("action without owner and date:", line[2:])
EOF
python3 lint.py review.md
```

Expected: two missing sections, one blame word and one action without an owner or date.

A script cannot judge a review. It only catches the obvious, so read it as a person too.

### Break it

- Rewrite the summary without naming anyone and rerun.
- Add three contributing factors for why a bad configuration reached users.
- Turn "Be more careful" into an action that removes the hazard.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Troubleshooting

| Problem | Likely cause | Fix |
|---|---|---|
| People stay silent | Fear of blame | Leaders model openness |
| Same incidents repeat | Actions not done | Track like product work |
| Reviews feel like paperwork | No one reads them | Share and discuss lessons |
| One "root cause" | Stopped early | Ask what else had to be true |

## Production notes

- Write it soon, while memory is fresh.
- Share widely, removing sensitive data.
- Review open actions regularly.
- Look for patterns across many reviews.

## Interview questions

### Basic

1. What does blameless mean?
2. What goes into a postmortem?

### Intermediate

3. Why is "human error" a poor conclusion?
4. What makes a good action?

### Senior and staff

5. How do you get actions finished?
6. How do you learn across many incidents?

### Scenario

7. A manager wants to know who caused the outage. What do you say?

## Answer outlines

### 1. Blameless

Examining decisions in context to fix systems, not punish people.

### 2. Contents

Summary, impact, timeline, factors, lessons and actions.

### 3. Human error

It explains nothing about why the error was possible or harmful.

### 4. Actions

Specific, owned, dated, verifiable and aimed at the system.

### 5. Finishing

Track in the normal backlog, set priority by risk, report overdue items and tie them to the error budget.

### 6. Patterns

Tag causes, review trends and invest in shared weaknesses.

### 7. Manager

Explain that naming a person will reduce reporting, and show the system gaps and the fixes, which is what prevents recurrence.

## Quick recall

- Systems, not people.
- Several factors.
- "How", not "who".
- Owner and date.
- Finish the actions.

Review these after 1, 3, 7, 21 and 60 days:

1. The main sections?
2. What is hindsight bias?
3. Four areas actions should cover?
4. Weak against strong action?
5. How do you track them?

## Wrapping up and further reading

The value of a postmortem is in what changes afterwards. Judge it by that.

Further reading:

- [Google SRE book: postmortem culture](https://sre.google/sre-book/postmortem-culture/)
- [Google SRE workbook: postmortem culture](https://sre.google/workbook/postmortem-culture/)
- [Etsy's Debriefing Facilitation Guide](https://github.com/etsy/DebriefingFacilitationGuide)
