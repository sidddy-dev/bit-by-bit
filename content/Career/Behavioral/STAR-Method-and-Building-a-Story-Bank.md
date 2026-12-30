---
title: "Behavioral interviews: the STAR method and building a story bank"
date: 2026-12-29
tags: behavioral, interview, star method, leadership principles, career
---

"Tell me about a time you disagreed with your team." You have certainly done it. But under pressure you either go blank or talk for six minutes about the system and never quite say what you did. How do you answer well?

The short answer is to prepare a small set of true stories in advance and tell each one in a fixed order: the situation, your task, the actions you took and the result. This is the STAR method. The preparation is what lets you sound natural.

## Why it matters

Technical rounds show whether you can solve a problem. Behavioral questions try to show how you work when it is hard: what you take responsibility for, how you decide without full information and how you treat people. Strong technical candidates do get rejected or offered a lower level because their examples were thin.

For platform and reliability engineers, incidents, migrations and on-call work are natural sources of stories. The [system design article](../../Software%20Engineering/System%20Design/How-to-Approach-a-System-Design-Interview.md) covers the other round where judgement shows.

## How it fits together

```mermaid
flowchart LR
    E["Things you actually did"] --> B["Story bank: 8 to 10 stories"]
    T["Themes interviewers ask about"] --> B
    B --> Q["Question in the interview"]
    Q --> P["Pick the best matching story"]
    P --> S["Tell it as Situation, Task, Action, Result"]
    S --> F["Answer follow-up questions"]
```

You do not prepare an answer for every possible question. You prepare stories, and each one can answer several questions when you change what you emphasise. The number eight to ten is a practical guide, not a rule.

## What the interviewer is assessing

A behavioral question rests on a simple idea: what you did before is evidence of what you will do. So the interviewer listens for evidence, not opinions.

| They listen for | What shows it | What hides it |
|---|---|---|
| Your own contribution | "I wrote, I asked, I decided" | "We did" throughout |
| Judgement | Options you considered and why you chose one | A list of tasks |
| Scope | Who and what was affected | No sense of size |
| Impact | A result with a number or a clear change | "It went well" |
| Self-awareness | What you would do differently | Everyone else was wrong |
| Honesty | Consistent detail under follow-up | Vague or shifting facts |

Expect follow-ups such as "why?", "what did you do exactly?" and "what happened next?". A true story survives them easily. An invented or inflated one usually does not, so do not invent.

## Amazon principles and common themes

Amazon publishes its Leadership Principles, which makes them a useful checklist even if you are applying elsewhere. There are sixteen at the time of writing:

- Customer Obsession
- Ownership
- Invent and Simplify
- Are Right, A Lot
- Learn and Be Curious
- Hire and Develop the Best
- Insist on the Highest Standards
- Think Big
- Bias for Action
- Frugality
- Earn Trust
- Dive Deep
- Have Backbone; Disagree and Commit
- Deliver Results
- Strive to be Earth's Best Employer
- Success and Scale Bring Broad Responsibility

Other companies use their own values and scoring guides. The themes below come up widely. This mapping is a study aid written for this article, not an official one.

| Theme | Typical question | Related Amazon principles |
|---|---|---|
| Ownership and results | A project you drove to completion | Ownership, Deliver Results |
| Ambiguity | A time the requirements were unclear | Bias for Action, Are Right, A Lot |
| Conflict | A disagreement with a colleague | Have Backbone, Earn Trust |
| Failure | A mistake you made | Earn Trust, Learn and Be Curious |
| Influence | Changing minds without authority | Earn Trust, Think Big |
| Quality and depth | A hard problem you dug into | Dive Deep, Highest Standards |
| Users | Going further for a customer | Customer Obsession |
| Growing others | Mentoring or raising a team's standard | Hire and Develop the Best |
| Doing more with less | Delivering under tight limits | Frugality, Invent and Simplify |

