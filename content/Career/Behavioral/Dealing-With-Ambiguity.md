---
title: "Behavioral interviews: dealing with ambiguity"
date: 2026-12-29
tags: behavioral, interview, ambiguity, decision making, leadership principles, career
---

"We need to make deployments more reliable." Nobody says what reliable means, which deployments, by when or who decides. Some engineers wait for a better ticket. Others start building the first thing that comes to mind. What would a strong engineer do in the first week?

The short answer is to turn the fog into questions, answer the cheapest and riskiest ones first and move in steps you can reverse. In an interview, your story needs to show that process, not just that things turned out well.

## Why it matters

Ambiguity questions are common, and they matter more as the level rises, because senior work arrives as a problem and not as a task. The same skill is tested live in [system design](../../Software%20Engineering/System%20Design/How-to-Approach-a-System-Design-Interview.md), where the question is vague on purpose.

This builds on [the STAR method](STAR-Method-and-Building-a-Story-Bank.md) and [ownership and delivering results](Ownership-and-Delivering-Results.md).

## What the interviewer is assessing

| Question behind the question | Evidence they look for |
|---|---|
| Can you act without full information? | A decision, with what you did not know |
| Can you tell which unknowns matter? | What you checked first and why |
| Do you make assumptions visible? | Who you told, and how you checked them |
| Do you manage risk? | Small or reversible steps |
| Will you change your mind? | New information and what you altered |
| Do others gain clarity from you? | A goal or plan people could follow |

Two weak patterns are common: waiting until someone removes the ambiguity, and charging ahead as if there were none.

## Kinds of ambiguity

Name the kind you faced. It makes the story sharper.

| Kind | Sounds like | First move |
|---|---|---|
| Unclear goal | "Make it better" | Ask who is hurt, and how you would know it improved |
| Unclear requirements | "Support large customers" | Find real examples and numbers |
| Unknown cause | "It is slow sometimes" | Measure and narrow down |
| Unclear ownership | "Someone should look at this" | Find who is affected and who decides |
| Disagreeing people | Two teams want opposite things | Make both needs explicit |
| New territory | "Nobody has done this here" | Run a small experiment |

## A way through it

```mermaid
flowchart TD
    A["Restate the problem in your own words"] --> B["List what you know, assume and need"]
    B --> C["Pick the unknown that could change the plan most"]
    C --> D["Find the cheapest way to learn it"]
    D --> E{"Can the decision be undone?"}
    E -->|Yes| F["Decide, try it and watch"]
    E -->|No| G["Get more evidence and agreement"]
    F --> H["Set a date to review"]
    G --> H
```

### Reversible and irreversible choices

Amazon's 2016 shareholder letter calls reversible decisions two-way doors and says they can use a lighter process. It also suggests that most decisions should probably be made with about 70% of the information you wish you had, provided you are good at noticing and correcting bad ones.

So ask: if this is wrong, what does it cost to undo? A feature flag can be switched off. A data format that customers already depend on cannot easily be changed.

### Write the assumptions down

A short note is enough:

```text
Problem as I understand it:
What done looks like, and how we measure it:
What we know:
What I am assuming, and how I will check each:
What I am not doing:
First step, and when we review:
```

Sending it invites correction while correction is cheap. Silence is not agreement, so ask the key people directly.

## Amazon principles and common themes

Paraphrased from Amazon's public Leadership Principles:

| Principle | The idea | What your story might show |
|---|---|---|
| Bias for Action | Speed matters, and many actions are reversible | A calculated step before certainty |
| Are Right, A Lot | Good judgement, seeking views that challenge yours | You tested your own belief |
| Learn and Be Curious | Keep learning and explore | How you got up to speed |
| Dive Deep | Stay close to details, doubt numbers that disagree with anecdotes | You looked at the data yourself |

Other companies may call this comfort with ambiguity, judgement or problem solving.

## Structuring the answer

Use STAR, and give the actions a clear order.

```text
Title:

Situation: what was vague, and why it mattered
Task: what I was asked to do, or chose to do
Action
  - What I did not know:
  - The question I answered first, and how:
  - The assumption I made and who I told:
  - The reversible step I took:
  - What I learned that changed the plan:
Result: what changed, and how we knew
Lesson:
```

Say early what was unclear. An interviewer cannot credit you for resolving a problem that sounds obvious.

## Worked example: a vague request

