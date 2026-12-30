---
title: "Behavioral interviews: customer obsession and impact"
date: 2026-12-29
tags: behavioral, interview, career, customer-obsession, impact
---

You spent a month moving a system to newer technology. It went well. The interviewer asks, "Who was better off, and how do you know?" Many strong engineers have no answer ready.

The short answer: start the story with the person affected, say what was wrong for them, show how you learned that and finish with what changed for them, in numbers where you honestly can. In platform and operations work the customer is often another engineer.

## Why it matters

Companies want people who solve the right problem, not only solve a problem well. These questions separate activity from effect, and senior candidates are expected to choose work by its effect.

This builds on [the STAR method](STAR-Method-and-Building-a-Story-Bank.md) and [ownership](Ownership-and-Delivering-Results.md).

## What the interviewer is assessing

| Question behind the question | Evidence they look for |
|---|---|
| Do you know who you serve? | A named group and their situation |
| Do you find out, or assume? | Tickets, conversations, watching them work, data |
| Can you find the real need? | The request differed from the problem |
| Do you weigh trade-offs for them? | Speed, safety, cost, effort on their side |
| Can you measure effect? | Before and after |
| Do you follow up? | You checked that it actually helped |

## From work to impact

```mermaid
flowchart LR
    A["Activity: what I did"] --> O["Output: what now exists"]
    O --> C["Outcome: what people can now do"]
    C --> I["Impact: why that matters"]
```

| Level | Example |
|---|---|
| Activity | Rewrote the pipeline |
| Output | A new pipeline is in use |
| Outcome | A change reaches production in 12 minutes, not 50 |
| Impact | Urgent fixes ship in the same hour; fewer changes are batched |

Say all four briefly, and spend your words on the last two.

### Numbers you can use

- Time: to deploy, to recover, to onboard.
- Frequency: tickets, pages, failed builds.
- Quality: error rate, availability.
- Money: cost saved or avoided.
- People: how many teams or users.

If you did not measure, say so, give a careful estimate and explain it. Never invent a figure.

## Amazon principles and common themes

Paraphrased from Amazon's public Leadership Principles:

| Principle | The idea | What your story might show |
|---|---|---|
| Customer Obsession | Work backwards from the customer | You began with their problem |
| Dive Deep | Know the details | You checked data against what users told you |
| Deliver Results | Produce what matters | The effect was measured |
| Frugality | Achieve more with less | A small change with a large effect |
| Insist on the Highest Standards | Fix problems so they stay fixed | You followed up and prevented a repeat |

Other companies ask the same things as user focus or product sense.

## Structuring the answer

```text
Title:

Situation: who the customer was and what was going wrong for them
Task: what I was responsible for
Action
  - How I learned what they needed:
  - What they asked for, and what the real problem was:
  - Options and the trade-off I chose:
  - What I did:
  - How I checked with them:
Result: what changed for them, with numbers
Lesson:
```

## Worked example

This story is fictional. It was invented to show the shape of an answer. Do not reuse it.

Question: "Tell me about a time you went beyond what a customer asked for."

Situation: "Developers on three teams kept asking our platform team for larger build machines because builds were slow."

Task: "I handled the request for one team and was expected to resize their machines."

Action: "Before spending money, I timed twenty of their builds and sat with two developers for an hour. Most of the time was downloading dependencies again on every run, and the worst part for them was waiting on a failure that appeared only at the end. I told the team lead that bigger machines would help a little and cost more every month, and showed the alternative. I added dependency caching and moved the quick checks to the front. I also kept the larger machine as an option if this was not enough."

Result: "The typical build fell from 24 minutes to 9, and a lint failure showed in 2 minutes instead of at the end. The extra machines were not needed. A month later I asked the developers again, and one pointed out that a cold cache was still slow after dependency upgrades, so I added a nightly warm up. The other two teams adopted the same setup."

Why it works: a named customer, investigation, the real need, an honest trade-off, numbers and follow-up.

Likely follow-ups: What if caching had not been enough? How did you know developers were satisfied? What did it cost to maintain?

## Weak and strong answers

Question: "Tell me about a time you delivered impact." Both fictional.

Weak:

"I migrated our monitoring to a new tool. It was a big effort and everything is modern now."

Problems: no customer, no problem, "modern" is not an effect.

Strong:

"On-call engineers were getting about 40 pages a week, most needing no action, and two had asked to leave the rotation. I classified a month of pages, removed or merged the ones nobody acted on and tied the rest to user-facing symptoms. Pages fell to about 8 a week. I reviewed missed problems for two months to make sure we had not silenced something real, and found one gap, which I fixed."

## When the answer is "no"

Caring about customers does not mean doing everything asked. A good story may be refusing a request that would hurt reliability, **and** finding another way to meet the need. Say what you gave them.

## Common mistakes

### The customer appears only at the end

Start with them.

### Technology as the achievement

Say what it allowed.

### Assumed needs

Say how you found out.

### Impossible numbers

Be ready to explain how each was measured.

### Claiming the whole result

Name your part in a team outcome.

## Choosing your story

Keep private notes outside this repository, and remove customer names and confidential figures.

- When was the request not the real problem?
- When did I notice a problem before users reported it?
- When did I say no and offer something else?
- When did something I shipped fail to help?
- Which work of mine saved the most time or pain?

| Test | A yes means |
|---|---|
| Can I name who benefited? | There is a customer |
| Did I talk to them or study data? | I did not assume |
| Is there a before and after? | Impact can be shown |
| Did I check later? | It is complete |

## Practice

### Step 1: climb the ladder

Take one piece of work and write its activity, output, outcome and impact on four lines.

### Step 2: record

Two to three minutes, with the customer in the first two sentences.

### Step 3: score

One point each: named customer, how you learned, real need, trade-off, your actions, a number, follow-up.

### Break it

Find at least four problems in this fictional answer:

"Users wanted a dashboard, so I built one with every metric we had. It took six weeks. I think people liked it."

## Troubleshooting

| Problem in the interview | Likely cause | What to do |
|---|---|---|
| "So what was the effect?" | Ended at output | Add outcome and impact |
| "Who asked for this?" | No customer | Name them and their problem |
| "How did you measure that?" | Unsupported figure | Explain the source or soften it |
| "Internal work has no customer" | Narrow view | Engineers and on-call are customers |

## What senior and staff answers add

| Aspect | Senior story | Staff or principal story |
|---|---|---|
| Customer | A team or user group | Many teams or an organisation |
| Problem | Given or discovered | Chosen among several |
| Measure | Before and after | A measure the organisation adopts |
| Trade-off | Within a project | What not to build at all |

Expectations vary between companies.

## Interview questions

### Core

1. Tell me about a time you went beyond what a customer asked.
2. What is your most impactful piece of work?

### Deeper

3. Tell me about a time you said no to a customer.
4. When did you ship something that did not help?
5. How do you learn what users need?

### Senior and staff

6. How do you choose between two teams with urgent requests?
7. How do you justify reliability work that users never see?

### Live

8. "Developers say the platform is slow. Your team has one quarter. What do you do?"

## Answer outlines

### 1 and 2. Your stories

Customer, problem, evidence, choice, action, measured change, follow-up.

### 3. No

The need behind the request, the risk, the alternative and the result.

### 4. Miss

What you assumed, how you found out and what you changed.

### 5. Learning needs

Watch them work, read tickets, look at usage data and ask about the last time it hurt.

### 6. Two teams

Compare effect, urgency and cost, say the choice openly and give the other a date or workaround.

### 7. Invisible work

Express it as user-visible risk: past incidents, error budget, time lost.

### 8. Slow platform

Define slow with users, measure the whole path, rank causes by time lost, fix the largest, publish the numbers and check again.

## Quick recall

- Customer first.
- Request is not always need.
- Outcome over output.
- Honest numbers.
- Go back and check.

Review these after 1, 3, 7, 21 and 60 days:

1. The four levels from activity to impact?
2. Who was the customer in your story?
3. How did you learn the need?
4. Your before and after numbers?
5. A time you said no?

## Wrapping up and further reading

For every project on your résumé, write one sentence beginning "Because of this, someone can now...". If you cannot, find out or choose another story.

Further reading:

- [Amazon: Leadership Principles](https://www.amazon.jobs/content/en/our-workplace/leadership-principles)
- [Google SRE book: eliminating toil](https://sre.google/sre-book/eliminating-toil/)
- [MIT Career Advising: the STAR method](https://capd.mit.edu/resources/the-star-method-for-behavioral-interviews/)
