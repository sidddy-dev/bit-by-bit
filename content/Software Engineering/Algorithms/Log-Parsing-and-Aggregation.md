---
title: "Operations coding: parsing and aggregating logs"
date: 2026-12-29
tags: algorithms, coding, logs, python, interview
---

"Here is a 50 GB access log. Which ten clients made the most requests, and what was the 99th percentile latency per endpoint?" Reading the file into a list will not survive. How do you write it so that it does?

The short answer: **stream** the file one line at a time, keep only the summaries you need, expect bad lines and say what grows with the input.

## Why it matters

Infrastructure and reliability interviews prefer this over puzzle problems. They watch parsing, error handling, memory use and whether your numbers are right.

This builds on [hashing](Arrays-Strings-and-Hashing.md), [heaps](Heaps-and-Priority-Queues.md) and [shell text processing](../../Linux/Shell-Pipelines-and-Text-Processing.md).

## The pieces involved

```mermaid
flowchart LR
    F["File or stream"] --> P["Parse one line"]
    P -->|bad| B["Count and skip"]
    P -->|good| A["Update summaries"]
    A --> R["Report"]
```

### Ask first

- What is the format? Show me a few lines.
- Can a line be broken or out of order?
- Is the file larger than memory? One file or many?
- Exact answers, or are approximations fine?

## Parsing

Assume lines like this:

```text
2026-12-29T10:00:01Z 10.0.0.5 GET /cart 200 12.5
```

```python
from typing import NamedTuple

class Entry(NamedTuple):
    time: str
    client: str
    method: str
    path: str
    status: int
    ms: float

def parse(lines, errors):
    for line in lines:
        parts = line.split()
        try:
            time, client, method, path, status, ms = parts
            yield Entry(time, client, method, path, int(status), float(ms))
        except ValueError:
            errors.append(line)
```

The generator holds one line at a time. Both a wrong number of fields and a bad number raise `ValueError`. For a huge file, keep a **count** and a few samples of bad lines, not all of them.

## Worked problems

### 1. Count by status and find the top clients (easy)

```python
from collections import Counter
import heapq

def summarise(entries, top=3):
    statuses, clients = Counter(), Counter()
    for e in entries:
        statuses[e.status] += 1
        clients[e.client] += 1
    busiest = heapq.nsmallest(top, clients.items(), key=lambda kv: (-kv[1], kv[0]))
    return statuses, busiest
```

Memory grows with the number of **distinct** clients, not lines. A heap picks the top `k` in `O(n log k)`. The second sort key makes ties predictable.

### 2. Percentile latency per path (medium)

```python
import math
from collections import defaultdict

def percentile(values, p):
    ordered = sorted(values)
    return ordered[max(0, math.ceil(p / 100 * len(ordered)) - 1)]

def p99_by_path(entries):
    samples = defaultdict(list)
    for e in entries:
        samples[e.path].append(e.ms)
    return {path: percentile(values, 99) for path, values in samples.items()}
```

This uses the nearest rank definition; say which you use. It stores every sample, so for large inputs use fixed **histogram buckets** or a sketch such as t-digest.

Never average percentiles from separate files. Merge the samples or buckets first.

### 3. Error rate over a sliding window (medium)

Alert when more than a given share of the last `window` seconds of requests failed.

```python
from collections import deque
from datetime import datetime

def seconds(stamp):
    return datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp()

def alerts(entries, window=60, ratio=0.5, minimum=4):
    recent, failures, firing = deque(), 0, False
    for e in entries:
        now = seconds(e.time)
        failed = e.status >= 500
        recent.append((now, failed))
        failures += failed
        while recent[0][0] <= now - window:
            failures -= recent.popleft()[1]
        high = len(recent) >= minimum and failures / len(recent) > ratio
        if high and not firing:
            yield e.time
        firing = high
```

It assumes time order. The minimum count stops one failure at night reading as 100%. The `firing` flag reports the start of a problem once.

### 4. Merge several sorted logs (medium)

```python
def merge_logs(*sources):
    return heapq.merge(*sources, key=lambda line: line.split(" ", 1)[0])
```

It holds one line per source. Sorting text works for timestamps in the same format and time zone.

### 5. Group requests into sessions (medium)

A client's session ends after a quiet gap.

```python
def sessions(entries, gap=1800):
    last, count = {}, Counter()
    for e in entries:
        now = seconds(e.time)
        if e.client not in last or now - last[e.client] > gap:
            count[e.client] += 1
        last[e.client] = now
    return count
```

## Common mistakes

