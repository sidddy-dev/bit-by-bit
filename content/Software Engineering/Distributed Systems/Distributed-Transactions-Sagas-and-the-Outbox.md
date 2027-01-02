---
title: "Distributed transactions: two-phase commit, sagas and the outbox"
date: 2027-01-02
tags: distributed-systems, transactions, saga, outbox, interview
---

Placing an order means saving it, taking payment, reserving stock and sending an email, each owned by a different service. The payment succeeds and the stock service is down. How do you keep them all consistent?

The short answer: you usually cannot have one transaction across services. Make each step a local transaction, publish its events reliably with an outbox, undo finished steps with compensating actions, and make every step safe to repeat.

## Why it matters

Almost every design with more than one database meets this: payments, orders, bookings and notifications. "Use a transaction" is the answer interviewers are waiting to challenge.

This builds on [transactions and isolation](../../Databases/Transactions-and-Isolation-Levels.md) and [queues and delivery semantics](Queues-Streams-and-Delivery-Semantics.md).

## The dual write problem

```text
save order in database      -> succeeds
publish "order created"     -> process crashes here
```

The order exists and nobody hears of it. Swapping the two lines publishes an event for an order that may not be saved. Two systems cannot be updated together just by calling one after the other.

## The choices

| Approach | Idea | Cost |
|---|---|---|
| Two-phase commit | A coordinator asks everyone to prepare, then to commit | Holds locks; stuck if the coordinator fails |
| Saga | A chain of local transactions with compensating actions | Other requests can see halfway states |
| Outbox | Write the data and the event in one local transaction | Events arrive later and maybe twice |

Sagas and the outbox work together: the saga is the business flow, the outbox is how each step reliably says it happened.

## Two-phase commit

```mermaid
sequenceDiagram
    participant C as Coordinator
    participant A as Database A
    participant B as Database B
    C->>A: prepare
    C->>B: prepare
    A-->>C: yes
    B-->>C: yes
    C->>A: commit
    C->>B: commit
```

After saying yes, a participant cannot decide alone. If the coordinator disappears, it waits while holding its locks. It is used inside some databases, but is a poor fit between independent services.

## Sagas

```mermaid
flowchart LR
    O["Create order"] --> P["Take payment"]
    P --> S["Reserve stock"]
    S --> C["Confirm order"]
    S -- fails --> R["Refund payment"]
    R --> X["Cancel order"]
```

A compensating action is not a rollback. A refund is a new event the customer can see, and an email cannot be unsent. So order the steps with care:

1. Put steps that can be undone first.
2. Then the step that commits you, called the pivot.
3. After it, only steps that can be retried until they succeed.

There are two ways to drive a saga:

| Style | How | Good and bad |
|---|---|---|
| Choreography | Each service reacts to the previous event | Loose, but the flow is hard to see |
| Orchestration | One component tells each service what to do | Easy to follow and monitor; must be reliable itself |

A workflow engine such as Temporal is one way to build an orchestrator.

Because others can see halfway states, mark them, for example an order with status `pending`, and do not let other actions treat it as confirmed.

## The outbox

```mermaid
flowchart LR
    A["Service"] -->|one transaction| D[("Orders table + outbox table")]
    R["Relay"] -->|reads unsent rows| D
    R -->|publishes| Q["Queue"]
    Q --> C["Consumer with an inbox table"]
```

The order and the event are written together, so both exist or neither does. A relay publishes the rows, either by polling or by reading the database's change log, which is called change data capture.

The relay can publish and then crash before marking the row, so the event can arrive twice. The consumer records each event ID in an inbox table, in the same transaction as its own change, and ignores repeats.

## Calls to outside services

A payment provider cannot join your transaction. Send an idempotency key, a value that tells it that a repeat is the same request. After a timeout you do not know whether the charge happened, so ask or retry with the same key. Never retry with a new one.

## Common mistakes

| Wrong | Right |
|---|---|
| Publish after commit and hope | Outbox |
| Assume messages arrive once | Record processed IDs |
| Compensations that can fail and are forgotten | Retry them, and alert when they cannot finish |
| Treating a timeout as failure | It is unknown: check before undoing |

## Hands-on lab

Goal: lose an event with a dual write, fix it with an outbox, survive a duplicate and compensate a failed step.

You need Python 3.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > saga.py <<'EOF'
import sqlite3

db = sqlite3.connect(":memory:")
db.executescript("""
CREATE TABLE orders (id INTEGER PRIMARY KEY, status TEXT);
CREATE TABLE outbox (id INTEGER PRIMARY KEY, order_id INTEGER, sent INTEGER DEFAULT 0);
CREATE TABLE inbox (event_id INTEGER PRIMARY KEY);
CREATE TABLE stock (item TEXT PRIMARY KEY, reserved INTEGER);
INSERT INTO stock VALUES ('book', 0);
""")
queue = []

