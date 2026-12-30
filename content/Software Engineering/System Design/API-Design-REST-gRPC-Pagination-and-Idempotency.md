---
title: "API design: REST, gRPC, pagination, versioning and idempotency"
date: 2026-12-29
tags: system design, api design, rest, grpc, pagination, idempotency, versioning, interview
---

A client creates an order, the connection drops and no reply arrives. It sends the request again. Now there are two orders and two charges. Whose fault is that, the network, the client or the person who designed the API?

The short answer is the design. An API is a promise about what a request means, what comes back and what happens when things go wrong. Good designs assume retries, growing data and old clients, because all three will happen.

## Why it matters

System design interviews usually ask for the API early, and the follow-ups probe it: how do you page through millions of items, change a field without breaking anyone or make a retry safe? At work, a public API is hard to take back once others depend on it.

This builds on [HTTP](../../Networking/HTTP-1.1-HTTP-2-HTTP-3-and-Caching.md), which covers methods and status codes.

## The pieces involved

```mermaid
flowchart LR
    C["Client"] --> G["Gateway: auth, limits, routing"]
    G --> S["Service: validate, authorise, act"]
    S --> D["Data store"]
    S -- "response or error" --> C
```

| Term | Meaning |
|---|---|
| Resource | A thing the API exposes, such as an order |
| Contract | The agreed shape and behaviour |
| Idempotent | Repeating has the same effect as doing it once |
| Cursor | A marker for where the next page starts |
| Breaking change | One that makes a working client fail |

## Designing resources

In a REST style API, the address names a thing and the method says what to do with it.

| Request | Meaning | Success |
|---|---|---|
| `GET /orders` | List orders | 200 |
| `POST /orders` | Create an order | 201 with its address |
| `GET /orders/42` | Read one | 200 |
| `PATCH /orders/42` | Change some fields | 200 |
| `DELETE /orders/42` | Remove | 204 |
| `POST /orders/42/cancel` | An action that is not a plain update | 200 or 202 |

- Use plural nouns and consistent names.
- Nest only where one thing truly belongs to another. Deep paths are hard to change.
- Choose identifiers that do not reveal counts or let people guess others.
- State units and formats, such as `amount_cents` and times with a time zone.

Work that takes a long time should not hold a request open. Reply `202 Accepted` with the address of a job the client can check.

## Responses and errors

Clients write code against your errors, so make them predictable. RFC 9457 defines a standard shape called problem details:

```json
{
  "type": "https://api.example.com/errors/insufficient-funds",
  "title": "Insufficient funds",
  "status": 402,
  "detail": "The balance is 300 cents and the order costs 1250.",
  "request_id": "req_7f3a"
}
```

The `request_id` here is an addition of your own, which the format allows. It lets support find the request in your logs.

- Give a stable code or type that programs can act on, separate from the readable text.
- Say whether it is worth retrying, through the status and `Retry-After`.
- Do not return stack traces, queries or internal names.

## gRPC

gRPC is a framework for calling functions on another machine. You describe messages and methods in a Protocol Buffers file, and tools generate client and server code.

```protobuf
syntax = "proto3";

message GetOrderRequest { string id = 1; }
message Order {
  string id = 1;
  int64 amount_cents = 2;
}

service Orders {
  rpc GetOrder(GetOrderRequest) returns (Order);
  rpc WatchOrders(GetOrderRequest) returns (stream Order);
}
```

It runs over HTTP/2 and sends compact binary messages. There are four kinds of call: one request and one response, a stream from the server, a stream from the client and streams both ways.

Two habits matter. Set a deadline on every call, so work stops when nobody is waiting, and pass it on to the calls you make in turn. And handle status codes by meaning: `UNAVAILABLE` may be worth retrying, `INVALID_ARGUMENT` never is.

The numbers in the file, not the names, identify fields on the wire. That rule drives compatibility, covered below.

## Choosing a style

| | REST over JSON | gRPC | GraphQL |
|---|---|---|---|
| Strength | Simple, readable, works everywhere | Fast, typed, streaming | Client chooses the fields |
| Cost | No enforced contract unless you add one | Harder to read, browsers need gRPC-Web | Caching and query cost are harder |
| Common use | Public APIs | Service to service | Many different user interfaces |