Read the current wording on Amazon's page before an Amazon interview, and ask your recruiter how the company you are applying to runs these rounds.

## The STAR structure

MIT's career service suggests roughly these shares of your answer. Treat them as a guide.

```mermaid
flowchart LR
    S["Situation: about 20 percent"] --> T["Task: about 10 percent"]
    T --> A["Action: about 60 percent"]
    A --> R["Result: about 10 percent"]
```

- Situation: just enough context. Where, when, what was at stake.
- Task: what you were responsible for, and what made it hard.
- Action: what you did, step by step, including the choices you made and why.
- Result: what changed, with numbers where you have real ones, and what you learned.

The action part is where most of the signal is, and it is the part people rush.

Aim for about two minutes, which is very roughly 250 to 300 spoken words, then stop and let the interviewer ask.

### Fill-in template

```text
Title:
Themes it answers:

Situation (2 sentences):
Task (my responsibility, and why it was hard):
Action
  - What I did first, and why:
  - Options I considered:
  - A problem I hit and how I handled it:
  - How I brought others along:
Result (what changed, with real numbers):
What I learned or would do differently:

Likely follow-up questions:
```

## A worked example

This story is fictional. It was invented to show the shape of an answer. Do not reuse it.

Question: "Tell me about a time you took ownership of a problem nobody had asked you to solve."

Situation: "On my team, TLS certificates for internal services were renewed by hand, from reminders in a shared calendar. One renewal was caught with only a day to spare, and if it had lapsed, about a dozen services would have stopped talking to each other."

Task: "Nobody owned certificates. I was not asked to fix it, but I was on call, so I decided to try. Three teams managed their own services."

Action: "First I proposed to my manager that I take this on alongside my planned work, and we agreed what would wait. Then I listed every certificate by scanning our endpoints, because the calendar turned out to be missing several. I compared two options: better reminders, or automatic issue and renewal. Reminders were quicker, but they still depended on someone acting, so I chose automation. I built it for my own team's services first and added an alert that fired when any certificate had less than 14 days left, so that a failure in the automation would not be silent. One team did not want to change before a release. Rather than push, I set up the alert for them straight away, which needed no change to their service, and agreed a date after the release for the rest. Then I wrote a short guide and paired with one engineer from each team for their first service."

Result: "Within three months all 60 certificates we had found were renewed automatically, with no expiry incidents in the following year. I learned to start with the inventory. The list I trusted was wrong."

Why it works: the problem and its size are clear, the choices are explained, a difficulty is handled, and the result is checkable. It says "I" for your own actions while still showing that others were involved.

Likely follow-ups: How did you find the missing certificates? What did you not do in order to make time? What if the other team had refused? What would have happened if the automation had failed?

## Weak and strong answers

The same question, "Tell me about a mistake you made", answered twice. Both are fictional.

Weak:

"We had an outage once because of a config change. The review process was not very good, so it got through. We fixed it quickly and everyone moved on. I'm usually very careful."

Problems: no ownership, blame on the process, no actions, no impact, no learning.

Strong:

"I merged a configuration change that set a connection limit far too low, and our API rejected some requests for about 20 minutes. I had tested it only with light traffic. When the error alert fired, I recognised the timing, said in the incident channel that it was probably my change and rolled it back before investigating further. Afterwards I wrote the review and added two things: a check that rejects limits below current peak use, and a gradual rollout for that configuration file. I also now ask what a change looks like at peak traffic before I approve my own or anyone else's."

Why it is better: it names the mistake plainly, shows calm action, fixes the system rather than promising to be careful, and shows a habit that changed.

Choose a real mistake that mattered, but not one that suggests you cannot be trusted with the job. "I work too hard" is not a mistake and sounds evasive.

## Building your story bank

### Where to keep it

Your stories are private. This notebook can be published as a website, and anything committed to its repository may be visible even if the site does not show it. Keep your story bank in a private document outside this repository.

