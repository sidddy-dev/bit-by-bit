---
title: "MAANG interview loops and levels"
date: 2026-12-29
tags: interview, career, preparation
---

You have studied for months and the recruiter says, "there will be five rounds." Which topics matter for each, and what level are you being assessed for?

The short answer: most loops combine **coding**, **system design**, **role-specific depth** and **behavioural** rounds. The level changes what a good answer looks like. Formats differ by company and team and they change, so **ask your recruiter**.

## Why it matters

Preparing evenly for everything wastes time. Knowing the rounds lets you aim.

This ties together [the coding approach](../../Software%20Engineering/Algorithms/Complexity-Analysis-and-the-Coding-Interview-Approach.md), [system design approach](../../Software%20Engineering/System%20Design/How-to-Approach-a-System-Design-Interview.md), [troubleshooting](Troubleshooting-Interview-Playbook.md) and [the STAR method](../Behavioral/STAR-Method-and-Building-a-Story-Bank.md).

## The usual shape

```mermaid
flowchart LR
    R["Recruiter screen"] --> T["Technical screen"] --> L["Loop: several rounds"] --> D["Decision and level"] --> O["Offer"]
```

| Round | Assesses | Prepare with |
|---|---|---|
| Coding | Problem solving, clean code, testing | Coding track, aloud and timed |
| Scripting and operations coding | Parsing, automation, reliability | Log parsing, retries, concurrency |
| Linux and networking | Depth below the tools | Linux and networking tracks |
| Troubleshooting | Method under uncertainty | Practice scenarios |
| System design | Trade-offs, scale, failure | Design track |
| Behavioural | Ownership, collaboration, judgement | Story bank |

Which rounds you get depends on the role: software engineer, site reliability, production engineer, DevOps or platform, or cloud support. Titles that sound alike can be assessed very differently.

## Company themes

These are broad, commonly reported patterns, not rules:

- **Amazon:** Leadership Principles are assessed throughout, so bring many stories.
- **Google:** coding and design with emphasis on reasoning; reliability roles add systems and troubleshooting depth.
- **Meta:** production engineering roles probe coding and systems together.
- **Microsoft:** varies considerably by team.
- **Apple and Netflix:** often team specific; ask what the team values.

## Levels

| Stage | Expected |
|---|---|
| Early career | Solve well defined problems, learn fast |
| Mid level | Deliver features independently |
| Senior | Own ambiguous problems and trade-offs across a team |
| Staff and above | Set direction across teams and multiply others |

Level codes differ between companies and are not equivalent one to one. Ask which level you are being considered for and what distinguishes it from the next.

### Questions for the recruiter

- What are the rounds and how long is each?
- Which language and editor will I use? Can code run?
- Is there a design or troubleshooting round, and on what kind of system?
- Which level is this?
- How long is the process, and what is the waiting period after a rejection?

## Hands-on lab

Goal: turn your readiness into a study order.

You need Python 3. Edit the numbers to be honest about yourself.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > plan.py <<'EOF'
# area: (weight in your target loop 1-5, your confidence 1-5)
areas = {
    "coding": (5, 2),
    "system design": (4, 2),
    "linux and networking": (4, 4),
    "troubleshooting": (4, 3),
    "behavioural": (3, 2),
    "cloud and kubernetes": (3, 4),
}
ranked = sorted(areas.items(), key=lambda kv: -(kv[1][0] * (6 - kv[1][1])))
hours = 12
total = sum(w * (6 - c) for w, c in areas.values())
for name, (weight, confidence) in ranked:
    priority = weight * (6 - confidence)
    print(f"{name:22} priority {priority:2}  about {hours * priority / total:4.1f} h a week")
EOF
python3 plan.py
```

Expected: with these example numbers coding comes first, followed by system design. The hours are a starting point, not a formula; keep some time for revision.

### Break it

- Change the weights to match a specific job description.
- Score yourself after a mock interview, not before, and compare.
- Add revision of finished topics as its own line.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## A study rhythm

- Weeks of coverage, then weeks of mixed practice.
- Revisit notes after 1, 3, 7, 21 and 60 days.
- Do **mock interviews**, aloud and timed.
- Sleep before the loop; do not learn new topics the night before.

## Common mistakes

### Only reading

Interviews test speaking and writing, so practise both.

### Ignoring behavioural rounds

A weak one can decide the level or the offer.

### Trusting old reports

Formats change. Confirm with the recruiter.

## Interview questions

Questions you should be able to answer about your own preparation:

1. Which level are you targeting, and what shows you are there?
2. Which round worries you most, and what is your plan?
3. What are your three strongest stories?
4. Which system have you designed end to end?

## Quick recall

- Ask the recruiter.
- Weight by round.
- Level changes the bar.
- Mock aloud.
- Revise on a schedule.

## Wrapping up and further reading

Prepare for the loop you will actually have. Ten minutes with the recruiter can save weeks.

Further reading:

- [Google: how we hire](https://www.google.com/about/careers/applications/how-we-hire/)
- [Meta: software engineer interview preparation](https://www.metacareers.com/swe-prep-onsite/)
- [Microsoft: hiring tips](https://careers.microsoft.com/v2/global/en/hiring-tips)
- [Amazon: Leadership Principles](https://www.amazon.jobs/content/en/our-workplace/leadership-principles)