```mermaid
flowchart TD
    Q["Who calls it?"] -->|Outside developers or browsers| R["REST with a written schema"]
    Q -->|Your own services| G["gRPC"]
    Q -->|Many screens needing different shapes| L["Consider GraphQL"]
```

These are defaults, not rules. A team that knows one well may be better served by it.

## Pagination

Never return an unlimited list. Give pages with a maximum size.

### Offset pagination

`?offset=40&limit=20` is easy and lets users jump to a page. It has two problems. The database still reads and discards the skipped rows, so deep pages are slow. And if items are added or removed between requests, everything shifts, so the client sees some twice and misses others.

### Cursor pagination

The server returns a marker for the last item, and the next request asks for items after it.

```sql
SELECT id, created_at, total
FROM orders
WHERE (created_at, id) < (:last_created_at, :last_id)
ORDER BY created_at DESC, id DESC
LIMIT 20;
```

With an index on the same columns, every page costs about the same. The sort must be unique, so add the ID as a tie breaker. Without it, items that share a timestamp can be skipped.

```mermaid
sequenceDiagram
    participant C as Client
    participant A as API
    C->>A: GET /orders?limit=20
    A-->>C: 20 orders and next cursor
    C->>A: GET /orders?limit=20&cursor=abc
    A-->>C: next 20 and a new cursor, or none
```

Make the cursor opaque, an encoded value clients do not read, so you can change what is inside. The price is that nobody can jump to page 50.

| | Offset | Cursor |
|---|---|---|
| Jump to a page | Yes | No |
| Stable while data changes | No | Yes, for items already in order |
| Deep pages | Slow | Steady |

## Idempotency

Networks fail after the work is done and before the reply arrives. The client cannot tell, so it retries. `GET`, `PUT` and `DELETE` are meant to be safe to repeat. `POST` is not, so it needs help.

The client creates a unique key for each intended operation and sends it, commonly in an `Idempotency-Key` header. The server records the key with the result.

```mermaid
sequenceDiagram
    participant C as Client
    participant S as Server
    participant D as Database
    C->>S: POST /payments, key K
    S->>D: in one transaction: save K and make the payment
    S--xC: response lost
    C->>S: POST /payments, key K again
    S->>D: K already used
    S-->>C: the saved result
```

The details decide whether it works:

- Recording the key and doing the work must be one atomic step. Checking first and writing later lets two requests both pass.
- Reject a reused key with a different body.
- Decide what a second request gets while the first is still running, such as `409`.
- Keys expire. Publish for how long. Stripe, for example, may remove them after 24 hours.
- Scope keys to the caller, so one customer cannot see another's result.

When the work happens in another system, you cannot share a transaction. Record your intent first, pass the key on if the other side accepts one and reconcile later.

## Versioning and compatibility

The best version change is one you do not need. Add, do not alter.

| Usually safe | Usually breaking |
|---|---|
| Add an optional request field | Make a field required |
| Add a response field | Remove or rename a field |
| Add an endpoint | Change a type, unit or meaning |
| Accept more values | Return a new value that clients cannot handle |

The last row surprises people: adding a status such as `on_hold` breaks a client that expects only two values. Tell clients to ignore unknown fields and to handle unknown values.

For Protocol Buffers, never change a field's number or reuse one. Mark removed numbers as `reserved`.

When you must break, run both versions side by side, named in the path such as `/v2/` or in a header. Then retire the old one in steps: announce a date, measure who still calls it, contact them, and only then remove it.

```mermaid
flowchart LR
    A["Add the new field or version"] --> B["Move clients across"]
    B --> C["Measure remaining use"]
    C --> D["Remove the old one"]
```

This pattern, expand then contract, works for databases too.

## Limits and protection

- Authenticate the caller, then check on every object that this caller may access it. Missing that second check tops the OWASP list of API risks.
- Limit request rates, body sizes and page sizes. Reply `429` with `Retry-After`. The [rate limiter design](Design-a-Rate-Limiter.md) compares methods.
- Set timeouts on every call you make.
- Validate input at the edge and do not accept fields the caller should not set, such as a price or a role.

## Common mistakes

### Verbs everywhere

Wrong: `/getOrders`, `/createOrder`. Right: nouns, with the method as the verb.

