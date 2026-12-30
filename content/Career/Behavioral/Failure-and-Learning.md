---
title: "Behavioral interviews: failure and learning"
date: 2026-12-29
tags: behavioral, interview, career, learning
---

"Tell me about a time you failed." It is tempting to offer a failure that is secretly a success, such as caring too much about quality. Interviewers have heard it. What do they want instead?

The short answer is a real mistake of yours, with a real cost, told calmly: what you decided, why it seemed reasonable then, what you did when it went wrong and what has changed since, with some evidence that the change holds.

## Why it matters

This question appears in most behavioral loops. It tests honesty, judgement and whether you improve. For operations roles, it is also a test of how you behave in a postmortem.

This builds on [the STAR method](STAR-Method-and-Building-a-Story-Bank.md) and [ownership](Ownership-and-Delivering-Results.md).

## What the interviewer is assessing

| Question behind the question | Evidence they look for |
|---|---|
| Are you honest? | A real failure with a real effect |
| Do you own it? | "I decided", not "it happened" |
| Do you react well? | You limited harm and told people early |
| Do you understand why? | A cause deeper than "I should have been careful" |
| Did anything change? | A habit, check or system that now exists |
| Can you take risks? | You do not hide or fear every mistake |

## Choosing the failure

| Good choice | Poor choice |
|---|---|
| A judgement that turned out wrong | Something entirely caused by others |
| Real but recovered cost | A disguised strength |
| You understand what you would do now | Still unresolved or painful |
| Some years or months of evidence since | Yesterday, with no lesson yet |
| Appropriate to share | Involving confidential details or ethics breaches |

Scale should match the role. A senior candidate who can only offer a typo looks as if they have not had responsibility. A story about losing all customer data with no lesson raises other questions.

## Mistakes and systems

A strong answer avoids two extremes: blaming others, and only blaming yourself.

In a **blameless** review, the question is not who was careless but why the action made sense at the time and what allowed it to cause harm. Say both: "My decision was wrong, and nothing in our process would have caught it. I fixed the second as well."

```mermaid
flowchart TD
    M["My decision"] --> W["Why it seemed reasonable then"]
    W --> S["What let it cause harm"]
    S --> F["What I changed in me"]
    S --> G["What I changed in the system"]
    F --> E["Evidence it worked"]
    G --> E
```

"I will be more careful" is not a fix. A check, a test, a smaller rollout, a written assumption or a second reviewer is.

## Amazon principles and common themes

Paraphrased from Amazon's public Leadership Principles:

| Principle | The idea | What your story might show |
|---|---|---|
| Ownership | Think long term and do not say it is not your job | You took responsibility and fixed the cause |
| Earn Trust | Be open and self-critical, even when awkward | You told people early and plainly |
| Learn and Be Curious | Never stop improving | What you now do differently |
| Insist on the Highest Standards | Fix problems so they stay fixed | A lasting guard |

Other companies may call this growth mindset or humility.

## Structuring the answer

```text
Title:

Situation: the work and why it mattered
Task: what I was responsible for
Action
  - The decision I made, and why it seemed right:
  - How I found out it was wrong:
  - What I did first to limit harm:
  - Who I told, and when:
  - The cause, going one or two steps deeper:
  - What I changed:
Result: the cost, and what happened afterwards
Lesson: one sentence, with an example of using it since
```

Keep the failure itself short. Spend more time on the response and the change.

## Worked example

This story is fictional. It was invented to show the shape of an answer. Do not reuse it.

Question: "Tell me about a mistake you made in production."

Situation: "I was moving our scheduled jobs to a new scheduler, about forty of them."

Task: "I owned the migration and the plan."

Action: "I tested the jobs by running each once and checking the exit code. I assumed that was enough, because the job scripts themselves had not changed. What I missed was that the old scheduler set an environment variable that one cleanup job relied on. In the new one it was empty, the job exited successfully and did nothing. Two weeks later a disk filled and an internal service was down for about an hour. I freed the space, then told the team that my migration was the likely cause before I had proven it, so that they would check other jobs. I traced the variable and compared the environments of every job, and found one more that was silently doing nothing. I changed two things. Cleanup jobs now fail if a required variable is missing, and they report what they removed, with an alert if a run removes nothing for several days. I also added to our migration checklist a comparison of environment and of effects, not exit codes."

Result: "We had one hour of downtime for an internal service. The second job would have caused another within a month. In the next migration the checklist caught a missing path before it shipped. I now ask what a successful run should visibly change."

Why it works: a specific judgement, a plausible reason for it, early honesty, a search for other cases, two levels of fix and evidence afterwards.

Likely follow-ups: Why did the alerting not catch it sooner? What did your manager say? What would you still do differently?

## Weak and strong answers

Question: "Tell me about a deadline you missed." Both answers are fictional.

Weak:

"We missed a release because another team delivered late. I worked the weekend and we got it out. I learned that you cannot rely on other people."