This story is fictional. It was invented to show the shape of an answer. Do not reuse it.

Question: "Tell me about a time you had to work on something that was not well defined."

Situation: "My manager asked me to make our deployments more reliable, after a quarter in which the team felt releases were painful. There was no definition and no data."

Task: "I had to decide what the problem was and do something useful within six weeks."

Action: "First I asked five engineers for their last bad release. I got five different complaints, so I stopped asking for opinions and pulled three months of pipeline history. About a third of runs failed, and most failures were not caused by the code: they were test environments timing out. I wrote a one page note saying that I would treat reliable as a release that succeeds without a manual retry, that I assumed the history was representative, and that I was not going to rewrite the pipeline. My manager agreed, and one colleague pointed out that a holiday freeze had distorted one month, so I added an older month. Changing the test environment provider would have been hard to undo, so I did something reversible first: an automatic health check before the tests, behind a setting that any team could turn off. In the first two weeks it showed that one shared database caused most timeouts, which was not what I had expected. I dropped my next planned step and worked with its owner on connection limits instead."

Result: "Over the following month the share of releases needing a manual retry fell from about 30% to about 8%. I now start by agreeing how we will know, before I propose a fix."

Why it works: the vagueness is explicit, the definition is chosen and shared, the assumption is challenged, the first step is reversible and the plan changes on evidence.

Likely follow-ups: Why that definition? What would you have done if your manager disagreed? What did you not fix? How sure were you about the cause?

## Weak and strong answers

The question is "Tell me about a decision you made without enough data". Both answers are fictional.

Weak:

"We had to pick a queue and did not have much information. I have used one before, so I picked it. It worked out fine."

Problems: no unknowns named, no alternative, no risk, no check and luck offered as judgement.

Strong:

"We had to choose a queue in a week, and nobody knew our peak volume. The two things that could change the answer were volume and whether order mattered. I spent a day on logs for a rough peak and asked the product owner about ordering, who did not need it. I chose the managed queue the team already ran, and put our code behind a small interface so we could replace it. I wrote down that I would revisit if volume passed five times my estimate. It passed twice the estimate within the year, which was within what we had planned for."

Why it is better: it shows which unknowns mattered, how they were reduced, a way back and a trigger for review.

## Ambiguity inside the interview

Questions are often vague deliberately. Handle them the way you describe handling work.

- Ask one or two questions that would change your answer.
- State an assumption and continue if there is no more to be had.
- Think aloud so the interviewer can redirect you.
- If a behavioral question is broad, offer a choice: "I can tell you about an unclear requirement or an unknown cause. Which is more useful?"

Ten questions before you start can look like avoidance. Two good ones and a stated assumption look like judgement.

## Choosing your story

Keep your stories private, outside this repository, without names or confidential details.

Answer these with a line each:

- When was I given a goal without a definition?
- When did I have to choose before I had the data?
- When did two groups want incompatible things?
- When did I chase the wrong cause, and how did I find out?
- When did requirements change halfway?
- What did I learn from nothing, quickly?
- When did I decide to wait, and was that right?

| Test for a good story | A yes means |
|---|---|
| Was something truly unclear at the start? | The theme is real |
| Can I name the unknowns? | There is structure to show |
| Did I decide something? | It is more than investigation |
| Did new information change my approach? | There is judgement to show |
| Can I say how it turned out? | There is a result |

## Common mistakes

### Making it sound obvious

Wrong: telling it with the clarity you have now. Right: describe what you did not know then.

### Waiting as the answer

Wrong: "I asked for clear requirements and started when I got them."

### Guessing without saying so

State the assumption and who knew about it.

### Analysis without a decision

Show where you stopped gathering and why.

### Never being wrong

A plan that never changes suggests you did not look.

## Practice

Goal: turn one unclear situation from your work into a two minute answer.

### Step 1: list the unknowns

For your chosen story, write what you knew, assumed and needed on the first day. If you cannot, pick another story.

### Step 2: draft with the template

Twenty minutes. Keep the situation to two sentences.

### Step 3: record and score

One point for each:

- The vagueness is clear in the first 30 seconds.
- You name at least one unknown and why it mattered.
- You show how you reduced it.
- An assumption is stated and shared.
- You mention what could or could not be undone.
- Something changed your plan or confirmed it, with evidence.
- The result is specific and true.
- It takes between about 90 seconds and 2.5 minutes.