### Returning 200 with an error inside

Clients and monitoring treat it as success.

### Unlimited lists

It works with 50 rows in testing and fails with 5 million.

### Check, then insert

Wrong: look up the idempotency key, and if absent, do the work. Two requests can both find nothing. Right: claim the key with a unique constraint.

### Exposing the database

Returning table rows as they are means every schema change is an API change.

### Retrying without backoff

It turns a slow service into a dead one.

## Hands-on lab

Goal: watch offset pagination repeat and skip items, create a double charge with a race and break a gRPC message format.

Parts 1 and 2 need only Python 3. Part 3 uses Docker. All data is made up.

### Part 1: pagination

Save as `pages.py`:

```python
import sqlite3

db = sqlite3.connect(":memory:")
db.execute("CREATE TABLE orders (id INTEGER PRIMARY KEY, created INTEGER)")
db.executemany("INSERT INTO orders (created) VALUES (?)", [(t,) for t in (1, 2, 3, 4, 5, 5, 5, 6)])

def ids(sql, *args):
    return [row[0] for row in db.execute(sql, args)]

newest = "SELECT id FROM orders ORDER BY created DESC, id DESC LIMIT 3 OFFSET ?"
print("offset page 1:", ids(newest, 0))
db.execute("INSERT INTO orders (created) VALUES (7)")  # a new order arrives
print("offset page 2:", ids(newest, 3))

def walk(condition, key):
    seen, last = [], None
    while True:
        where = f"WHERE {condition}" if last else ""
        rows = db.execute(f"SELECT id, created FROM orders {where} "
                          "ORDER BY created DESC, id DESC LIMIT 2", last or ()).fetchall()
        if not rows:
            return seen
        seen += [row[0] for row in rows]
        last = key(rows[-1])

print("cursor on time only:", walk("created < ?", lambda row: (row[1],)))
print("cursor on time and id:", walk("(created, id) < (?, ?)", lambda row: (row[1], row[0])))
```

Run `python3 pages.py`. Before reading the output, predict which order appears twice. Then find which orders the time-only cursor lost, and why.

### Part 2: retries and a race

Save as `payments.py`:

```python
import sqlite3
import threading
import time

def setup():
    db = sqlite3.connect("payments.db")
    db.executescript("""
        DROP TABLE IF EXISTS keys; DROP TABLE IF EXISTS payments;
        CREATE TABLE keys (key TEXT);
        CREATE TABLE payments (amount INTEGER);
    """)
    db.commit()

def charge_no_key(db, key, amount):
    db.execute("INSERT INTO payments VALUES (?)", (amount,))
    db.commit()

def charge_check_first(db, key, amount):
    if db.execute("SELECT 1 FROM keys WHERE key = ?", (key,)).fetchone():
        return
    time.sleep(0.1)  # the work takes a moment
    db.execute("INSERT INTO keys VALUES (?)", (key,))
    db.execute("INSERT INTO payments VALUES (?)", (amount,))
    db.commit()

def run(charge, parallel):
    def request():
        db = sqlite3.connect("payments.db", timeout=5)
        charge(db, "order-42", 1250)
        db.close()

    threads = [threading.Thread(target=request) for _ in range(2)]
    for thread in threads:
        thread.start()
        if not parallel:
            thread.join()
    for thread in threads:
        thread.join()
    count = sqlite3.connect("payments.db").execute("SELECT COUNT(*) FROM payments").fetchone()[0]
    print(f"{charge.__name__:<20} {'at once' if parallel else 'retry':<8} charges: {count}")

for charge in (charge_no_key, charge_check_first):
    for parallel in (False, True):
        setup()
        run(charge, parallel)
```

Run `python3 payments.py`. The check works for a retry and fails when both requests arrive together.

Now fix it. Change the table to `CREATE TABLE keys (key TEXT PRIMARY KEY)`, add the function below and add it to the final list:

```python
def charge_atomic(db, key, amount):
    try:
        with db:  # one transaction
            db.execute("INSERT INTO keys VALUES (?)", (key,))
            db.execute("INSERT INTO payments VALUES (?)", (amount,))
    except sqlite3.IntegrityError:
        pass  # already done: a real service returns the saved result
```

Delete `payments.db` afterwards.

### Part 3: break a message format

