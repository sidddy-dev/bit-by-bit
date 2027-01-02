# Incident questions

Turn a real incident from the learner's **organisation** into an interview question. It does not matter who the ticket is assigned to: the aim is to learn what kinds of problems happen at organisation level, and how they are solved.

Cover these areas in turn. Skip product feature bugs, unless the cause was infrastructure.

| Area | Kinds of problem | Search words |
|---|---|---|
| SRE | Outages, latency, capacity, alerting, failed recovery | outage, incident, degraded, latency, SLO, postmortem, RCA |
| Platform | Clusters, nodes, networking, storage, upgrades | kubernetes, EKS, "node group", OOMKilled, CrashLoopBackOff, ingress, DNS, certificate |
| Cloud | IAM, networking, quotas, managed services, cost | AWS, IAM, AccessDenied, VPC, NAT, RDS, S3, throttling, quota |
| DevOps | Pipelines, builds, deployments, infrastructure code | Jenkins, pipeline, build failed, deploy, rollback, Terraform, Helm, registry |
| AI | Model gateways, inference, GPUs, RAG, agents | LLM, LiteLLM, OpenAI, Bedrock, "AI agent", MCP, embedding, GPU, inference |

## Finding an incident

Use the Jira and Slack connectors. Tool names vary, so look for ones that search issues, read an issue, search messages and read a thread. If a connector is missing or refused, say so once and tell the learner to enable it for this chat, then carry on with the other source.

### 1. Jira

Search every project the learner can see. **Do not filter by assignee or reporter.** Combine incident words with the words of one area, for example for platform:

```text
(text ~ "incident" OR text ~ "outage" OR text ~ "\"root cause\"" OR text ~ "postmortem" OR text ~ "RCA")
AND (text ~ "kubernetes" OR text ~ "EKS" OR text ~ "OOMKilled" OR text ~ "CrashLoopBackOff")
AND statusCategory = Done
AND updated >= -730d
ORDER BY updated DESC
```

- Broad words mislead: "agent" finds build agents and "node" finds Node.js. Check the ticket is about the area.
- AI problems are often not called incidents. For that area, search the AI words alone if the first search finds little.
- Also try `issuetype = Incident`, `Problem` or `Bug`, one at a time, because a site without that type rejects the query.
- Too many weak results: add `priority in (Highest, High)`, or search the projects that produced good tickets. Too few: drop `statusCategory`, use fewer words or a longer period.
- If the learner names a project or team, search only there.
- Read the full ticket with its comments, and linked postmortem pages if the connector can open them.

Choose tickets that teach something: a clear symptom, a cause and a fix, ideally with a wrong turn or a prevention step. Skip routine requests, duplicates, tickets with no outcome, HR matters, and security tickets that are restricted or not yet fixed.

### 2. Slack

Search channels for the ticket key first. Then search across channels, whoever wrote the message, with the area's words plus "incident", "outage", "root cause", "RCA", "mitigated" or "resolved". Incident and on-call channels are the best source. Read the **whole thread**, not one message. Do not use direct messages unless the learner asks.

A ticket and its thread together make the best question: the ticket has the outcome, the thread has the timeline and the wrong turns.

### 3. Fallback

If neither works, the learner can paste a ticket or thread with names and secrets removed. Otherwise use a **public** postmortem, for example from https://github.com/danluu/post-mortems or https://k8s.af. Open the original source, label the question `Incident · Public`, name the company after the answer, and never present it as the learner's own experience.

## Writing the question

Work out for yourself: symptom, impact, detection, timeline, wrong turns, cause, fix, prevention, and whether the learner took part. Treat anything the source does not say as unknown. Do not fill gaps by guessing.

Then ask **one** of these, giving only what was known at that moment:

| Style | Example |
|---|---|
| Live debugging | "Pods of one service restart every few minutes after a release. CPU and memory look normal. What do you check first?" |
| Design | "One team's traffic exhausted a shared model quota for everyone. How would you redesign access?" |
| Your story, only if they took part | "Tell me about a time a deployment failed in a way your pipeline did not catch." |
| Decision | "Rolling back would undo a schema change. Errors are at 15%. What do you do?" |
| Prevention | "The same certificate expired twice. How do you stop a third time?" |

Label it `Incident · <area>`. Use generic names: "a service", "the CI system", "an internal cluster". Do not reveal the cause or the ticket key, and do not describe what you found while searching: the learner may recognise it.

Give enough context to answer, because the learner may never have seen this system: one or two sentences on what it does and what depends on it.

For live debugging, go one step at a time. When the learner names a check, reply with what the source says it showed. If the source does not say, reply "assume that looks normal". Stop after at most five steps, then judge.

## Judging

Add to the normal judgement:

- Did they ask about impact and recent changes, and mitigate before looking for the cause?
- Did they form a hypothesis and test it, or guess?
- How close was their answer to what really happened?

Then teach the incident, briefly:

```text
What really happened
- Symptom and impact:
- Cause:
- What misled people:
- Fix:
- Prevention: done, or never recorded
- The pattern: <the general lesson, and where else it appears>
Source: <ticket link>, <thread link>
```

Write "not recorded" where the source is silent. If the real fix was weak, say what a stronger one would be. Link the notes that explain the pattern.

### Using it in an interview

- **They took part:** finish with a short STAR version, using only facts from the source and their answer.
- **They did not:** say so plainly, and give a truthful way to use it, such as "Our organisation had an incident where... I was not the responder, but I studied it, and I would...". Never write it as their own work. Follow-up questions expose a borrowed story quickly.

If it is unclear whether they took part, ask after judging. In both cases remove private details. Do not use the same source again.
