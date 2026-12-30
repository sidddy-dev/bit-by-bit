---
title: "Design a notification system"
date: 2026-12-29
tags: system-design, queues, messaging, reliability, interview
---

"Send the user a notification" sounds like one line of code. Then marketing sends a campaign to ten million people, a login code waits behind it for twenty minutes, the email provider slows down and some users receive the same message three times. What should the system have looked like?

The short answer is a pipeline: accept a request once, check what the user wants, put work on separate queues by channel and urgency, let workers call providers with retries and deduplication and record what happened to every message.

## Why it matters

It is a popular design question because it covers queues, fan-out, third party failures, idempotency and user preferences. It is also close to alerting systems that SREs run.

This builds on [scalability building blocks](Scalability-Building-Blocks.md), [rate limiting](Design-a-Rate-Limiter.md) and [reliable API clients](../../Programming/Patterns/Writing-Reliable-API-Clients.md).

## Step 1: requirements

| Question | Assumption used here |
|---|---|
| Channels? | Push, email, SMS and in-app |
| Who sends? | Internal services, through one API |
| Kinds? | Transactional, such as a login code, and bulk, such as a campaign |
| Preferences? | Users choose channels and categories, and can opt out |
| Scheduling? | Send later, and respect quiet hours in the user's time zone |
| Tracking? | Accepted, sent, delivered or failed |

Quality targets: a login code leaves within 5 seconds at the 99th percentile; bulk messages within an hour; no accepted message is lost; duplicates are rare.

Out of scope: writing the content and building the mobile apps.

## Step 2: estimates

Assume 10 million daily active users and 5 notifications each a day.

| Quantity | Calculation | Result |
|---|---|---|
| Messages a day | 10M × 5 | 50 million |
| Average rate | 50M ÷ 86,400 | About 580 a second |
| Campaign burst | 10M users in 1 hour | About 2,800 a second |
| Status records | 50M × 500 bytes | 25 GB a day |

The average is modest. The bursts, and slow providers, set the design. Status history needs a retention period.

## Step 3: API and data

```text
POST /v1/notifications
  Idempotency-Key: order-8812-shipped
  {
    "recipient": "user_123",
    "template": "order_shipped",
    "data": {"order": "8812"},
    "category": "orders",
    "priority": "normal",
    "send_at": null
  }
  -> 202 {"id": "ntf_01"}

GET /v1/notifications/{id}
```

The answer is 202, accepted, not sent. The caller names a template and data, so content, languages and channel formats are managed centrally.

| Data | Holds |
|---|---|
| Preferences | Per user and category: allowed channels, quiet hours, time zone |
| Devices | Push tokens, email address, phone number |
| Templates | Versioned text per channel and language |
| Notifications | Request, status and attempts, keyed by ID |

## Step 4: high-level design

```mermaid
flowchart LR
    S["Internal services"] --> API["Notification API"]
    API --> DB["Request and status store"]
    API --> Q["Intake queue"]
    Q --> R["Router: preferences, template, channels"]
    R --> QP["Push queues"]
    R --> QE["Email queues"]
    R --> QS["SMS queues"]
    QP --> WP["Push workers"] --> PP["Apple and Google push services"]
    QE --> WE["Email workers"] --> PE["Email provider"]
    QS --> WS["SMS workers"] --> PS["SMS provider"]
    PE -->|"delivery callbacks"| DB
```

1. The API authenticates the caller, checks the idempotency key, stores the request and queues it.
2. The router looks up preferences, drops what the user opted out of, picks channels and renders the template.
3. Each channel has its own queues and workers.
4. Workers call the provider and record the result.
5. Providers later report delivery or bounces through callbacks.

## Deep dive 1: not losing messages

Saving to the database and publishing to a queue are two actions. A crash between them loses or duplicates work. The **outbox** pattern writes the request and an "to be published" row in one transaction, and a separate process publishes those rows.

Workers acknowledge a queue message only after the outcome is recorded. If a worker dies, the message is delivered again. That is **at-least-once** delivery, so duplicates are possible and must be handled.

## Deep dive 2: not sending twice

Deduplicate at two points:

- **At intake:** the caller's idempotency key, so a retried request creates one notification.
- **At send:** a key of notification, channel and recipient, claimed before calling the provider.

```mermaid
sequenceDiagram
    participant W as Worker
    participant S as Store
    participant P as Provider
    W->>S: claim send key
    S->>W: claimed
    W->>P: send
    P--xW: timeout
    Note over W,P: sent or not? unknown
```

If the call times out, you cannot know whether it was sent. Pass an idempotency key to the provider if it supports one. If not, choose: retry and risk a duplicate, or do not and risk losing it. A login code is better sent twice. A payment reminder may be better checked first. Exactly once delivery to a person is not something you can promise.

