---
title: "Behavioral interviews: leading without authority"
date: 2026-12-29
tags: behavioral, interview, career, leadership, influence
---

You see that every team handles secrets differently, and one leak is only a matter of time. Nobody reports to you, everyone is busy and no manager has asked. How do you get it changed, and how do you tell that story in an interview?

The short answer is that influence comes from making a problem visible, understanding what others care about, lowering the cost of saying yes and doing enough of the work yourself that people trust you. The interview story should show those moves, not a title.

## Why it matters

Senior and staff engineering is mostly influence. Interviewers probe whether you can move people who do not have to listen.

This builds on [the STAR method](STAR-Method-and-Building-a-Story-Bank.md), [conflict](Conflict-and-Disagreement.md) and [ownership](Ownership-and-Delivering-Results.md).

## What the interviewer is assessing

| Question behind the question | Evidence they look for |
|---|---|
| Can you see beyond your task? | A problem that others accepted was real |
| Do you understand others? | You addressed their goals and costs |
| Do you use evidence? | Data, examples, a prototype |
| Do you make adoption easy? | Tools, defaults, migration help |
| Can you keep it going? | Follow-through after the first yes |
| Do you share credit? | Others named, the result belongs to the group |

## What influence is made of

```mermaid
flowchart TD
    A["Make the problem visible"] --> B["Listen: what would make this hard for them?"]
    B --> C["Propose, and change the proposal"]
    C --> D["Prove it with one willing team"]
    D --> E["Make the good path the easy path"]
    E --> F["Get a decision where one is needed"]
    F --> G["Hand it over so it lasts"]
```

| Move | Example |
|---|---|
| Show the cost in their terms | Hours lost, incidents, audit findings |
| Find an early ally | A team that already feels the pain |
| Write it down | A short proposal with options and trade-offs |
| Do the hard part | The migration script, the first pull request |
| Ask for a small commitment | A two week trial |
| Use authority honestly | Take a clear question to whoever can decide |

Pressure, going around people and taking credit may get one result and lose the next.

## Amazon principles and common themes

Paraphrased from Amazon's public Leadership Principles:

| Principle | The idea | What your story might show |
|---|---|---|
| Ownership | Act beyond your own team | You took up a shared problem |
| Earn Trust | Listen and be candid | You changed your proposal after objections |
| Invent and Simplify | Find simpler ways | You made adoption easy |
| Deliver Results | Finish despite obstacles | It was adopted and used |
| Think Big | Offer a direction | You looked past the immediate fix |

Other companies may call this leadership, influence or cross-functional collaboration.

## Structuring the answer

```text
Title:

Situation: the problem, who it affected and why nobody owned it
Task: what I decided to do, without authority to require it
Action
  - How I showed the problem:
  - Who I spoke to and what they cared about:
  - The objection that mattered and how I changed:
  - What I built or did myself:
  - How it got decided and adopted:
  - How I handed it on:
Result: adoption and effect, with numbers
Lesson:
```

## Worked example

This story is fictional. It was invented to show the shape of an answer. Do not reuse it.

Question: "Tell me about a time you influenced people who did not report to you."

Situation: "Five teams each wrote their own deployment scripts. Rollbacks were different everywhere, and during one incident the on-call engineer could not roll back another team's service."

Task: "I was on one of the five teams. Nobody had asked me to fix it."

Action: "I timed rollbacks for each service and wrote one page showing they ranged from two minutes to forty. I asked each team lead what worried them about a shared way. Two feared losing features their scripts had, and one had no time before a launch. So I dropped my first plan, a full rewrite, and proposed only a common interface: each service keeps its own script but offers the same rollback command. I built it for my service and for one team that had just had the incident. I wrote the adapter for two more teams myself. The team with the launch joined afterwards, at a date they chose. When leads disagreed about naming, I asked the platform manager to decide and said which option I preferred and why."

Result: "Four of five teams used it within a quarter, and the longest rollback went from forty minutes to under five. The fifth service was being retired. The platform team now owns the interface."

Why it works: evidence, other people's concerns, a smaller proposal, real work, an honest escalation, a result and a new owner.

Likely follow-ups: What if a team had refused? What would you do differently? Who else deserves credit?

## Weak and strong answers

Question: "Tell me about leading an initiative." Both fictional.

Weak:

"I told the other teams we should all use my tool. It was clearly better. Eventually my manager made them."

Problems: no listening, no evidence, authority did the work.

Strong:

"I noticed three teams fixing the same certificate expiry by hand. I counted the incidents, showed a small tool to the team that had the most, and changed it to fit their process. After a month they recommended it to the others themselves. I wrote the guide and ran two working sessions. When one team declined, I asked why, and learned their certificates came from a different source, so I documented that it did not apply."

## Common mistakes

### Being right and stopping there

A good idea that nobody adopts has no effect.

### Skipping the resistance

The interviewer wants to hear the hard part.

### "My manager told them"

That is authority, not influence, unless you say how you earned the support.

### All "we", no "I"

Make your own actions clear while crediting others.

### No ending

Say whether it was used and who owns it now.

## Choosing your story

Keep private notes outside this repository.

- When did I change how another team worked?
- When did I start something nobody had asked for?
- When did I persuade a more senior person?
- When did a proposal of mine fail to gain support, and why?
- When did I help someone else lead?

| Test | A yes means |
|---|---|
| Could they have said no? | It was influence |
| Did someone resist? | There is something to show |
| Did I change my approach? | I listened |
| Can I measure adoption? | There is a result |

## Practice

### Step 1: map the people

For one story, list those involved, what each wanted and what each feared.

### Step 2: draft and record

About two to three minutes.

### Step 3: score

One point each: clear problem, evidence, others' goals named, an objection, a change you made, your own work, a result with numbers, credit shared.

### Break it

Find at least four problems in this fictional answer:

"Nobody else cared about code quality, so I added strict checks to the shared pipeline one evening. People complained but got used to it. Quality improved."

## Troubleshooting

| Problem in the interview | Likely cause | What to do |
|---|---|---|
| "So you just asked nicely?" | No method shown | Show the evidence and work |
| "What was the pushback?" | Skipped resistance | Name the strongest objection |
| "What was your role?" | Too much "we" | List your actions |
| Story too small | One person persuaded once | Choose wider adoption |
| Story too long | Every meeting retold | Keep three moves |

## What senior and staff answers add

| Aspect | Senior story | Staff or principal story |
|---|---|---|
| Scope | A few teams | An organisation |
| Horizon | A project | A direction over a year or more |
| Method | Persuasion and prototypes | Strategy documents, sponsors, standards |
| Others | Allies | People you grew to lead parts of it |
| Result | Adoption | The problem stays solved without you |

Expectations vary between companies.

## Interview questions

### Core

1. Tell me about influencing someone without authority.
2. Describe an initiative you started.
3. How have you handled a team that did not want your change?

### Deeper

4. Tell me about persuading someone senior.
5. When did your proposal fail to gain support?
6. How did you get a migration finished?

### Senior and staff

7. How have you set technical direction across teams?
8. How do you decide which problems are worth your influence?

### Live

9. "You believe every team should adopt a new practice. You have no authority. What do you do in the first month?"

## Answer outlines

### 1 to 3. Your stories

Problem, evidence, people, objection, adaptation, own work, decision, result, handover.

### 4. Senior person

Their priorities, concise evidence, options with a recommendation, and acceptance of the answer.

### 5. Failure

What you misread, what you learned and whether you returned to it.

### 6. Migration

Make the new way easier, automate the move, track progress openly, help the last teams and set an end date with a decision owner.

### 7. Direction

Gather pain from many teams, write principles and trade-offs, seek review, get a sponsor, prove one step and revisit.

### 8. Worth it

Size of effect, who feels it, cost of waiting, chance of success and whether someone better placed should lead.

### 9. First month

Talk to teams before proposing, measure the problem, find the team with most pain, write a short proposal with what you do not know, run one trial and agree how to judge it.

## Quick recall

- Problem in their terms.
- Listen before proposing.
- Shrink the first step.
- Do the hard part.
- Escalate openly.
- Share credit and hand over.
- Never invent.

Review these after 1, 3, 7, 21 and 60 days:

1. Name four influence moves.
2. What objection did you face in your story?
3. How did you change your proposal?
4. Who owns the result now?
5. Tell it in two minutes.

## Wrapping up and further reading

People adopt what solves their problem at a cost they can bear. Show that you found both. Pick one story and write what each person feared.

Further reading:

- [Amazon: Leadership Principles](https://www.amazon.jobs/content/en/our-workplace/leadership-principles)
- [StaffEng: stories and guides about staff engineering](https://staffeng.com/)
- [MIT Career Advising: the STAR method](https://capd.mit.edu/resources/the-star-method-for-behavioral-interviews/)
