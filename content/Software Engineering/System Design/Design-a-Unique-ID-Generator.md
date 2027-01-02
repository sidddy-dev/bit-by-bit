---
title: "Design a unique ID generator"
date: 2027-01-02
tags: system-design, distributed-systems, identifiers, interview
---

One database used to hand out IDs 1, 2, 3. Now you have many servers writing orders, and they must not collide or wait for each other. How do you generate unique IDs across many machines?

The short answer: give each machine its own part of the ID space. A common design packs the time, a machine number and a counter into 64 bits, so each machine makes IDs alone, and they sort roughly by time.

## Why it matters

It is a short, popular warm-up that quickly shows how you think about coordination and clocks. The same choice sits behind most primary keys.

This builds on [estimation](Back-of-the-Envelope-Estimation.md) and [distributed systems fundamentals](../Distributed%20Systems/Distributed-Systems-Fundamentals.md).

## Requirements

Ask, then state your assumptions:

- **Unique** across all machines, forever.
- **Size:** fits in 64 bits.
- **Order:** roughly by creation time. Strict order is a much harder problem.
- **Rate:** say 100,000 IDs a second in total.
- **Availability:** no central service call for every ID.

## The options

| Approach | How | Problem |
|---|---|---|
| Database auto-increment | One counter | One writer, one point of failure |
| Step by server number | Server 1 uses 1, 4, 7 | Hard to add servers |
| Ranges from a database | Each server takes a block of 1,000 | Gaps and only loose order |
| UUID version 4 | 122 random bits | 128 bits, not ordered, poor index locality |
| UUID version 7 | 48-bit time, then random bits | 128 bits, ordered by millisecond |
| Snowflake | Time, machine and counter | Needs machine numbers and sane clocks |

A UUID is a 128-bit identifier that any machine can make alone. If 128 bits is acceptable, UUID version 7 is often the simplest good answer, and you should say so. Random version 4 IDs scatter new rows across a B-tree index, which makes inserts more costly.

## The high-level design

```mermaid
flowchart LR
    C["Coordinator: assigns machine numbers at start-up"] --> S1["Service with ID library, machine 1"]
    C --> S2["Service with ID library, machine 2"]
    S1 --> D[("Database")]
    S2 --> D
```

The generator is a library inside each service, not a service you call. Coordination happens once, when a process starts.

## The Snowflake layout

```text
| 1 bit  |        41 bits         |  10 bits   |  12 bits  |
| unused | milliseconds since an  | machine    | sequence  |
|        | epoch you choose       | number     | number    |
```

- 41 bits of milliseconds last about 69 years.
- 10 bits give 1,024 machines.
- 12 bits give 4,096 IDs in each millisecond per machine, about 4 million a second.

Because the time is in the highest bits, a larger ID was usually made later. The widths are a choice: fewer machines can mean more IDs per millisecond.

## Deep dive 1: machine numbers

Two processes with the same number at the same moment will produce duplicates. Ways to hand numbers out:

- Fixed configuration, which is simple and easy to get wrong.
- The ordinal of a Kubernetes StatefulSet pod, if one set is the only user.
- A lease in etcd or ZooKeeper, which expires if the process dies.

With a lease, the process must stop generating when it cannot renew it.

## Deep dive 2: clocks go backwards

Clock correction can move a machine's time back. A generator that trusts the clock then repeats a time it has used.

| Choice | Effect |
|---|---|
| Refuse until the clock catches up | Safe, briefly unavailable |
| Wait, if the step is tiny | Safe, adds latency |
| Keep using the last time and count on | Stays up, drifts from real time |

Configure time synchronisation to adjust the clock gradually. Also keep the last used time, so that a restart cannot go back.

## Things people forget

- Order is only rough across machines, because their clocks differ a little.
- IDs reveal when something was made and can be guessed. Never use one as a secret.
- JavaScript numbers are exact only up to 2^53, so send 64-bit IDs as strings in JSON.

## A real incident: Cloudflare and the leap second

