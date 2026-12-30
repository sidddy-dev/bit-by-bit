---
title: "Behavioral interviews: conflict and disagreement"
date: 2026-12-29
tags: behavioral, interview, career, communication
---

"Tell me about a time you disagreed with a colleague." Some candidates say they never disagree. Others tell a story about how they were right and the other person was slow to see it. Both answers hurt. What is the interviewer hoping to hear?

The short answer is that you can disagree clearly, understand the other view, settle it with evidence or a fair decision process and then commit, while keeping the working relationship.

## Why it matters

Almost every behavioral loop asks about conflict, often more than once. Senior engineers spend much of their time between people who want different things, so the answer is strong evidence of level.

This builds on [the STAR method](STAR-Method-and-Building-a-Story-Bank.md), [ownership](Ownership-and-Delivering-Results.md) and [dealing with ambiguity](Dealing-With-Ambiguity.md).

## What the interviewer is assessing

| Question behind the question | Evidence they look for |
|---|---|
| Will you speak up? | You raised a concern, to the right person, in time |
| Do you listen? | You can state the other view fairly |
| Is it about the work? | Goals and facts, not personalities |
| Can you resolve it? | A test, data, a decision owner or a compromise |
| Can you let go? | You supported a decision you did not prefer |
| Is the relationship intact? | You could work together afterwards |

The last two are often what separate a good answer from an average one.

## Kinds of conflict

| Kind | Example | A useful first move |
|---|---|---|
| Technical approach | Two designs for the same feature | Agree the criteria before comparing |
| Priority | Your fix against their launch | Put the costs side by side for whoever decides |
| Ownership | Neither team wants a service | Find who is affected and who can assign it |
| Standards | Review comments keep turning into arguments | Write the standard down together |
| Working style | One person decides alone | Say what you need, privately and specifically |
| Values or behaviour | Someone dismisses colleagues | Raise it, and involve a manager if it continues |

## A way through a disagreement

```mermaid
flowchart TD
    A["State the shared goal"] --> B["Ask for their view and repeat it back"]
    B --> C["Find the actual point of difference"]
    C --> D{"Can evidence settle it?"}
    D -->|Yes| E["Agree a small test and what would change our minds"]
    D -->|No| F["Name who decides and give them both options fairly"]
    E --> G["Decide and record why"]
    F --> G
    G --> H["Commit fully and set a point to review"]
```

Repeating their view until they say "yes, that is it" changes the conversation. Often the disagreement turns out to be about different assumptions: traffic, deadlines or who will maintain the result.

### Escalating well

Escalation is not failure. It is how an organisation makes a call that two people cannot.

- Try to resolve it directly first.
- Tell the other person you are escalating, and ideally do it together.
- Present both options fairly, with costs and risks.
- Accept the answer.

Going around someone quietly damages trust, even when you are right.

### Disagree and commit

Amazon's 2016 letter to shareholders describes "disagree and commit": saying plainly that you disagree, then backing the decision so that work is not stalled. Committing means doing your best to make it work, not waiting for it to fail.

It has limits. A decision that is unsafe, unlawful or dishonest needs to be raised further, not quietly supported.

## Amazon principles and common themes

Paraphrased from Amazon's public Leadership Principles:

| Principle | The idea | What your story might show |
|---|---|---|
| Have Backbone; Disagree and Commit | Challenge respectfully, then commit wholly | Both halves |
| Earn Trust | Listen, speak candidly, treat others with respect | Fairness to the other view |
| Are Right, A Lot | Seek views that challenge your own | You changed or tested your position |
| Customer Obsession | Start from the customer | The shared goal that broke the deadlock |

Other companies may call this collaboration, influence or communication.

## Structuring the answer

```text
Title:

Situation: the decision to be made, and why it mattered
Task: my part in it
Action
  - What they wanted, and their reason (fairly):
  - What I wanted, and my reason:
  - What we actually disagreed about:
  - What I did to understand and to test:
  - How it was decided, and by whom:
  - What I did after the decision:
Result: for the work, and for the relationship
Lesson:
```

Spend most of the time on the actions. Keep the other person anonymous and give them a sensible reason.

## Worked example

This story is fictional. It was invented to show the shape of an answer. Do not reuse it.

Question: "Tell me about a time you disagreed with a teammate."

Situation: "We had a week to reduce failed deployments before a busy season. A senior colleague wanted to add automatic retries to the pipeline. I thought retries would hide the cause."

Task: "I owned the pipeline, so I had to choose, but he had run it for longer than I had."

Action: "I asked him to walk me through his concern. It was that developers were losing hours each day and we could not fix every cause in a week. That was fair, and I had been underweighting it. I said my worry was that retries would turn a visible fault into a slow pipeline nobody investigated. We agreed both goals mattered. I pulled two weeks of failures and found most were one timeout against a test database. I proposed retrying only that error, once, and counting every retry on a dashboard with a date to remove it. He thought the dashboard was unnecessary work. We agreed to try it for two weeks."

Result: "Manual reruns fell sharply in the first week. The counter showed the timeouts rising, which led us to a connection limit, and we removed the retry a month later. I had been wrong that retries had no place. He now asks for a counter when we add one."

Why it works: the other view is stated generously, the speaker concedes something real, the test is concrete and both the work and the relationship have an outcome.

Likely follow-ups: What if the two weeks had shown nothing? What did he think of you afterwards? When would you have escalated?

## Weak and strong answers

Question: "Tell me about a time you were overruled." Both answers are fictional.

Weak:

"My manager picked the other design. I told him it would have problems. It did, about three months later, and then they listened to me."

Problems: no reasoning from the other side, no sign of commitment and a satisfied tone about the failure.