### Step 4: the live drill

Ask a friend to give you a one line request, such as "make logging cheaper". In three minutes, say your restatement, two questions, one assumption and a first reversible step.

### Break it

Find at least four problems in this fictional answer, then list what you would ask to repair it:

"The requirements were a total mess, because product never knows what they want. I just built what I thought was best. Halfway through they changed their minds, so I had to redo it, which was not my fault. In the end it shipped."

## Troubleshooting

| Problem in the interview | Likely cause | What to do |
|---|---|---|
| "So what was ambiguous?" | Told with hindsight | State the unknowns first |
| "What if you were wrong?" | No way back described | Explain the cost to undo and your check |
| "Why did you not ask someone?" | Acting alone | Say who you asked, or why nobody knew |
| You keep listing questions | No decision in the story | Show the moment you chose |
| No example at your level | Looking for something grand | A small unclear problem is fine |
| The story ended badly | Real life | Tell it, with what you changed |

## What senior and staff answers add

Expectations differ between companies, so treat this as general guidance.

| Aspect | Solid mid-level story | Senior or staff story |
|---|---|---|
| Ambiguity | Unclear task | Unclear problem, goal or direction |
| Audience | Your team | Several teams or leaders |
| Output | A solution | A framing others could act on |
| Risk | Of your change | Of the direction chosen |
| Time | Days or weeks | Months, with review points |

At staff level the achievement is often the definition itself: after your work, people agreed what the problem was.

## Interview questions

Answer each aloud with a true story before reading the outlines.

### Core

1. Tell me about a time the requirements were unclear.
   - Follow-up: how did you know you had them right?
2. Describe a decision you made without all the information.
   - Follow-up: what information did you most want?
3. Tell me about a time you had to learn something quickly.

### Deeper

4. Tell me about a time priorities changed halfway.
   - Follow-up: what did you do with the work already done?
5. Describe a problem where your first theory was wrong.
6. When did you choose to wait rather than act?

### Senior and staff

7. Tell me about a time you set direction where none existed.
   - Follow-up: who disagreed?
8. How did you handle two leaders wanting different outcomes?

### Live

9. "Our platform costs too much. What do you do?"

## Answer outlines

The content must be yours, apart from the live question.

### 1. Unclear requirements

What was vague, whom you asked, the examples or numbers you found, what you wrote down and how it was confirmed.

### 2. Incomplete information

The unknowns, which mattered, what you could learn cheaply, reversibility, the decision and the review trigger.

### 3. Learning quickly

The need, your method, how you checked your understanding and what you delivered.

### 4. Changed priorities

Why they changed, what you saved, what you stopped, how you told people.

### 5. Wrong theory

Why it seemed right, the evidence against it, how fast you changed and what you now check.

### 6. Waiting

The cost of being wrong against the cost of delay, what you were waiting for and by when.

### 7. Setting direction

The problem others felt, how you framed it, options, the decision process and what you left open.

### 8. Conflicting leaders

Restate both goals, show the conflict openly with data and options, ask them to decide together and then commit.

### 9. Platform costs

Ask what "too much" means and by when. Break spend down by service and team, find the largest items, separate quick reversible savings from structural ones, state what must not be harmed, propose a first step with a measure and a review date.

## Quick recall

- Restate, then list known, assumed and needed.
- Answer the unknown that could change the plan.
- Ask what it costs to undo.
- Share assumptions.
- Decide, and set a review.
- Tell it without hindsight.
- Never invent.

Review these after 1, 3, 7, 21 and 60 days:

1. Name four kinds of ambiguity.
2. What is a two-way door?
3. What belongs in an assumptions note?
4. When should you not move quickly?
5. What makes a weak ambiguity answer?
6. What does a staff level story add?
7. Tell your story again, without notes.

## Wrapping up and further reading

Nobody expects you to know the answer to a vague problem. They want to see you make it less vague, on purpose. Pick one story this week, write down what you did not know at the start and tell it from there.

Further reading:

- [Amazon: 2016 letter to shareholders, on high-velocity decisions](https://www.aboutamazon.com/news/company-news/2016-letter-to-shareholders)
- [Amazon: Leadership Principles](https://www.amazon.jobs/content/en/our-workplace/leadership-principles)
- [MIT Career Advising: the STAR method for behavioral interviews](https://capd.mit.edu/resources/the-star-method-for-behavioral-interviews/)