At midnight UTC on 1 January 2017, a value inside Cloudflare's DNS software went negative, because the code assumed that time could not go backwards. The negative number later made part of the software panic. Cloudflare reports that at the peak about 0.2% of DNS queries and less than 1% of HTTP requests were affected, and that the fix reached all machines by 06:45 UTC.

It was not an ID generator. The lesson is the same: do not assume that wall-clock time only moves forward.

## Hands-on lab

Goal: build a generator, prove it makes no duplicates, then break it with a clock step.

You need Python 3.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > ids.py <<'EOF'
import threading, time

EPOCH = 1_700_000_000_000

class Snowflake:
    def __init__(self, machine, clock=lambda: int(time.time() * 1000), safe=True):
        self.machine, self.clock, self.safe = machine, clock, safe
        self.last, self.seq, self.lock = -1, 0, threading.Lock()

    def next_id(self):
        with self.lock:
            now = self.clock()
            if now < self.last and self.safe:
                raise RuntimeError(f"clock moved back {self.last - now} ms")
            if now == self.last:
                self.seq = (self.seq + 1) & 0xFFF
                if self.seq == 0:
                    while now <= self.last:
                        now = self.clock()
            else:
                self.seq = 0
            self.last = now
            return ((now - EPOCH) << 22) | (self.machine << 12) | self.seq

def run(machine, out):
    gen = Snowflake(machine)
    out.extend(gen.next_id() for _ in range(20_000))

results = []
threads = [threading.Thread(target=run, args=(m, results)) for m in range(4)]
for t in threads: t.start()
for t in threads: t.join()
print("generated", len(results), "unique", len(set(results)))

def with_clock_step(safe):
    times = iter([EPOCH + 5000, EPOCH + 5001, EPOCH + 5000, EPOCH + 5001])
    gen = Snowflake(1, clock=lambda: next(times), safe=safe)
    made = []
    try:
        for _ in range(4):
            made.append(gen.next_id())
    except RuntimeError as error:
        print("safe generator refused:", error)
    print(f"safe={safe}: {len(made)} ids, {len(made) - len(set(made))} duplicates")

with_clock_step(safe=False)
with_clock_step(safe=True)
EOF
python3 ids.py
```

Expected: 80,000 unique IDs. The unsafe generator produces 2 duplicates when the clock steps back. The safe one refuses.

### Break it

- Give two threads the same machine number and count the duplicates.
- Change the safe generator to wait when the step is under 5 ms.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Interview questions

### Basic

1. Why not use one database counter?
2. What is a UUID?

### Intermediate

3. Why put the time first?
4. Why can random IDs slow down inserts?

### Senior and staff

5. How do you assign machine numbers safely?
6. What happens when the clock moves back?

### Scenario

7. Two orders have the same ID in production. How could that happen?

## Answer outlines

### 1. One counter

It limits write throughput and availability.

### 2. UUID

A 128-bit identifier made without coordination.

### 3. Time first

IDs then sort by creation time, roughly, and index inserts stay close together.

### 4. Random IDs

Inserts land all over the index, so more pages are read and written.

### 5. Machine numbers

Leases that expire, and stop generating when the lease is lost.

### 6. Clock

Refuse, wait or continue from the last time, and say which you choose and why.

### 7. Duplicates

Two processes shared a machine number, a clock went back, or a restart forgot the last time.

## Quick recall

- 41 bits time, 10 machine, 12 sequence.
- Coordinate at start-up, not per ID.
- Clocks can step back.
- UUID version 7 if 128 bits is fine.

Review after 1, 3, 7, 21 and 60 days:

1. How many IDs per millisecond per machine?
2. Two causes of duplicates?
3. Why send IDs as strings?

## Wrapping up and further reading

The interesting part is not the bit layout. It is what you do when two machines think they are the same one, or when time is wrong.

Further reading:

- [Twitter Snowflake (archived README)](https://github.com/twitter-archive/snowflake/tree/snowflake-2010)
- [RFC 9562: UUIDs](https://www.rfc-editor.org/rfc/rfc9562.html)
- [Cloudflare: how the leap second affected DNS](https://blog.cloudflare.com/how-and-why-the-leap-second-affected-cloudflare-dns/)