Strong:

"My manager chose to keep the existing database when I had proposed moving. His reason was that the team had no time to learn a new one before the launch, which was a real constraint. I said what risk I saw and what number would show it, query time on one report, and he agreed to watch it. I then built the launch on the existing one and added the index work myself. The number stayed within bounds for a year. I learned to weigh what the team can run, not only what suits the data."

## Common mistakes

### "I have never had a conflict"

It suggests you avoid them or do not notice.

### A villain in the story

If the other person has no reason, the interviewer doubts yours.

### Winning as the result

The result should be about the work and the relationship.

### No disagreement at all

A polite chat where everyone agreed at once does not answer the question.

### Committing in words only

Say what you did to make the other choice succeed.

### Too sensitive a story

Avoid disputes about personal matters or anything confidential.

## Choosing your story

Keep your notes private, outside this repository, without names or company details.

- When did I argue for a different design or plan?
- When was I overruled, and what did I do next?
- When did another team and mine want opposite things?
- When did I change my mind, and what changed it?
- When did a code review turn difficult?
- When did I raise something uncomfortable with someone more senior?

| Test for a good story | A yes means |
|---|---|
| Did something real depend on it? | It was worth disagreeing |
| Can I explain their side well? | I listened |
| Did I do something specific to resolve it? | There is skill to show |
| Do I know how it turned out? | There is a result |
| Would the other person recognise the account? | It is fair |

The last test is the most useful one.

## Practice

### Step 1: write their side first

Pick a story. Before writing your own view, write theirs in three sentences, as they would put it.

### Step 2: draft with the template

Twenty minutes.

### Step 3: record and score

One point each:

- The stakes are clear in 30 seconds.
- Their view is fair and specific.
- You name what you actually disagreed about.
- You did something to test or resolve it.
- The decision and who made it are clear.
- You showed commitment afterwards.
- The relationship is mentioned.
- It takes about two minutes.

### Step 4: live drill

Ask a friend to take the other side of a real technical choice. Practise stating their position until they agree you have it, before giving yours.

### Break it

Find at least four problems in this fictional answer:

"The other team were being difficult as usual. I escalated to their director without telling them, and we got our way. They were not happy, but the deadline was met."

## Troubleshooting

| Problem in the interview | Likely cause | What to do |
|---|---|---|
| "What was their view?" | It was missing | Lead with it |
| "Who was right?" | The story is framed as a contest | Say what each of you saw |
| "What if they had refused?" | No decision process | Name the owner and the escalation |
| Sounds defensive | An unresolved feeling | Choose a different story |
| Sounds too smooth | No real tension | Say where it was hard |

## What senior and staff answers add

Expectations differ between companies, so treat this as guidance.

| Aspect | Mid-level story | Senior or staff story |
|---|---|---|
| Parties | One teammate | Teams or leaders |
| Subject | An implementation choice | A direction, priority or standard |
| Method | Discussion and a test | Shared criteria, a written decision, a process |
| Your role | A party to it | Sometimes the one who helps others resolve it |
| Result | The task succeeded | The next such disagreement is easier |

## Interview questions

Answer each aloud with a true story.

### Core

1. Tell me about a disagreement with a teammate.
   - Follow-up: how would they describe it?
2. Tell me about a time you were overruled.
3. Describe difficult feedback you gave.

### Deeper

4. When did you change your mind after arguing for something?
5. Tell me about working with someone you found difficult.
6. When did you escalate?

### Senior and staff

7. How did you resolve a disagreement between two teams?
8. When have you disagreed with a leader's direction?

### Live

9. "Two engineers on your team cannot agree on a design and the deadline is near. What do you do?"

## Answer outlines

Use your own events. These are the points to cover.

### 1. Teammate

Stakes, both views, the real difference, what resolved it and how you work together now.

### 2. Overruled

Their reason, what you said once and clearly, how you committed and what happened.

### 3. Feedback

Private, timely, about behaviour and its effect, with an example, then listening and following up.

### 4. Changing your mind

What convinced you, how you said so and what you learned about your own assumption.

### 5. Difficult person

The behaviour, not their character, what you tried, what you adjusted and when you asked for help.

### 6. Escalation

What you tried first, why it needed someone else, how you told the other person and how you accepted the outcome.

### 7. Two teams

Find each team's goal and constraint, make the trade-off visible, agree criteria and a decision owner, write it down.

### 8. A leader

Raise it early with evidence and an alternative, ask what you are missing, then commit or, for a serious risk, state it in writing through the proper route.

### 9. Deadlock

Listen to each, restate the goal and constraints, list what they agree on, decide whether a short spike can settle it, set a time limit, make or name the decision, record the reason and check that both can commit.

## Quick recall

- Shared goal first.
- State their view fairly.
- Find the real difference.
- Test or name a decider.
- Escalate openly.
- Commit fully.
- Say how the relationship ended.
- Never invent.

Review these after 1, 3, 7, 21 and 60 days:

1. What shows that you listened?
2. When is escalation right?
3. What does committing look like in actions?
4. When should you not simply commit?
5. Tell your story in two minutes, without notes.

## Wrapping up and further reading

Interviewers are not looking for someone who never argues or always wins. They want a colleague who makes disagreements useful. Choose one story this week and write the other person's side first.

Further reading:

- [Amazon: Leadership Principles](https://www.amazon.jobs/content/en/our-workplace/leadership-principles)
- [Amazon: 2016 letter to shareholders](https://www.aboutamazon.com/news/company-news/2016-letter-to-shareholders)
- [MIT Career Advising: the STAR method for behavioral interviews](https://capd.mit.edu/resources/the-star-method-for-behavioral-interviews/)