Problems: the failure belongs to someone else, heroics replace prevention and the lesson damages teamwork.

Strong:

"I promised a date for a certificate automation tool and missed it by three weeks. I had estimated the happy path and assumed the other team's API would handle renewals. I found it did not in the last week, which is also when I first told my manager. Both were my choices. I shipped issue of new certificates on the original date with manual renewal documented, and renewal three weeks later. Since then I test the riskiest dependency in the first week and report when an estimate becomes doubtful, not when it is broken. On the next project that gave us a month to change plans."

## Common mistakes

### The humblebrag

"I worked too hard" answers nothing.

### No ownership

A list of what others did wrong.

### Self-punishment

Long apology and little analysis. Be matter of fact.

### A vague lesson

"Communication is important." Say what you now do, and when you did it.

### No consequence

If nothing was at stake, it was not a failure.

### Different stories for the same question

Prepare two or three distinct failures, since interviewers compare notes.

## Choosing your story

Keep private notes outside this repository.

- When did my change break something?
- When did my estimate go badly wrong?
- When did I stay silent and regret it?
- When did I build the wrong thing?
- When did I ignore advice and was wrong?
- When did something I thought was handled turn out not to be?

For each, write one line for the decision, the cost and the change.

## Practice

### Step 1: ask why, three times

For one story, ask why it happened, then why that was possible, then why that was not noticed.

### Step 2: draft and record

About two minutes.

### Step 3: score

One point each:

- A real, specific failure.
- "I" for the decision.
- Why it made sense at the time.
- Harm limited and people told.
- A cause beyond carelessness.
- A change to the system.
- Evidence since.
- No blame of others.

### Break it

Find at least four problems here, fictional:

"A junior engineer deleted a table because nobody reviewed his script. I was technically responsible, but he should have known better. I restored it in ten minutes, and honestly it showed how fast I am."

## Troubleshooting

| Problem in the interview | Likely cause | What to do |
|---|---|---|
| "Is that really a failure?" | Too safe a story | Pick one with a cost |
| "What was your part?" | Too much "we" | Name your decision |
| "What did you change?" | Lesson without action | Give the guard you added |
| Becomes emotional | Too recent or raw | Use another story |
| Interviewer asks for another | Expected | Have a second ready |

## What senior and staff answers add

| Aspect | Mid-level story | Senior or staff story |
|---|---|---|
| Failure | A task or change | A design, a direction or a judgement about priorities |
| Effect | Your team | Several teams or customers |
| Response | Fixed it | Led the review and the follow-through |
| Change | Your habits and one check | A practice others adopted |
| Reflection | What went wrong | What signals you discounted and why |

Treat the table as guidance: expectations differ between companies.

## Interview questions

### Core

1. Tell me about a time you failed.
2. Describe a mistake you made in production.
3. Tell me about a deadline you missed.

### Deeper

4. What feedback have you found hard to hear?
5. Tell me about a decision you would now make differently.
6. When did you take a risk that did not work?

### Senior and staff

7. Tell me about a project you led that did not achieve its goal.
8. How have you helped a team learn from a failure?

### Live

9. "A colleague's change caused an outage and they are upset. How do you handle the review?"

## Answer outlines

### 1 to 3. Your failures

Decision, reason, discovery, response, deeper cause, change and evidence.

### 4. Feedback

What was said, your honest first reaction, what you checked, what you changed and whether others noticed.

### 5. A decision

What you knew then, what you know now and which signal you would weigh more.

### 6. A risk

Why it was worth trying, how you limited the downside, when you stopped and what it taught.

### 7. A project

The goal, when the signs appeared, whether you raised or stopped it, the cost and what you do at the start of projects now.

### 8. Team learning

A blameless review, a timeline from evidence, causes in the system, owned actions with dates and a check that they were done.

### 9. The review

Look after the person first. State that the purpose is learning. Build the timeline together, ask what made each step reasonable, find the missing guards and give actions owners. Share your own similar mistake if true.

## Quick recall

- Real failure, real cost.
- Say "I".
- Why it seemed reasonable.
- Limit harm and tell early.
- Fix the system, not only yourself.
- Show the change held.
- Never invent.

Review these after 1, 3, 7, 21 and 60 days:

1. What makes a failure story poor?
2. What is a blameless review?
3. Why is "be more careful" not a fix?
4. Tell your story in two minutes.
5. Name your second failure story.

## Wrapping up and further reading

Everyone senior has broken something. What separates answers is what happened next. Choose two failures this week and ask why, three times, about each.

Further reading:

- [Google SRE book: postmortem culture](https://sre.google/sre-book/postmortem-culture/)
- [Amazon: Leadership Principles](https://www.amazon.jobs/content/en/our-workplace/leadership-principles)
- [MIT Career Advising: the STAR method](https://capd.mit.edu/resources/the-star-method-for-behavioral-interviews/)
