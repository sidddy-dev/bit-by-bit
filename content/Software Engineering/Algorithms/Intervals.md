---
title: "Intervals: merging, inserting and counting overlaps"
date: 2026-12-29
tags: algorithms, coding, intervals, sorting, interview
---

Your on-call logs show alerts as start and end times, many of them overlapping. How long was the service actually degraded? What was the most alerts firing at once? When was the longest quiet period?

The short answer is to sort the intervals, usually by start, and walk through them once, keeping just enough state about what is still open. Almost every interval problem is a small variation on that walk.

## Why it matters

"Merge intervals", "meeting rooms" and "insert interval" are frequent coding questions. The same logic computes downtime, maintenance windows, resource booking and rate windows.

This builds on [complexity analysis](Complexity-Analysis-and-the-Coding-Interview-Approach.md) and [heaps](Heaps-and-Priority-Queues.md).

## The pieces involved

An interval has a start and an end. Decide first whether the end is included.

| Convention | `[1, 3]` and `[3, 5]` | Length |
|---|---|---|
| Closed, both ends included | Overlap at 3 | `end - start + 1` for integers |
| Half open, `[start, end)` | Touch, do not overlap | `end - start` |

Half open intervals are common for times: a meeting ending at 3 leaves the room free at 3. Ask the interviewer. Many bugs are one character, `<` against `<=`.

Two half open intervals overlap when `a.start < b.end and b.start < a.end`. For closed intervals, use `<=` in both places.

```mermaid
flowchart LR
    A["Sort by start"] --> B{"Next starts after the current end?"}
    B -->|Yes| C["Close current, start a new one"]
    B -->|No| D["Extend the current end"]
```

## Recognising the pattern

| The problem says | Technique |
|---|---|
| Merge overlapping ranges | Sort by start, extend |
| Add one range to a sorted list | Three parts: before, overlapping, after |
| Most at once, fewest rooms | Sweep start and end events, or a heap of ends |
| Most that can be attended without overlap | Sort by **end**, take greedily |
| Fewest points that hit every range | Sort by end |
| Gaps or free time | Merge, then read the spaces between |
| Intersection of two sorted lists | Two pointers |

## Templates

All treat intervals as half open `(start, end)` with `start < end`.

### Merge

```python
def merge(intervals):
    merged = []
    for start, end in sorted(intervals):
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return [tuple(item) for item in merged]
```

`<=` joins touching intervals, which is right for downtime: `[1, 3)` and `[3, 5)` form one outage. Use `<` if touching ones must stay apart. `max` matters, since the next interval may sit entirely inside the current one.

### Sweep line

Turn each interval into two events and walk them in time order, keeping a count.

```python
def most_at_once(intervals):
    events = []
    for start, end in intervals:
        events.append((start, 1))
        events.append((end, -1))
    active = best = 0
    for _, change in sorted(events):
        active += change
        best = max(best, active)
    return best
```

At equal times, `-1` sorts before `+1`, so an ending is processed before a beginning. That is exactly the half open rule. For closed intervals, process starts first.

### Intersection of two lists

```python
def intersections(a, b):
    """a and b are sorted and do not overlap within themselves."""
    i = j = 0
    result = []
    while i < len(a) and j < len(b):
        low = max(a[i][0], b[j][0])
        high = min(a[i][1], b[j][1])
        if low < high:
            result.append((low, high))
        if a[i][1] < b[j][1]:
            i += 1
        else:
            j += 1
    return result
```

Advance whichever ends first: it cannot overlap anything later.

### Go

```go
package main

import (
	"fmt"
	"slices"
)

type Interval struct{ Start, End int }

func Merge(intervals []Interval) []Interval {
	sorted := slices.Clone(intervals)
	slices.SortFunc(sorted, func(a, b Interval) int { return a.Start - b.Start })
	var merged []Interval
	for _, next := range sorted {
		last := len(merged) - 1
		if last >= 0 && next.Start <= merged[last].End {
			merged[last].End = max(merged[last].End, next.End)
		} else {
			merged = append(merged, next)
		}
	}
	return merged
}

func main() {
	fmt.Println(Merge([]Interval{{8, 10}, {1, 3}, {2, 6}, {10, 12}}))
}
```