```bash
docker run --rm -it ubuntu:24.04 bash
```

Inside the container:

```bash
apt-get update && apt-get install -y protobuf-compiler
```

```bash
mkdir -p /lab && cd /lab
printf 'syntax = "proto3";\nmessage Payment { string id = 1; int64 amount_cents = 2; }\n' > v1.proto
printf 'syntax = "proto3";\nmessage Payment { string id = 1; int64 amount_cents = 2; string currency = 3; }\n' > v2.proto

echo 'id: "p1" amount_cents: 1250' | protoc --encode=Payment v1.proto > old.bin
echo 'id: "p2" amount_cents: 990 currency: "EUR"' | protoc --encode=Payment v2.proto > new.bin

echo "old reader, new message:"; protoc --decode=Payment v1.proto < new.bin
echo "new reader, old message:"; protoc --decode=Payment v2.proto < old.bin
```

Expected: both work. The old reader shows the field it does not know only by its number, `3`. The new reader sees no currency, so your code must decide what a missing one means.

### Break it

Someone removes `amount_cents` and gives its number to a new field:

```bash
printf 'syntax = "proto3";\nmessage Payment { string id = 1; int64 discount_cents = 2; }\n' > v3.proto
protoc --decode=Payment v3.proto < old.bin
```

Expected: `discount_cents: 1250`. No error anywhere, and a payment has become a discount. Now protect the number:

```bash
printf 'syntax = "proto3";\nmessage Payment { reserved 2; string id = 1; int64 discount_cents = 2; }\n' > v3.proto
protoc --decode=Payment v3.proto < old.bin
```

Expected: the compiler refuses, saying the field uses a reserved number.

### Cleanup

Type `exit` in the container, and delete `pages.py`, `payments.py` and `payments.db`.

## A real incident: Twilio charges cards again and again

Twilio published a post-mortem about 18 July 2013. Times are Pacific.

Background: account balances were kept in a Redis store. Customers with auto-recharge had their card charged when the balance ran low.

What happened: at 1:35 AM the replicas lost their connection to the primary and all asked for a full copy at once. The overloaded primary was restarted, and it read a wrong configuration file. It lost the balance data and came up read-only.

```mermaid
flowchart TD
    B["Balances read as zero"] --> R["Auto-recharge charges the card"]
    R --> W["New balance cannot be saved"]
    W --> B
```

Impact: every billable use triggered another charge, and the result was never recorded. Twilio reported that 1.4% of customers were affected, and some accounts were suspended.

Response: the billing system was taken offline at 4:10. Balances were rebuilt from a separate database that kept its own records. After it returned at 11:58, the problem recurred for another group, and it was taken offline again. Charges were refunded and billing restored in stages.

Prevention: Twilio said it would not charge or suspend if balances were missing or could not be written, and would check against the second database as it went.

Lessons:

- A repeated action is dangerous when nothing records that it happened.
- If you cannot record the result, do not perform the side effect.
- Limit how often an automatic charge or action can repeat for one account.
- Keep an independent record you can reconcile against.