### Reading the whole file

`file.read()` or `readlines()` on a huge file runs out of memory. Iterate over the file.

### Crashing on one bad line

Real logs have truncated and odd lines.

### `split(" ")`

It produces empty strings for repeated spaces. `split()` does not.

### Ignoring time zones and order

Say what you assume.

### Claiming constant memory

A dictionary keyed by client grows with the number of clients.

## Hands-on lab

Goal: check a Python answer against a shell pipeline.

You need Python 3 and a shell.

```bash
LAB=$(mktemp -d)
cd "$LAB"
python3 - <<'EOF'
import random
random.seed(1)
with open("access.log", "w") as out:
    for i in range(200_000):
        client = f"10.0.0.{int(random.paretovariate(1.2)) % 50}"
        status = 500 if random.random() < 0.02 else 200
        out.write(f"2026-12-29T10:{i // 4000:02d}:{i % 60:02d}Z {client} GET /cart {status} {random.expovariate(1 / 20):.1f}\n")
    out.write("a truncated li\n")
EOF
cat > top.py <<'EOF'
import collections, heapq, sys, tracemalloc

tracemalloc.start()
clients, bad = collections.Counter(), 0
with open(sys.argv[1]) as log:
    for line in log:
        parts = line.split()
        if len(parts) != 6:
            bad += 1
            continue
        clients[parts[1]] += 1
for client, n in heapq.nlargest(3, clients.items(), key=lambda kv: kv[1]):
    print(n, client)
print("bad lines:", bad)
print("peak memory under 1 MB:", tracemalloc.get_traced_memory()[1] < 1_000_000)
EOF
echo "--- python"
python3 top.py access.log
echo "--- shell"
awk 'NF == 6 { print $2 }' access.log | sort | uniq -c | sort -rn | head -3
ls -lh access.log | awk '{ print "file size:", $5 }'
```

Expected: both list the same three clients with the same counts. Python reports one bad line and stays under 1 MB of traced memory although the file is several times larger.

### Break it

- Replace the loop with `log.readlines()` and check the memory line.
- Append a line with six fields but a non-numeric status, and use `parse` to handle it.
- Count paths that include query strings and see cardinality grow.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Going beyond one machine

Split by key so that each worker owns all records for a client, count in each and merge. For distinct counts or top items in bounded memory, approximate structures such as HyperLogLog and Count-Min Sketch trade accuracy for space. See [the metrics system design](../System%20Design/Design-a-Metrics-and-Monitoring-System.md).

## Practice list and interview questions

### Practice problems

1. Count the status codes in an access log.
2. Top ten paths by bytes sent.
3. Find requests with no matching response line.
4. Longest period with no log lines.
5. Parse a configuration file with sections and comments.
6. Logger Rate Limiter (easy)
7. Design Hit Counter (medium)

### Interview questions

#### Basic

1. How do you read a file larger than memory?
2. How do you handle bad lines?

#### Intermediate

3. How do you find the top `k` efficiently?
4. How would you compute a percentile on a stream?

#### Senior and staff

5. How do you scale this to terabytes a day?
6. How do you handle late and out-of-order events?

#### Live problem

7. "Given logs with start and end lines per request ID, report the slowest requests."

## Answer outlines

### 1. Large file

Iterate line by line and keep aggregates.

### 2. Bad lines

Skip, count, sample and fail if the share is high.

### 3. Top k

Count in a dictionary, then a heap of size `k`.

### 4. Percentile

Buckets or a sketch with a stated error.

### 5. Terabytes

Partition by key, process in parallel, pre-aggregate and store summaries.

### 6. Late events

Use event time, windows with a lateness allowance and a rule for updates after closing.

### 7. Slowest

Keep a dictionary of open requests, pop on end, keep a min-heap of the slowest `k` and report or expire those that never end.

## Quick recall

- Stream, do not load.
- Count bad lines.
- Memory grows with distinct keys.
- Heap for top `k`.
- State assumptions about order.

Review these after 1, 3, 7, 21 and 60 days:

1. Write the parsing generator.
2. Complexity of top `k`?
3. Why not average percentiles?
4. Why a minimum request count in alerts?
5. What grows memory in sessionising?

## Wrapping up and further reading

Get a correct small version working, test it with a few lines you can check by eye, then talk about size.

Further reading:

- [Python: collections.Counter](https://docs.python.org/3/library/collections.html#collections.Counter)
- [Python: heapq](https://docs.python.org/3/library/heapq.html)
- [Python: generators](https://docs.python.org/3/howto/functional.html#generators)
