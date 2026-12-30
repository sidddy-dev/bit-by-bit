---
title: "Behavioral interviews: incidents under pressure"
date: 2026-12-29
tags: behavioral, interview, career, incidents, sre
---

"Tell me about the worst outage you handled." It is tempting to tell a thriller where you alone found the bug at 3 a.m. An interviewer who has run incidents is listening for something else.

The short answer: show that you **reduced harm first**, worked from evidence, told people what was happening, asked for help in time and then made the same failure less likely. Calm and method matter more than heroics.

## Why it matters

For infrastructure and reliability roles this is close to certain to be asked. It shows how you behave when information is missing and people are waiting.

This builds on [the STAR method](STAR-Method-and-Building-a-Story-Bank.md), [failure and learning](Failure-and-Learning.md) and [ambiguity](Dealing-With-Ambiguity.md).

## What the interviewer is assessing

| Question behind the question | Evidence they look for |
|---|---|
| Do you put users first? | Mitigated before finding the root cause |
| Do you think clearly? | Hypotheses tested, not random changes |
| Do you communicate? | Regular updates with what is known and unknown |
| Do you know your limits? | Escalated early |
| Do you learn without blame? | Causes in systems, actions completed |

## How an incident is run

```mermaid
flowchart LR
    A["Detect"] --> B["Assess impact"]
    B --> C["Organise roles"]
    C --> D["Mitigate"]
    D --> E["Confirm recovery"]
    E --> F["Find causes"]
    F --> G["Fix and follow up"]
```

| Role | Job |
|---|---|
| Incident commander | Coordinates and decides, does not get lost in details |
| Operations lead | Makes the changes |
| Communications lead | Updates users and leaders |

In a small incident one person holds several roles. Say which you held.

**Mitigation** means stopping the harm: roll back, switch off a feature, move traffic, add capacity. You do not need to understand the cause to do most of these.

### A useful update

```text
Impact:   about 20% of checkout requests failing since 14:05
Known:    began after the 14:00 release
Unknown:  whether the database change is involved
Doing:    rolling back now
Next:     update at 14:30
```

## Amazon principles and common themes

Paraphrased from Amazon's public Leadership Principles:

| Principle | The idea | What your story might show |
|---|---|---|
| Ownership | It is your problem until handed over | You stayed with it through follow-up |
| Bias for Action | Act on reversible steps | You rolled back without full certainty |
| Dive Deep | Know the details | You used metrics and logs to narrow it |
| Earn Trust | Be honest | You said what you did not know |

## Structuring the answer

```text
Title:

Situation: what broke, who was affected, how you found out
Task: your role
Action
  - How I judged severity:
  - What I did to reduce harm, and the risk of it:
  - How I narrowed the cause:
  - Who I called and what I told them:
  - A decision I was unsure about:
Result: time to mitigate, impact, what changed
Lesson:
```

Spend about half your time on actions. Do not narrate every command.

## Worked example

This story is fictional. It was invented to show the shape of an answer. Do not reuse it.

Question: "Tell me about a time you handled a critical production issue."

Situation: "One afternoon our login error rate went from near zero to about 30%. I was on call."

Task: "I acted as incident commander until a second engineer joined."

Action: "I confirmed it from the user side, opened an incident channel and posted the impact. A release had gone out ten minutes earlier, so I rolled it back without waiting to understand it. Errors fell but did not stop. I said so plainly, and paged the database owner, because the release included a schema change that a rollback would not undo. While she checked, I asked a teammate to take over updates every fifteen minutes. She found that a new index build was slowing logins. We discussed cancelling it: it was safe to restart later, so we cancelled it."

Result: "Errors stopped 26 minutes after the alert. In the review I wrote up that our rollback did not cover database changes, and that nobody had seen the index run time on production sized data. We added a check for long migrations and made schema changes a separate step from releases. Both were done within a month."

Why it works: impact, a reversible action, honesty when it did not work, escalation, a shared resolution and completed follow-up.

Likely follow-ups: What would you have done if rollback was impossible? How did you decide to page? What did you personally get wrong?

## Weak and strong answers