Leave out customer names, colleagues' names, internal system names and anything your employer treats as confidential. If a number is sensitive, use a rounded figure or a percentage that you are allowed to share.

### Find the raw material

Go through your calendar, tickets, pull requests, reviews and past performance feedback for the last two or three years. Then answer these prompts with a line or two each:

- When did I fix something nobody had asked me to fix?
- What was the worst incident I handled, and what did I personally do?
- When did I disagree with a decision, and how did it end?
- What did I get wrong, and what changed afterwards?
- When did I have to act without knowing enough?
- Whose mind did I change without being their manager?
- What did I make simpler, cheaper or faster, and by how much?
- When did I say no, or cut scope?
- Who did I help become better at their job?
- What am I proudest of, and why?

### Map stories to themes

Draw a grid with your stories down the side and the themes across the top.

| Story | Ownership | Ambiguity | Conflict | Failure | Influence |
|---|---|---|---|---|---|
| 1 | Main | | | | Some |
| 2 | | Main | Some | | |
| 3 | | | | Main | |

Every theme should have at least one "Main" story and, ideally, a backup. An empty column tells you what to think about next. If you have no example for a theme, say so to yourself now rather than in the interview, and look for a smaller true one.

### Keep it alive

Add a few lines when something notable happens at work. Numbers that are easy to record today are hard to reconstruct a year later.

## Common mistakes

### Saying "we" throughout

Wrong: "We decided to migrate and we did it over the weekend."

Right: "The team decided to migrate. I planned the cut-over, wrote the rollback steps and ran it."

### A long situation

Wrong: three minutes of architecture before anything happens. Right: two or three sentences, and add detail if asked.

### No result

Wrong: stopping at "so I implemented it". Right: say what changed. If you do not have a number, say what people could do afterwards that they could not do before.

### Choosing a story that is too small

Fixing a typo does not show judgement. Pick something with a real choice or difficulty in it.

### Reciting a script

Memorise the facts and the order, not the sentences.

### Making others look bad

Wrong: "They did not understand what they were doing." Right: describe what each side cared about and how you worked it out.

## Practice

Goal: turn one real experience into a two minute answer, then improve it.

### Step 1: write

Pick one prompt above and fill in the template with a true story. Spend 20 minutes.

### Step 2: say it and record it

Answer "Tell me about a time you took ownership" aloud, without reading. Record yourself on your phone.

### Step 3: score it

Listen back and give one point for each:

- It ran between about 90 seconds and 2.5 minutes.
- The situation took under 30 seconds.
- You used "I" for your own actions.
- You explained at least one choice and why.
- There was a difficulty, not only a smooth path.
- The result was specific.
- You said what you learned.
- A stranger could follow it without knowing your systems.

Six or more is a good draft. Fix the weakest point and record it again.

### Step 4: follow-ups

Ask a friend to interrupt with "why?", "what else did you consider?" and "what would you do differently?" three times each.

### Break it

Find at least four problems in this fictional answer and rewrite it with the facts you would need to ask for:

"So there was this migration, it was really complicated because the old system was a mess that someone else built. We had loads of meetings. Eventually we moved everything over and it was fine, and my manager was happy."

## Troubleshooting

| Problem in the interview | Likely cause | What to do |
|---|---|---|
| Your mind goes blank | Stories not rehearsed | Ask for a moment, then pick from your themes |
| The answer runs long | Too much context | Cut the situation, lead with the problem |
| Interviewer keeps asking "what did you do?" | Too much "we" | Restate your own actions in order |
| No story fits the question | Gap in the bank | Offer the closest one and say how it differs |
| You cannot remember the numbers | Not recorded at the time | Give an honest range or describe the change |
| You are asked for another example | They want more signal | Use your backup, from a different project |
| The follow-up exposes a weak decision | Normal | Agree, and say what you would do now |