Source: [Twilio: billing incident post-mortem](https://www.twilio.com/en-us/blog/company/communications/billing-incident-post-mortem-breakdown-analysis-and-root-cause-html).

## Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| Duplicate records | Retries without idempotency | Request IDs, client retry settings |
| Items missing or repeated across pages | Offset paging or non-unique sort | Sort columns, cursor |
| Deep pages time out | Large offset or missing index | Query plan |
| Old clients break after a release | A breaking change | Schema diff, client logs |
| gRPC fields show wrong values | Field number reused | History of the proto file |
| `DEADLINE_EXCEEDED` chains | Deadlines too short or not passed on | Traces across services |
| Sudden burst of 429 | A client retrying hard | Calls per key, backoff |

## At scale

### A gateway, but not too much in it

A gateway is a good home for authentication, rate limits, routing and logging. Business rules there make it a bottleneck that every team must change.

### Contracts as code

Keep the schema in version control and check each change automatically for breaking differences. Generate clients from it, and test against the versions your consumers really run.

### Observability

For each route and client version, record rate, errors, latency and payload size. You cannot retire a version safely if you do not know who calls it.

### Trade-offs

| Choice | You gain | You pay |
|---|---|---|
| Coarse endpoints | Fewer round trips | Bigger responses, less reuse |
| Fine endpoints | Flexibility | Chatty clients |
| Synchronous reply | Simple for callers | Callers wait and time out |
| Accept and process later | Absorbs bursts | Callers must check status |
| Long idempotency key retention | Safer late retries | Storage |

## Interview questions

Answer each out loud, writing the requests and responses, before reading the outlines.

### Basic

1. Design the endpoints for a to-do list.
   - Follow-up: what status codes do they return?
2. When would you use gRPC and when REST?

### Intermediate

3. How would you page through a very large feed?
   - Follow-up: items are being added while the user scrolls.
4. Make a "create payment" call safe to retry.
   - Follow-up: two identical requests arrive at the same instant.
5. Which changes to an API are breaking?

### Senior and staff

6. How do you retire version 1 when you do not control the clients?
7. The payment provider you call times out. What do you return, and what do you do next?
8. Design an API for a report that takes ten minutes.

### Live problem

9. "Customers report being charged twice, rarely." Investigate and fix.

## Answer outlines

### 1. To-do endpoints

`GET` and `POST` on `/tasks`, `GET`, `PATCH` and `DELETE` on `/tasks/{id}`. 200, 201, 204, and 400, 401, 403, 404 and 409 for failures. Include paging from the start.

### 2. gRPC or REST

gRPC for internal calls needing speed, typing or streaming. REST for wide reach and easy debugging.

### 3. Feed

Cursor over a unique, indexed sort such as time plus ID, with a page limit and an opaque cursor. New items appear at the top on refresh and do not shift later pages.

### 4. Safe create

Client key per intent, unique constraint, key and effect in one transaction, saved response, reject mismatched body, expiry and caller scoping. The concurrent second request fails the constraint and gets `409` or the saved result.

### 5. Breaking changes

Removing, renaming, retyping, requiring, changing meaning and returning values clients cannot handle.

### 6. Retiring a version

Announce with a date, add deprecation notices, measure by client, reach out, offer help and a migration guide, try short planned outages with notice, then remove.

### 7. Provider timeout

The outcome is unknown, so do not report failure or blindly retry. Mark it pending, return `202`, retry with the same key or query the provider, and reconcile. Tell the customer the truth.

### 8. Ten minute report

`POST /reports` returns `202` and a job address. The job has states, progress, a result link that expires and a way to cancel. Make creation idempotent and offer a webhook or polling with backoff.

### 9. Double charges

Find the pairs and compare request IDs, keys and timing. Common causes are a client retry with a new key, check-then-insert, a retry inside a proxy or queue redelivery. Add the unique constraint, make the key come from the intent, pass it downstream, reconcile and refund.

## Quick recall

- Nouns in paths, verbs in methods.
- Never return an unlimited list.
- Cursor over a unique sort.
- Claim the idempotency key atomically.
- Add, do not alter.
- Never reuse a protobuf field number.
- Unknown outcome is not failure.

Review these after 1, 3, 7, 21 and 60 days:

1. Why can offset paging repeat an item?
2. Why add the ID to the sort?
3. What must happen in one transaction for idempotency?
4. When is adding a value a breaking change?
5. What does `reserved` do?
6. What should a long running request return?
7. Why did Twilio's recharge repeat?

## Wrapping up and further reading

Design for the second attempt, the millionth row and the client you have never met. In an interview, write the request and response, then volunteer what happens on a retry. That one habit shows more experience than a long list of endpoints.

Further reading:

- [RFC 9457: problem details for HTTP APIs](https://www.rfc-editor.org/rfc/rfc9457)
- [Protocol Buffers: proto3 language guide](https://protobuf.dev/programming-guides/proto3/)
- [gRPC: deadlines](https://grpc.io/docs/guides/deadlines/)
- [Google AIP-158: pagination](https://google.aip.dev/158)
- [Stripe: idempotent requests](https://docs.stripe.com/api/idempotent_requests)
- [OWASP: API security top 10](https://owasp.org/API-Security/editions/2023/en/0x11-t10/)
- [Twilio: billing incident post-mortem](https://www.twilio.com/en-us/blog/company/communications/billing-incident-post-mortem-breakdown-analysis-and-root-cause-html)