Question: "Tell me about an outage." Both fictional.

Weak:

"The site was down and nobody knew why. I stayed up all night and finally found a config typo that a junior had made."

Problems: no impact, no method, no help, blame and no prevention.

Strong:

"A config change broke routing for one region. I compared healthy and failing regions, saw the difference in configuration and reverted it in eight minutes. The typo was easy to make and nothing checked it, so I added validation to the pipeline and a staged rollout."

## If you caused it

Say so simply, then show what you did. Interviewers trust a candidate who can describe their own mistake and the system change that followed. A review is **blameless** about people and very specific about events.

## Common mistakes

### Root cause before mitigation

Users are still affected while you investigate.

### The lone hero

Show how you used others.

### Vague actions

"We debugged it" says nothing.

### Blaming a person or team

Describe the gap that allowed the error.

### Ending at recovery

The follow-up is where senior candidates stand out.

### Sharing confidential detail

Remove customer names, internal system names and figures you may not share.

## Choosing your story

Keep private notes outside this repository.

- When did I mitigate before understanding?
- When did I escalate, or wish I had sooner?
- When did my first hypothesis fail?
- What did I change afterwards, and is it still working?

## Practice

### Step 1: write the timeline

Detection, assessment, mitigation and recovery, with rough times.

### Step 2: record

Two to three minutes.

### Step 3: score

One point each: impact, your role, early mitigation, evidence, communication, escalation, result with time, completed prevention.

### Break it

Find at least four problems:

"An alert fired. I restarted some servers and it went away, so I closed it. It happened again the next week but someone else handled it."

## Troubleshooting

| Problem in the interview | Likely cause | What to do |
|---|---|---|
| "Why did you do that?" | Actions without reasoning | State the hypothesis |
| "Who else was involved?" | Hero framing | Name roles |
| "Could it happen again?" | No follow-up | Give the change and its status |
| Lost in technical detail | Too long on diagnosis | Three decisions only |

## What senior and staff answers add

| Aspect | Senior story | Staff or principal story |
|---|---|---|
| Role | Leads the response | Coordinates several teams |
| Follow-up | Fixes the cause | Fixes a class of failures |
| Process | Uses the runbook | Improves how incidents are run |
| Others | Helps a junior | Grows other incident commanders |

Expectations vary between companies.

## Interview questions

### Core

1. Tell me about a serious incident you handled.
2. Tell me about a mistake you made in production.

### Deeper

3. How do you decide between rolling back and fixing forward?
4. When do you escalate?

### Senior and staff

5. How have you reduced repeat incidents?
6. How would you improve a noisy on-call rotation?

### Live

7. "It is 2 a.m., errors are rising and you do not know the system. What do you do?"

## Answer outlines

### 1 and 2. Your stories

Impact, role, mitigation, evidence, communication, outcome and prevention.

### 3. Back or forward

Prefer the fastest safe, reversible option. Fix forward when rollback would lose data or is impossible.

### 4. Escalate

When impact is high, time is passing without progress or the knowledge is elsewhere. Early is cheap.

### 5. Repeats

Track causes across reviews, fix shared weaknesses and follow actions to completion.

### 6. Noisy rotation

Measure pages, delete or fix unactionable ones, alert on user impact and give time for fixes.

### 7. Unknown system

Acknowledge, assess impact, find the runbook and recent changes, page someone who knows it, take only reversible steps and keep notes.

## Quick recall

- Mitigate first.
- One person coordinates.
- Say what you do not know.
- Escalate early.
- Finish the follow-up.

Review these after 1, 3, 7, 21 and 60 days:

1. Three ways to mitigate?
2. What goes in an update?
3. What does blameless mean?
4. Tell your incident in two minutes.
5. What did you change afterwards?

## Wrapping up and further reading

Write your incident stories soon after they happen, while you remember the times and the wrong turns.

Further reading:

- [Google SRE book: managing incidents](https://sre.google/sre-book/managing-incidents/)
- [Google SRE book: postmortem culture](https://sre.google/sre-book/postmortem-culture/)
- [PagerDuty incident response guide](https://response.pagerduty.com/)
