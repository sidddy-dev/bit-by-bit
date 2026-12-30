---
title: "Transactions and isolation levels"
date: 2026-12-29
tags: databases, transactions, postgresql, concurrency, interview
---

Two doctors are on call. Each checks that the other is still on duty, then signs off. Both transactions succeed, and nobody is on call. Every statement was correct, so what failed?

The short answer: a transaction makes a group of changes **all or nothing**, but **how much concurrent transactions see of each other** depends on the isolation level. Weaker levels are faster and allow anomalies that the application must prevent itself.

## Why it matters

Lost updates and double bookings come from here. Interviewers ask you to name anomalies, pick a level and explain MVCC and locks.

This builds on [indexing](Storage-Engines-and-Indexing.md) and [concurrency problems](../Software%20Engineering/Algorithms/Concurrency-Problems.md).

## The pieces involved

**ACID:** atomic (all or nothing), consistent (rules hold), isolated (concurrency controlled) and durable (committed data survives).

A lost update, step by step:

```mermaid
sequenceDiagram
    participant A as Transaction A
    participant D as Balance = 100
    participant B as Transaction B
    A->>D: read 100
    B->>D: read 100
    A->>D: write 100 - 30 = 70
    B->>D: write 100 - 50 = 50
    Note over D: A's withdrawal is gone
```

| Anomaly | Meaning |
|---|---|
| Dirty read | Seeing uncommitted data |
| Non-repeatable read | A row changes between two reads |
| Phantom | New rows appear for the same query |
| Lost update | One write silently overwrites another |
| Write skew | Each reads a shared condition, then writes different rows |

| Level (PostgreSQL behaviour) | Behaviour |
|---|---|
| Read committed (default) | Each statement sees data committed before it began |
| Repeatable read | One snapshot for the transaction; conflicting updates fail |
| Serializable | Result equals some one-at-a-time order, or a transaction fails |

The SQL standard permits more than some databases do, and names differ between products. Check your own database.

### MVCC and locks

Multi-version concurrency control keeps older row versions, so readers do not block writers. Old versions must be cleaned up (vacuum). Writers to the same row still wait, and two transactions waiting on each other form a **deadlock**, which the database breaks by aborting one.

## Preventing the problems

- Do it in one statement: `set balance = balance - 10`.
- Lock what you read: `select ... for update`.
- Check a version column (optimistic).
- Add constraints, such as unique keys.
- Use serializable and **retry** failed transactions.

Keep transactions short, and never wait for a user or a network call inside one.

## Hands-on lab

Goal: produce a lost update and write skew, then prevent them.

You need Docker.

```bash
docker run -d --name lab-pg -e POSTGRES_PASSWORD=lab postgres:17-alpine >/dev/null
sql() { docker exec -i lab-pg psql -U postgres -qAt "$@"; }
until docker exec lab-pg pg_isready -h 127.0.0.1 -U postgres >/dev/null 2>&1; do sleep 1; done

sql -c "create table account (balance int); create table doctor (name text, on_call boolean)"

withdraw() {
  sql <<EOF
begin;
select balance from account \gset
select pg_sleep(1) \g /dev/null
update account set balance = :balance - $1;
commit;
EOF
}
sql -c "insert into account values (100)"
withdraw 30 & withdraw 50 & wait
echo "read then write: balance is $(sql -c 'select balance from account'), should be 20"

sql -c "update account set balance = 100"
for amount in 30 50; do
  sql -c "begin; select pg_sleep(1); update account set balance = balance - $amount; commit" >/dev/null &
done
wait
echo "one statement:   balance is $(sql -c 'select balance from account')"

sign_off() {
  sql <<EOF 2>&1 | grep -o 'could not serialize access' | head -1
begin isolation level $2;
select count(*) as n from doctor where on_call \gset
select pg_sleep(1) \g /dev/null
update doctor set on_call = false where name = '$1' and :n >= 2;
commit;
EOF
}
sql -c "insert into doctor values ('asha', true), ('ben', true)"
for level in "repeatable read" "serializable"; do
  sql -c "update doctor set on_call = true"
  sign_off asha "$level" & sign_off ben "$level" & wait
  echo "$level: $(sql -c 'select count(*) from doctor where on_call') still on call"
done
```

Expected: reading and then writing loses one withdrawal, leaving 50 or 70. Updating in one statement leaves 20. Under repeatable read both doctors sign off, leaving none. Under serializable one gets `could not serialize access` and one stays on call.

### Break it

- Add `for update` to the balance read and run the first test again.
- Retry the failed sign off and see what the retry decides.
- Make two transactions update two rows in opposite order and read the deadlock error.

### Clean up

```bash
docker rm -f -v lab-pg
```

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Queries waiting | Lock held by a long transaction | Find the blocker, shorten it |
| Table bloat | Old snapshot held open | End idle transactions |
| Serialization failures | Expected under contention | Retry with backoff |
| Deadlocks | Different lock order | Lock in a fixed order |

## Production notes

- Set statement, lock and idle-in-transaction timeouts.
- Make retries idempotent.
- Monitor long transactions.
- Test concurrency, not only single requests.

## Interview questions

### Basic

1. What does ACID stand for?
2. What is a transaction?

### Intermediate

3. Name the isolation anomalies.
4. Optimistic or pessimistic locking?

### Senior and staff

5. Explain MVCC.
6. How do you keep consistency across two services?

### Scenario

7. Two customers bought the last seat. How did it happen and how do you stop it?

## Answer outlines

### 1. ACID

Atomicity, consistency, isolation, durability.

### 2. Transaction

A unit of work that commits or rolls back as a whole.

### 3. Anomalies

Dirty and non-repeatable reads, phantoms, lost updates, write skew.

### 4. Locking

Lock first when conflicts are likely; check versions at commit when rare.

### 5. MVCC

Each transaction reads versions visible to its snapshot, and writers create new versions.

### 6. Two services

A local transaction with an outbox, idempotent consumers and compensating actions (saga); avoid distributed two-phase commit where possible.

### 7. Last seat

Check then act across transactions. Use a unique constraint or an atomic conditional update and handle the failure.

## Quick recall

- Default is often read committed.
- One statement beats read then write.
- Write skew needs serializable or a lock.
- Retry serialization failures.
- Keep transactions short.

Review these after 1, 3, 7, 21 and 60 days:

1. What is a lost update?
2. How does write skew differ?
3. What does `for update` do?
4. Why does MVCC need cleanup?
5. What is the outbox pattern for?

## Wrapping up and further reading

For every "check, then change", ask what happens if two run at once.

Further reading:

- [PostgreSQL: transaction isolation](https://www.postgresql.org/docs/current/transaction-iso.html)
- [PostgreSQL: explicit locking](https://www.postgresql.org/docs/current/explicit-locking.html)
- [Martin Kleppmann's Hermitage: isolation levels tested](https://github.com/ept/hermitage)