def dual_write(order, crash):
    with db:
        db.execute("INSERT INTO orders VALUES (?, 'pending')", (order,))
    if not crash:
        queue.append(order)

def outbox_write(order):
    with db:
        db.execute("INSERT INTO orders VALUES (?, 'pending')", (order,))
        db.execute("INSERT INTO outbox (order_id) VALUES (?)", (order,))

def relay(crash_before_marking):
    for event, order in db.execute("SELECT id, order_id FROM outbox WHERE sent = 0").fetchall():
        queue.append((event, order))
        if crash_before_marking:
            return
        with db:
            db.execute("UPDATE outbox SET sent = 1 WHERE id = ?", (event,))

def consume(event, dedup):
    with db:
        if dedup:
            fresh = db.execute("INSERT OR IGNORE INTO inbox VALUES (?)", (event,)).rowcount
            if not fresh:
                return
        db.execute("UPDATE stock SET reserved = reserved + 1")

dual_write(1, crash=True)
saved = db.execute("SELECT count(*) FROM orders").fetchone()[0]
print(f"dual write: orders saved {saved}, events published {len(queue)}")

queue.clear()
outbox_write(2)
relay(crash_before_marking=True)
relay(crash_before_marking=False)
print("outbox: events delivered", len(queue))

for dedup in (False, True):
    with db:
        db.execute("UPDATE stock SET reserved = 0")
        db.execute("DELETE FROM inbox")
    for event, _ in queue:
        consume(event, dedup)
    print(f"dedup={dedup}: reserved {db.execute('SELECT reserved FROM stock').fetchone()[0]}")

def saga(stock_available):
    done = []
    steps = [("payment", True, "refund"), ("stock", stock_available, "release")]
    for name, ok, undo in steps:
        if not ok:
            for action in reversed(done):
                print("  compensate:", action)
            return "cancelled"
        done.append(undo)
    return "confirmed"

print("saga with stock:", saga(True))
print("saga without stock:", saga(False))
EOF
python3 saga.py
```

Expected: the dual write saves an order with no event. The outbox delivers the event twice. Without deduplication stock is reserved twice, with it once. The failed saga refunds the payment.

### Break it

- Move the inbox insert into its own transaction and crash between the two.
- Make the refund fail and decide what the system should record.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## A practice scenario

This story is hypothetical.

Customers are charged but some orders stay unconfirmed. The stock service was restarted during a busy hour. Payment events had been published straight after commit, and some were lost. The team adds an outbox, makes the stock step safe to repeat, and adds an alert for orders that stay `pending` too long.

## Running it

Watch the age of the oldest unsent outbox row, sagas stuck in a halfway state, compensation failures and duplicate rates. Clean old outbox and inbox rows, keeping inbox rows longer than any message can be redelivered.

## Interview questions

### Basic

1. What is the dual write problem?
2. What is a compensating action?

### Intermediate

3. Why is two-phase commit rare between services?
4. Why does the outbox still need idempotent consumers?

### Senior and staff

5. Design the order flow with payment and stock.
6. Choreography or orchestration?

### Scenario

7. The payment call timed out. What do you do?

## Answer outlines

### 1. Dual write

Two systems updated one after the other can end up disagreeing after a crash.

### 2. Compensation

A new action that makes up for a finished step.

### 3. Two-phase commit

It blocks and holds locks, and every participant must support it and be available.

### 4. Idempotency

The relay may publish the same row twice.

### 5. Order flow

Pending order and outbox, reserve stock, take payment as the pivot, confirm, with release and refund paths.

### 6. Style

Choreography for short flows; orchestration when you need to see and control the state.

### 7. Timeout

Unknown result: query the provider or retry with the same idempotency key.

## Quick recall

- No transaction across services.
- Outbox for reliable publishing.
- Inbox for repeats.
- Compensate, do not roll back.
- A timeout means unknown.

Review after 1, 3, 7, 21 and 60 days:

1. Why can the outbox deliver twice?
2. What is the pivot step?
3. What does a participant do if the coordinator dies after prepare?

## Wrapping up and further reading

Design for the moment between two steps. Say what is saved, what is visible and what happens next if the process dies right there.

Further reading:

- [AWS: saga pattern](https://docs.aws.amazon.com/prescriptive-guidance/latest/cloud-design-patterns/saga.html)
- [AWS: transactional outbox pattern](https://docs.aws.amazon.com/prescriptive-guidance/latest/cloud-design-patterns/transactional-outbox.html)
- [Debezium: outbox event router](https://debezium.io/documentation/reference/stable/transformations/outbox-event-router.html)