It prints `[{1 6} {8 12}]`.

## Worked problems

### 1. Insert an interval (medium)

The list is sorted and non-overlapping. Add one and keep it so, in linear time.

```python
def insert(intervals, new):
    start, end = new
    before, after = [], []
    for a, b in intervals:
        if b < start:
            before.append((a, b))
        elif a > end:
            after.append((a, b))
        else:
            start, end = min(start, a), max(end, b)
    return before + [(start, end)] + after
```

### 2. Most meetings one person can attend (medium)

Choose the largest set with no overlaps. Take the one that **ends** first, then the next that starts after it.

```python
def most_non_overlapping(intervals):
    count, free_at = 0, float("-inf")
    for start, end in sorted(intervals, key=lambda i: i[1]):
        if start >= free_at:
            count, free_at = count + 1, end
    return count
```

Why it is right: finishing earliest leaves the most room for the rest, and any better solution can swap its first choice for this one without losing. The number to **remove** to eliminate overlaps is the total minus this.

### 3. Total downtime (easy)

```python
def total_covered(intervals):
    return sum(end - start for start, end in merge(intervals))
```

Adding the raw durations would count overlaps twice.

### 4. Free time for everyone (medium)

Given each person's busy times, find the gaps common to all within a working day.

```python
def free_time(schedules, day_start, day_end):
    busy = merge([slot for person in schedules for slot in person])
    free, cursor = [], day_start
    for start, end in busy:
        if start > cursor:
            free.append((cursor, min(start, day_end)))
        cursor = max(cursor, end)
        if cursor >= day_end:
            break
    if cursor < day_end:
        free.append((cursor, day_end))
    return [(a, b) for a, b in free if a < b]
```

### 5. Smallest interval containing each query (hard)

For each point, the length of the shortest closed interval `[start, end]` that contains it, or -1.

```python
import heapq

def smallest_containing(intervals, queries):
    ordered = sorted(intervals)
    answers, heap, i = {}, [], 0
    for point in sorted(queries):
        while i < len(ordered) and ordered[i][0] <= point:
            start, end = ordered[i]
            heapq.heappush(heap, (end - start + 1, end))
            i += 1
        while heap and heap[0][1] < point:
            heapq.heappop(heap)
        answers[point] = heap[0][0] if heap else -1
    return [answers[q] for q in queries]
```

Answering the queries in sorted order lets each interval be added and removed once. This **offline** trick is worth remembering.

## Common mistakes

### Not sorting

The single pass depends on it.

### Forgetting `max` when extending

A contained interval would shrink the result.

### Mixing conventions

Decide whether touching counts, and keep to it.

### Sorting by start for the greedy selection

One long early meeting then blocks many short ones.

### Changing the input

Sort a copy if the caller still needs the order.

### Time zones and clock changes

Store times in one reference such as UTC.

## Hands-on lab

Goal: compute an availability figure from overlapping alerts, the wrong way and the right way.

You need Python 3.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > downtime.py <<'EOF'
alerts = [  # minutes since the start of a 30 day month, half open
    (100, 130, "api errors"),
    (110, 125, "database slow"),
    (128, 140, "api errors"),
    (5000, 5006, "queue backlog"),
    (5006, 5011, "queue backlog"),
]
month = 30 * 24 * 60

merged = []
for start, end, _ in sorted(alerts):
    if merged and start <= merged[-1][1]:
        merged[-1][1] = max(merged[-1][1], end)
    else:
        merged.append([start, end])

naive = sum(end - start for start, end, _ in alerts)
real = sum(end - start for start, end in merged)