## Deep dive 3: priority and fairness

One shared queue lets a campaign delay a login code.

- Separate queues per priority, with reserved workers for urgent traffic.
- A rate limit per provider, matching what it accepts.
- A limit per user, so that a faulty service cannot send hundreds of messages.
- Collapse or batch related events, such as "5 new comments".

## Deep dive 4: provider failures

- Short timeouts, then retries with backoff and jitter.
- A circuit breaker per provider.
- A second provider for important channels, for example SMS.
- After the maximum attempts, move to a **dead letter queue** with the reason, alert and allow replay.
- Sort errors: a bad address or an unregistered push token is permanent. Remove the token. Do not retry.
- Expire stale messages. A login code that is ten minutes old should be dropped, not delivered.

Switching channel is also possible: if push fails for an urgent message, send an SMS.

## Deep dive 5: campaigns and scheduling

Do not build ten million messages in one request. Store the campaign and its audience, then have a fan-out job page through the audience and enqueue batches, saving its position so that it can resume. Allow pause and cancel.

For "send later", keep due times in a store indexed by time, and have a scheduler move due items to the queues. Quiet hours are evaluated in the recipient's time zone, and urgent categories may override them.

## Preferences, privacy and safety

- Check preferences at send time, not only when scheduled.
- Make unsubscribing easy. Many places require it by law for marketing.
- Do not put secrets or sensitive details in message text or logs.
- Protect campaign sending: preview, a test send to a clearly separate audience, approval by a second person for large audiences, and a stop button.

## Bottlenecks and failures

| Failure | Effect | Response |
|---|---|---|
| Provider slow | Queue grows | Timeouts, breaker, second provider |
| Queue backlog | Late messages | Scale workers, shed or expire low priority |
| Preference store down | Cannot decide | Cache, and hold non-urgent sends |
| Status store down | Cannot record | Queue keeps messages until it recovers |
| Poison message | A worker fails repeatedly | Attempt limit, then dead letter queue |
| Bad template | Broken messages at scale | Validate, preview and roll out in steps |

## Trade-offs

| Choice | Gain | Cost |
|---|---|---|
| Queue per channel and priority | Isolation | More things to run |
| At-least-once | Nothing lost | Duplicates to handle |
| Rendering in the router | Simple workers | Larger messages on queues |
| Two providers | Availability | Integration and cost |

## Presenting it in 45 minutes

| Minutes | Do |
|---|---|
| 0 to 5 | Channels, kinds of message and targets |
| 5 to 10 | Volume and bursts |
| 10 to 15 | API and data |
| 15 to 25 | The pipeline, following one message |
| 25 to 40 | Delivery guarantees, priority and provider failure |
| 40 to 45 | Campaign safety, monitoring and trade-offs |

## Common mistakes

### Calling providers from the request

The caller waits, and a provider outage becomes your outage.

### One queue for everything

Bulk traffic starves urgent messages.

### Promising exactly once

Say how you deduplicate and where duplicates can still happen.

### Retrying permanent errors

Invalid addresses hurt your sender reputation.

### Forgetting expiry

Old codes and alerts arrive late and confuse people.

## Hands-on lab

Goal: see why priority queues and deduplication matter, using a small simulation.

You need Python 3.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > notify.py <<'EOF'
import heapq
import random

def simulate(prioritised):
    """One worker sends one message per 10 ms. Return the wait of the login codes."""
    queue, order = [], 0
    arrivals = [(0.0, 1, "campaign")] * 5000 + [(t, 0, "code") for t in (1.0, 5.0, 20.0)]
    arrivals.sort(key=lambda a: a[0])
    now, i, waits = 0.0, 0, []
    while i < len(arrivals) or queue:
        while i < len(arrivals) and arrivals[i][0] <= now:
            at, priority, kind = arrivals[i]
            heapq.heappush(queue, (priority if prioritised else 0, order, at, kind))
            order += 1
            i += 1
        if not queue:
            now = arrivals[i][0]
            continue
        _, _, at, kind = heapq.heappop(queue)
        if kind == "code":
            waits.append(round(now - at, 2))
        now += 0.01
    return waits

def deliver(deduplicate, seed=1):
    """A queue that redelivers 10% of messages."""
    rng, sent, claimed = random.Random(seed), 0, set()
    for message in range(10_000):
        copies = 2 if rng.random() < 0.10 else 1
        for _ in range(copies):
            if deduplicate:
                if message in claimed:
                    continue
                claimed.add(message)
            sent += 1
    return sent