Asking "may I take a few seconds to think?" is fine. So is "do you want more detail on the technical side or on how the decision was made?".

## What senior and staff answers add

Expectations differ between companies, so treat this as general guidance.

| Aspect | Solid mid-level story | Senior or staff story |
|---|---|---|
| Scope | A task or feature | A system, several teams or a long period |
| Problem | Given to you | Found or reframed by you |
| Ambiguity | Clear goal | You defined what success meant |
| Influence | Your own work | Changed how others work |
| Trade-offs | Picked a solution | Explained what you gave up and why |
| Lasting effect | Fixed it | Made that class of problem less likely |

Do not inflate a story to reach the right-hand column. Choose a different story. If you do not yet have one, that is useful information about what to take on at work.

## Interview questions

Answer each aloud with a true story before reading the outlines.

### Starting out

1. Tell me about a project you are proud of.
   - Follow-up: what was the hardest decision in it?
2. Tell me about a time you solved a difficult problem.
   - Follow-up: how did you know it was solved?

### Core themes

3. Tell me about a time you failed.
   - Follow-up: what have you done differently since, with an example?
4. Describe a disagreement with a teammate or manager.
   - Follow-up: what did they see that you did not?
5. Tell me about a time you had to act with incomplete information.
   - Follow-up: what would have made you wait?

### Senior and staff

6. Tell me about something you changed that went beyond your team.
   - Follow-up: who resisted, and why?
7. Describe a time you stopped or reduced a piece of work.
   - Follow-up: how did you tell the people who wanted it?
8. Tell me about someone you helped grow.
   - Follow-up: how do you know it helped?

### Under pressure

9. You were on call and a serious incident started. Tell me what you did.
   - Follow-up: what did you communicate, to whom and how often?

## Answer outlines

The content must be yours. These are the points a good answer usually covers.

### 1. Proud project

Why it mattered, your own part, the hardest choice, the measurable result.

### 2. Difficult problem

What made it hard, how you narrowed it down, a wrong turn, how you confirmed the fix.

### 3. Failure

The mistake in one plain sentence, its impact, what you did at once, what you changed in the system and in yourself, and a later example of the change.

### 4. Disagreement

Both positions stated fairly, the evidence you brought, how the decision was made, and how you committed to it even if you lost.

### 5. Incomplete information

What was unknown, the cost of waiting, whether the decision could be reversed, how you limited the risk and when you would have revisited it.

### 6. Beyond your team

The problem others had, how you learned what they needed, how you won support, what you gave up and whether it lasted without you.

### 7. Stopping work

The evidence, the cost of continuing, how you raised it, what happened to the people and the goal.

### 8. Helping someone grow

What they wanted to improve, what you did specifically, what they can do now, with their privacy respected.

### 9. Incident

Judge the impact, declare it, mitigate before finding the root cause, keep people informed at a stated rhythm, then lead the follow-up.

## Quick recall

- Situation, task, action, result. Action is the largest part.
- About two minutes, then stop.
- Say "I" for what you did.
- Explain the choice, not only the steps.
- End with a result and what you learned.
- Eight to ten true stories, mapped to themes.
- Keep the story bank private.

Review these after 1, 3, 7, 21 and 60 days:

1. What do the letters in STAR stand for?
2. Which part should be longest?
3. Name six themes interviewers commonly ask about.
4. What makes a failure story strong?
5. What do you do when no story fits?
6. What separates a senior story from a mid-level one?
7. Tell your ownership story again, without notes.

## Wrapping up and further reading

You already have the material. The work is in choosing it, finding your own part in it and saying it clearly. Start with three stories this week, say them aloud, and add to the bank as you go.

Further reading:

- [Amazon: Leadership Principles](https://www.amazon.jobs/content/en/our-workplace/leadership-principles)
- [MIT Career Advising: the STAR method for behavioral interviews](https://capd.mit.edu/resources/the-star-method-for-behavioral-interviews/)