events = sorted([(s, 1) for s, _, _ in alerts] + [(e, -1) for _, e, _ in alerts])
active = peak = 0
for _, change in events:
    active += change
    peak = max(peak, active)

print("outages:", merged)
print(f"naive downtime {naive} min, availability {100 * (1 - naive / month):.3f}%")
print(f"real downtime  {real} min, availability {100 * (1 - real / month):.3f}%")
print("most alerts at once:", peak)
EOF
python3 downtime.py
```

It prints:

```text
outages: [[100, 140], [5000, 5011]]
naive downtime 68 min, availability 99.843%
real downtime  51 min, availability 99.882%
most alerts at once: 2
```

A 99.9% target allows about 43 minutes of downtime in 30 days, so both figures miss it, but they disagree on how badly.

### Break it

- Change `<=` to `<` and explain what happens to the two queue alerts.
- Process starts before ends in the event list. What changes?
- Find the longest quiet period in the month.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## At scale

- Intervals arriving continuously need a structure that supports insert and query, such as a balanced tree keyed by start, or an interval tree.
- For many "how many are active at time t" queries, precompute the sweep and binary search it.
- Databases offer range types and exclusion constraints to prevent double booking. PostgreSQL's [range types](https://www.postgresql.org/docs/current/rangetypes.html) are one example.
- In a distributed system, clocks differ, so overlaps of a few milliseconds may not be real.

## Practice list and interview questions

### Practice problems

1. Merge Intervals (medium)
2. Insert Interval (medium)
3. Non-overlapping Intervals (medium)
4. Meeting Rooms II (medium)
5. Interval List Intersections (medium)
6. Minimum Number of Arrows to Burst Balloons (medium)
7. Employee Free Time (hard)
8. Minimum Interval to Include Each Query (hard)

### Interview questions

#### Basic

1. When do two intervals overlap?
2. Why sort first?
3. What is the complexity of merging?

#### Intermediate

4. How do you find the maximum overlap?
5. Why sort by end for the greedy choice?
6. How do you handle touching intervals?

#### Senior and staff

7. How would you prevent double booking in a distributed system?
8. How would you answer overlap queries over millions of intervals?

#### Live problem

9. "Given maintenance windows per region, find when at least two regions are down together."

## Answer outlines

### 1. Overlap

Each starts before the other ends, adjusted for closed intervals.

### 2. Sorting

So that only the current merged interval can overlap the next.

### 3. Complexity

`O(n log n)` for sorting, then `O(n)`.

### 4. Maximum overlap

Sweep events, or a min heap of end times.

### 5. End time

The earliest finish leaves the most remaining time; an exchange argument proves it.

### 6. Touching

State the convention and use `<` or `<=` accordingly.

### 7. Double booking

One authority per resource, a transaction with a uniqueness or exclusion constraint, or leases with fencing tokens.

### 8. Millions

Interval tree or a sorted index, partition by resource and precompute for static data.

### 9. Regions

Merge each region's windows first, then sweep all events and report spans where the count is at least two.

## Quick recall

- Sort, then one pass.
- Decide closed or half open.
- `max` when extending.
- Sweep for concurrency.
- Sort by end to choose the most.
- Merge before summing.

Review these after 1, 3, 7, 21 and 60 days:

1. Write `merge` from memory.
2. In the event list, why do ends come first?
3. Why not sum raw durations?
4. What does insert interval's middle branch do?
5. What is the offline query trick?

## Wrapping up and further reading

Draw the intervals on a line, say whether ends are included, sort and walk. Write `merge` and the sweep until they need no thought, then the variations are small.

Further reading:

- [PostgreSQL: range types](https://www.postgresql.org/docs/current/rangetypes.html)
- [cp-algorithms: length of the union of segments](https://cp-algorithms.com/geometry/length-of-segments-union.html)
- [Python: sorting how-to](https://docs.python.org/3/howto/sorting.html)