print("one queue, code waits (s):  ", simulate(False))
print("priority, code waits (s):   ", simulate(True))
print("sent without deduplication: ", deliver(False))
print("sent with deduplication:    ", deliver(True))
EOF
python3 notify.py
```

One run printed:

```text
one queue, code waits (s):   [49.0, 45.01, 30.02]
priority, code waits (s):    [0.0, 0.01, 0.0]
sent without deduplication:  11041
sent with deduplication:     10000
```

### Break it

- Add a second stream of urgent messages faster than the worker can send. What happens to the campaign, and how would you prevent starvation?
- Claim the key **after** sending instead of before, and add a crash between the two. What changes?
- Add expiry, so that a code older than 30 seconds is dropped.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## A real incident: the Hawaii false missile alert

On 13 January 2018 a live ballistic missile warning was sent to people in Hawaii during a drill. The [FCC's report](https://docs.fcc.gov/public/attachments/DOC-350119A1.pdf) describes:

- An employee believed the threat was real and sent the live alert.
- Test and live alerts were sent from the same interface with the same login, and a menu listed the test and live options together.
- The confirmation prompt asked only "Are you sure that you want to send this Alert?"
- The software did not require a second person to approve.
- A correction had to be prepared during the incident, and reached phones 38 minutes after the alert.

Design lessons: separate test from production so they cannot be confused, make the confirmation state what will happen and to how many, require two people for high impact sends, and have the cancel and correction paths ready before you need them.

## Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| Duplicates | Redelivery or retried intake | Deduplication keys and acknowledgement timing |
| Late login codes | Shared queue or provider throttling | Queue age by priority |
| Missing messages | Preference, expiry, bounce or lost publish | The status history of that ID |
| Push silently failing | Stale device tokens | Provider error codes |
| Email in spam | Sender reputation or authentication | Bounce and complaint rates |
| Queue grows steadily | Workers or provider too slow | Arrival against send rate |

## What senior and staff answers add

- Define delivery objectives per priority, and measure from request to delivery.
- Monitor the age of the oldest message in each queue, not only its length.
- Make the platform safe to use: quotas per calling team, approvals and audit logs.
- Consider cost per channel, since SMS is far more expensive than push.
- Handle region failure without sending everything twice.

## Likely follow-up questions

### Core

1. Why use queues?
2. How do you respect user preferences?
3. What do you return to the caller?

### Deeper

4. How do you avoid duplicates?
5. The email provider is down for an hour. What happens?
6. How do you stop a campaign delaying urgent messages?

### Senior and staff

7. How would you send 100 million messages in an hour?
8. How do you prevent an accidental mass send?

### Live

9. "Users report receiving the same push notification five times."

## Answer outlines

### 1. Queues

Absorb bursts, decouple the caller from providers and allow retries.

### 2. Preferences

Stored per user and category, checked at send time, with legal opt-outs and quiet hours.

### 3. Response

202 with an ID, and a status endpoint.

### 4. Duplicates

Idempotency key at intake, a claimed send key, provider keys where available and honesty about the timeout case.

### 5. Outage

Breaker opens, messages wait or go to a second provider, urgent ones switch channel, stale ones expire and replay is rate limited on recovery.

### 6. Priority

Separate queues and reserved workers, with a minimum share for bulk so that it is not starved.

### 7. Very large sends

Check provider limits, precompute the audience, partition the fan-out, scale workers, start early and ramp up.

### 8. Accidents

Separate environments, preview with a count, second approval, staged release with a pause between batches and a kill switch.

### 9. Five copies

Find one user's status history. Check caller retries with new keys, redelivery from slow acknowledgement, a visibility timeout shorter than the send, several device tokens for one phone and retries after timeouts.

## Quick recall

- Accept, then process.
- Outbox for the publish.
- At least once, so deduplicate.
- Separate queues by priority.
- Expire stale messages.
- Permanent errors are not retried.
- Guard mass sends.

Review these after 1, 3, 7, 21 and 60 days:

1. What problem does the outbox solve?
2. Where do you deduplicate?
3. What is a dead letter queue?
4. Why can a timeout cause a duplicate?
5. What would you monitor per queue?
6. What made the Hawaii alert possible?

## Wrapping up and further reading

Strong answers follow one message from request to phone and say what happens when each step fails. Then they turn to the human risk: how someone could send the wrong thing to everyone, and what stops them.

Further reading:

- [Microservices.io: transactional outbox](https://microservices.io/patterns/data/transactional-outbox.html)
- [Apple: sending notification requests to APNs](https://developer.apple.com/documentation/usernotifications/sending-notification-requests-to-apns)
- [Firebase Cloud Messaging](https://firebase.google.com/docs/cloud-messaging)
- [FCC report on the Hawaii false alert](https://docs.fcc.gov/public/attachments/DOC-350119A1.pdf)
