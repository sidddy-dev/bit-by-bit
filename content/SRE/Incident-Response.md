---
title: "Incident response"
date: 2026-12-29
tags: sre, incidents, on-call, interview
---

Error rates jump. Six engineers join a call, three start changing things at once, nobody tells support and twenty minutes later no one knows which change did what. How should the first hour be run?

The short answer: declare the incident early, give one person the job of **coordinating**, **reduce harm before explaining it**, change one thing at a time, write down what happens and send updates on a fixed rhythm.

## Why it matters

Reliability interviews often include an incident scenario. The interviewer scores your structure as much as your diagnosis.

This builds on [alerting](../Observability/Alerting/Alerting-That-People-Trust.md). For telling your own story, see [incidents under pressure](../Career/Behavioral/Handling-Incidents-Under-Pressure.md).

## The pieces involved

```mermaid
flowchart LR
    D["Detect"] --> T["Triage and declare"]
    T --> M["Mitigate"]
    M --> V["Verify recovery"]
    V --> C["Close and hand over"]
    C --> P["Postmortem"]
```

### Severity

Define levels in advance by user impact, for example:

| Level | Example | Response |
|---|---|---|
| SEV1 | Core service down, data at risk | All needed people, leadership informed |
| SEV2 | Major feature degraded | Team plus incident lead |
| SEV3 | Minor or limited impact | Owner in working hours |

Declare high when unsure; lowering it later costs little.

### Roles

- **Incident commander:** decides, delegates and keeps the picture.
- **Operations:** the only ones changing production.
- **Communications:** updates users, support and leaders.
- **Scribe:** keeps the timeline.

The commander should avoid debugging. Hand the role over explicitly: "you are now commander", and hear it accepted.

## The first fifteen minutes

1. Acknowledge and check the impact is real.
2. Declare, open one channel and name the roles.
3. Ask **what changed**: deploys, configuration, flags, traffic, dependencies.
4. Choose a mitigation: roll back, disable, shift traffic, add capacity, shed load.
5. Send the first update.

### Choosing a mitigation

Prefer fast and reversible. Consider what it could break: failing over to a replica that lags loses data. Keep evidence, such as logs or a sick instance, if that does not delay recovery.

### Communication

State impact, what is known, what is being done and when the next update comes. Send it on time even with nothing new.

### Closing

Confirm with user-facing metrics, watch for a while, record any temporary fixes and assign the review.

## Hands-on lab

Goal: run a small tabletop drill and measure its stages.

You need Python 3 and ideally a colleague.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > timeline.py <<'EOF'
from datetime import datetime

events = {
    "started": "14:00", "detected": "14:09", "acknowledged": "14:14",
    "declared": "14:25", "mitigated": "14:41", "resolved": "15:30",
}
at = {k: datetime.strptime(v, "%H:%M") for k, v in events.items()}
minutes = lambda a, b: int((at[b] - at[a]).total_seconds() // 60)

for label, a, b in (("time to detect", "started", "detected"),
                    ("time to acknowledge", "detected", "acknowledged"),
                    ("acknowledge to declare", "acknowledged", "declared"),
                    ("time to mitigate", "started", "mitigated"),
                    ("time to resolve", "started", "resolved")):
    print(f"{label:24} {minutes(a, b):3} min")
EOF
python3 timeline.py
```

Expected: detection took 9 minutes, declaring took another 11 after acknowledgement and users were affected for 41 minutes before mitigation.

Now the drill. Read this aloud and answer in five minutes: "Checkout errors are at 15% since a release ten minutes ago. The release included a database migration." Name your severity, roles, first action, the risk of rolling back and your first update.

### Break it

- The person who knows the database cannot be reached. Who decides?
- Rollback fails. What is your next move?
- Two unrelated alerts fire during the incident. Who looks?

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Troubleshooting

| Problem | Likely cause | Fix |
|---|---|---|
| Conflicting changes | No single operations role | Announce before acting |
| Leaders interrupting | No updates | Fixed rhythm, communications lead |
| Slow to declare | Fear of false alarm | Make declaring cheap |
| Long diagnosis | Looking for cause first | Mitigate first |
| Knowledge lost | No timeline | Scribe or channel discipline |

## Production notes

- Keep runbooks linked from alerts.
- Practise with drills, including new people.
- Make sure the tools work when production does not.
- Give responders rest after long incidents.

## Interview questions

### Basic

1. What does an incident commander do?
2. Mitigate or diagnose first?

### Intermediate

3. How do you set severity?
4. What goes in a status update?

### Senior and staff

5. How would you introduce incident management to a team with none?
6. How do you run an incident across several teams?

### Scenario

7. "The site is slow. You are on call." Talk me through it.

## Answer outlines

### 1. Commander

Coordinates, assigns, decides and keeps communication flowing.

### 2. Order

Mitigate, while preserving evidence where cheap.

### 3. Severity

By user and business impact, using written levels.

### 4. Update

Impact, knowns, actions and next update time.

### 5. Introduce

Simple severity levels, one commander role, a template, drills and blameless reviews; grow from real incidents.

### 6. Several teams

One commander, a lead per team, a shared timeline and clear interfaces.

### 7. Slow

Define slow and who is affected, check golden signals and recent changes, narrow by dependency, mitigate and communicate.

## Quick recall

- Declare early.
- One commander.
- Mitigate first.
- Announce changes.
- Update on time.

Review these after 1, 3, 7, 21 and 60 days:

1. The four roles?
2. Five mitigations?
3. Why should the commander not debug?
4. What makes a good update?
5. When is it over?

## Wrapping up and further reading

Structure is what lets good engineers think clearly when the pressure is on. Practise it before you need it.

Further reading:

- [Google SRE book: managing incidents](https://sre.google/sre-book/managing-incidents/)
- [Google SRE workbook: incident response](https://sre.google/workbook/incident-response/)
- [PagerDuty incident response guide](https://response.pagerduty.com/)
