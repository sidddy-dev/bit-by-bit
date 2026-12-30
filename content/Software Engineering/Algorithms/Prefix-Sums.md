---
title: "Prefix sums: answering range questions without adding twice"
date: 2026-12-29
tags: algorithms, coding, prefix sums, arrays, hashing, python, go, interview
---

You have a year of daily request counts, and someone keeps asking questions such as "how many between day 40 and day 90?" You can add up the days each time. But with a year of data and thousands of questions, you are adding the same numbers again and again. Can you do the adding once?

The short answer is yes. Keep a running total. The sum of any stretch is then the total at its end minus the total just before it starts: one subtraction, however long the stretch.

## Why it matters

Prefix sums appear in coding rounds as range queries, "count the subarrays that add up to k" and grid problems. They also rescue you where a [sliding window](Sliding-Window.md) fails, such as sums that include negative numbers.

Infrastructure work uses the same idea. A metrics counter records a running total, and a rate is worked out from the difference between two readings.

This article assumes you know [hash maps](Arrays-Strings-and-Hashing.md) and [how to talk about complexity](Complexity-Analysis-and-the-Coding-Interview-Approach.md).

## The pieces involved

A prefix is the part of a list from the start up to some point. The prefix sum array stores the total of each prefix, beginning with zero for the empty one.

```text
index        0    1    2    3    4    5
nums         3    1    4    1    5    9
prefix    0  3    4    8    9    14   23
```

`prefix` has one more entry than `nums`. `prefix[i]` is the sum of the first `i` numbers.

The sum from index 2 to index 4, both included, is `prefix[5] - prefix[2]`, which is 14 minus 4, so 10. Check: 4 + 1 + 5 is 10.

```mermaid
flowchart LR
    A["Total of everything up to the right end"] --> M["minus"]
    B["Total of everything before the left end"] --> M
    M --> C["Sum of the range"]
```

It is like the distance markers on a road. To find the distance between two towns, you do not measure the road again. You subtract one marker from the other.

Building the array takes `O(n)` time once. Each question after that takes `O(1)`. The price is `O(n)` extra memory, and the answers go stale if the numbers change.

## Recognising the pattern

Think of prefix sums when you see these:

- Many questions about sums of ranges, on data that does not change.
- "How many subarrays have a sum of k", or "the longest subarray with sum k".
- "Equal numbers of two things", which becomes a sum of zero.
- "Divisible by k", which becomes equal remainders.
- A subarray sum condition where values may be negative.
- Many updates to whole ranges, with the result read at the end.

```mermaid
flowchart TD
    Q["Question about contiguous ranges?"] -->|No| O["Another pattern"]
    Q -->|Yes| U{"Do the values change between questions?"}
    U -->|Yes| T["Fenwick tree or segment tree"]
    U -->|No| N{"All values non-negative and growth pushes one way?"}
    N -->|Yes| W["Sliding window may use less memory"]
    N -->|No| P["Prefix sums, often with a hash map"]
```

The operation must be reversible. Sums can be undone by subtracting, and XOR undoes itself. Maximum and minimum cannot be undone, so prefix sums do not answer "largest value in this range".

## Reusable templates

### Build once, ask many times

```python
from itertools import accumulate

def build_prefix(nums):
    return list(accumulate(nums, initial=0))

def range_sum(prefix, left, right):
    """Sum of nums[left..right], both ends included."""
    return prefix[right + 1] - prefix[left]
```

### Count the subarrays with sum k

A subarray ending here has sum `k` if some earlier prefix equals `total - k`. So remember how often each prefix total has appeared.

```python
def count_subarrays(nums, k):
    seen = {0: 1}
    total = count = 0
    for x in nums:
        total += x
        count += seen.get(total - k, 0)
        seen[total] = seen.get(total, 0) + 1
    return count
```

`{0: 1}` stands for the empty prefix, so subarrays that start at index 0 are counted. Look up first, then record.

The same function in Go:

```go
func countSubarrays(nums []int, k int) int {
	seen := map[int]int{0: 1}
	total, count := 0, 0
	for _, x := range nums {
		total += x
		count += seen[total-k]
		seen[total]++
	}
	return count
}
```

### Longest subarray with sum k

For length, keep the first place each total appeared, because the earliest start gives the longest range.

```python
def longest_with_sum(nums, k):
    first = {0: -1}
    total = best = 0
    for i, x in enumerate(nums):
        total += x
        if total - k in first:
            best = max(best, i - first[total - k])
        first.setdefault(total, i)
    return best
```

Counting stores how many times. Longest stores the first index. Mixing these up is a frequent slip.

## Worked problems

### 1. Range sum queries (easy)

Given a fixed list, answer many "sum from left to right" questions. Use `build_prefix` and `range_sum` above.

```python
prefix = build_prefix([3, 1, 4, 1, 5, 9])
print(range_sum(prefix, 2, 4))  # 10
print(range_sum(prefix, 0, 5))  # 23
```

Cost: `O(n)` to build, `O(1)` a question, `O(n)` space. Edge cases: `left` of 0 works because of the leading zero, and a single element has `left` equal to `right`.

### 2. Count subarrays with sum k (medium)

For `nums = [1, -1, 1, 1]` and `k = 1`:

| x | total | looking for | times seen | count |
|---|---|---|---|---|
| 1 | 1 | 0 | 1 | 1 |
| -1 | 0 | -1 | 0 | 1 |
| 1 | 1 | 0 | 2 | 3 |
| 1 | 2 | 1 | 2 | 5 |

The answer is 5. A sliding window cannot do this, because the negative value means a longer range can have a smaller sum.

Cost: `O(n)` time on average and `O(n)` space. Edge cases: `k` of 0, all zeros, and negative `k`.

### 3. Equal numbers of zeros and ones (medium)

Find the longest subarray of a binary list with as many zeros as ones. Treat each 0 as -1. Now the question is the longest subarray with sum 0.

```python
def longest_balanced(bits):
    return longest_with_sum([1 if b == 1 else -1 for b in bits], 0)
```

For `[0, 1, 0, 1, 1, 1, 0]` the answer is 4. Cost: `O(n)` time and space. The lesson is that changing the values can turn a new question into one you have already solved.

### 4. Sums of rectangles in a grid (medium)

Answer many "sum of this rectangle" questions on a grid. Let `p[r][c]` be the sum of the first `r` rows and `c` columns.

```python
def build_grid_prefix(grid):
    rows, cols = len(grid), len(grid[0])
    p = [[0] * (cols + 1) for _ in range(rows + 1)]
    for r in range(rows):
        for c in range(cols):
            p[r + 1][c + 1] = grid[r][c] + p[r][c + 1] + p[r + 1][c] - p[r][c]
    return p

def rectangle_sum(p, r1, c1, r2, c2):
    return p[r2 + 1][c2 + 1] - p[r1][c2 + 1] - p[r2 + 1][c1] + p[r1][c1]
```

Take the big rectangle from the origin, remove the strip above and the strip to the left, then add back the corner you removed twice.

```mermaid
flowchart LR
    A["All up to bottom right"] --> B["minus the rows above"]
    B --> C["minus the columns to the left"]
    C --> D["plus the top left corner"]
```

Cost: `O(rows × cols)` to build, `O(1)` a question. Edge cases: an empty grid needs a check before `grid[0]`, and the corners are inclusive.

### 5. Shortest subarray with sum at least k (hard)

Values may be negative and `k` is positive. In prefix terms: find the closest pair `start` before `end` where `prefix[end] - prefix[start]` is at least `k`.

Keep possible starts in a double-ended queue, a deque, with their prefix values increasing.

```python
from collections import deque
from itertools import accumulate

def shortest_at_least(nums, k):
    prefix = list(accumulate(nums, initial=0))
    starts = deque()
    best = len(nums) + 1
    for end, value in enumerate(prefix):
        while starts and value - prefix[starts[0]] >= k:
            best = min(best, end - starts.popleft())
        while starts and prefix[starts[-1]] >= value:
            starts.pop()
        starts.append(end)
    return best if best <= len(nums) else -1
```

The two inner loops rest on two facts:

- Once the oldest start works with this end, any later end would only give a longer subarray with it. Record the length and drop it.
- If a newer position has a prefix no larger than an older one, the older one is never better. The newer one is both shorter and gives at least as big a difference. Drop the older one.

For `[5, -4, 6]` and `k = 6` the answer is 1, which the sliding window method gets wrong. Cost: `O(n)` time, since each index enters and leaves the deque once, and `O(n)` space.

## Range updates: difference arrays

Now turn the problem around. You have many changes of the form "add 5 to every position from 2 to 6", and you want the final values. Updating each position is slow for long ranges.

Record only where each change starts and stops. A running total then rebuilds the values.

```python
from itertools import accumulate

def apply_updates(n, updates):
    diff = [0] * (n + 1)
    for left, right, amount in updates:
        diff[left] += amount
        diff[right + 1] -= amount
    return list(accumulate(diff[:n]))

print(apply_updates(5, [(1, 3, 2), (2, 4, 3)]))  # [0, 2, 5, 5, 3]
```

Each update costs `O(1)`, and rebuilding costs `O(n)` once.

The same trick answers a common operations question: given the start and end time of each session, what was the highest number running at once?

```python
from collections import defaultdict
from itertools import accumulate

def peak_concurrency(sessions):
    changes = defaultdict(int)
    for start, end in sessions:  # running from start up to, but not at, end
        changes[start] += 1
        changes[end] -= 1
    return max(accumulate(changes[t] for t in sorted(changes)), default=0)

print(peak_concurrency([(1, 4), (2, 5), (4, 6)]))  # 2
```

At time 4 one session ends as another starts. Adding the changes for the same time together means they do not count as overlapping. Decide this with your interviewer, since "ends at 4" may or may not include 4.

Sorting makes this `O(n log n)`. It works for timestamps that are far apart, because it stores only the times where something changes.

## Common mistakes

### Leaving out the leading zero

Wrong: `prefix = list(accumulate(nums))`, then special cases for ranges starting at 0. Right: start with 0, so one formula covers every range.

### Off by one

The sum of `nums[left..right]` is `prefix[right + 1] - prefix[left]`. Test it on a single element before trusting it.

### Forgetting the empty prefix in the map

Wrong: `seen = {}`. Subarrays that start at index 0 are missed. Right: `seen = {0: 1}`.

### Recording before looking up

Wrong: add the current total to the map and then search. With `k` of 0 this counts empty subarrays. Right: look up, then record.

### Negative remainders in Go

For "sum divisible by k", two prefixes must have the same remainder. In Python `-7 % 5` is 3. In Go it is -2. So in Go, normalise:

```go
func divisibleByK(nums []int, k int) int {
	seen := map[int]int{0: 1}
	total, count := 0, 0
	for _, x := range nums {
		total += x
		r := ((total % k) + k) % k
		count += seen[r]
		seen[r]++
	}
	return count
}
```

For `[4, 5, 0, -2, -3, 1]` and `k = 5` the answer is 7.

### Overflow

Python integers grow as needed. A 32-bit integer stops at about 2.1 billion, and 100,000 values of a billion each add up far beyond that. Use 64-bit totals and say why.

### Trusting differences of floating point totals

Large running totals lose small values. Here the true sum of the last two numbers is 2:

```python
from itertools import accumulate

prefix = list(accumulate([1e16, 1.0, 1.0], initial=0))
print(prefix[3] - prefix[1])  # 0.0
```

Use integers, such as money in cents or time in microseconds, or an exact method when accuracy matters.

### Using prefix sums on changing data

One changed value alters every later total, which costs `O(n)`. Use a Fenwick tree, shown below.

## Hands-on lab

Goal: find a hidden bug by comparing with a slow but obvious solution, then measure what prefix sums save.

You need Python 3. Nothing is installed or changed.

### Break it

This passes the usual example. Save it as `bug_hunt.py`:

```python
import random

def brute(nums, k):
    return sum(sum(nums[i:j]) == k
               for i in range(len(nums)) for j in range(i + 1, len(nums) + 1))

def buggy(nums, k):
    seen = {0: 1}
    total = count = 0
    for x in nums:
        total += x
        seen[total] = seen.get(total, 0) + 1
        count += seen.get(total - k, 0)
    return count

print("usual example:", buggy([1, 1, 1], 2))

random.seed(1)
for trial in range(10_000):
    nums = [random.randint(-3, 3) for _ in range(random.randint(1, 5))]
    k = random.randint(-3, 3)
    if buggy(nums, k) != brute(nums, k):
        print("trial", trial, nums, "k =", k, "got", buggy(nums, k), "want", brute(nums, k))
        break
```

Run `python3 bug_hunt.py`. The first line looks right. Trace the failing case by hand, explain the bug in one sentence and fix it. Then run it again. No trial should fail.

### Measure it

Save as `range_speed.py`:

```python
import random
import time
from itertools import accumulate

nums = list(range(100_000))
random.seed(1)
queries = [sorted(random.sample(range(len(nums)), 2)) for _ in range(2_000)]

start = time.perf_counter()
slow = [sum(nums[a:b + 1]) for a, b in queries]
print(f"adding each time {time.perf_counter() - start:.4f}s")

start = time.perf_counter()
prefix = list(accumulate(nums, initial=0))
fast = [prefix[b + 1] - prefix[a] for a, b in queries]
print(f"prefix sums      {time.perf_counter() - start:.4f}s")

assert slow == fast
```

Expected: the prefix version is faster by a wide margin, even including the time to build the array. Now reduce the queries to 1 and compare again. Building a structure pays off only when you ask enough questions.

### Cleanup

Delete `bug_hunt.py` and `range_speed.py`.

## A real incident: Cloudflare and the leap second

A range sum assumes you can subtract an earlier reading from a later one and get a sensible answer. Durations are the same idea, using a clock as the running total. This incident is about what happens when the later reading is smaller. It was not a prefix sum program.

What happened: at midnight UTC on 1 January 2017, a leap second occurred. Inside Cloudflare's DNS software, RRDNS, a value that should never have been below zero went negative.

Root cause: the code timed each lookup by subtracting a start time from the current time. It assumed time cannot go backwards. When it did, the measured duration was negative. Smoothed over several samples, the stored figure for a resolver became negative, and it was later passed to a Go random number function that panics on a negative argument.

Impact: the panic was recovered, but some DNS lookups failed. It affected customers using CNAME records on a small number of machines. At the peak about 0.2% of DNS queries were affected, and less than 1% of HTTP requests to Cloudflare saw an error.

Response: the most affected machines were patched in about 90 minutes, and the fix was worldwide by 06:45 UTC. The code now avoids recording negative values.

Lessons:

- A difference is only as good as the assumption behind it. Check for negative results where the source can go backwards.
- For durations, use a monotonic clock, one that never goes back. Go has [since added monotonic readings](https://pkg.go.dev/time#hdr-Monotonic_Clocks) to `time.Now`.
- Counters restart too. Prometheus notes that breaks such as counter resets are automatically adjusted for in `rate`. Your own code needs a similar rule.

Source: [Cloudflare: How and why the leap second affected Cloudflare DNS](https://blog.cloudflare.com/how-and-why-the-leap-second-affected-cloudflare-dns/).

## Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| Ranges starting at 0 are missed | No empty prefix | Leading 0, or `{0: 1}` in the map |
| Answer off by one element | Wrong index in the formula | A one element range |
| Counts too high when k is 0 | Recorded before looking up | Order inside the loop |
| Longest length too short | Overwrote the first index | Use `setdefault` |
| Wrong only with negatives in Go | Negative remainder | Normalise the remainder |
| Huge or negative totals | Integer overflow | Type of the running total |
| Small errors with decimals | Floating point rounding | Use integer units |
| Stale answers | Data changed after building | Rebuild, or use a Fenwick tree |

## At scale

### When the data changes

A Fenwick tree, also called a binary indexed tree, keeps partial sums so that both updates and queries cost `O(log n)`.

```python
class Fenwick:
    def __init__(self, size):
        self.tree = [0] * (size + 1)

    def add(self, index, amount):
        i = index + 1
        while i < len(self.tree):
            self.tree[i] += amount
            i += i & -i

    def prefix(self, count):
        """Sum of the first `count` values."""
        total = 0
        while count > 0:
            total += self.tree[count]
            count -= count & -count
        return total

    def range_sum(self, left, right):
        return self.prefix(right + 1) - self.prefix(left)
```

`i & -i` picks out the lowest set bit of `i`, which is how many values that slot covers. A segment tree does a similar job with more memory, and also handles maximum and minimum.

| Approach | Build | Update one value | Query a range | Good for |
|---|---|---|---|---|
| Add each time | none | `O(1)` | `O(n)` | Very few queries |
| Prefix array | `O(n)` | `O(n)` | `O(1)` | Data that does not change |
| Difference array | `O(n)` | `O(1)` for a whole range | `O(n)` to rebuild | Many updates, read at the end |
| Fenwick tree | `O(n log n)` by adding one at a time | `O(log n)` | `O(log n)` | Mixed updates and queries |

### Data spread over machines

To get running totals over data in many shards, each shard first adds up its own values. A coordinator takes a prefix sum of those shard totals, giving each shard its starting offset. Each shard then finishes its own running total from that offset. This is the idea behind the parallel "scan" operation.

### Counters and rollups

- Keeping a running counter means a reader can miss some samples and still know how much happened in between, though not how it was spread.
- Precomputed totals per minute, hour and day answer long queries without touching every record. Late data then needs a plan to correct them.
- Memory is one total per bucket per series. The number of series often matters more than the number of samples in the window.

### What to watch

Counter resets, late or duplicate events, the width of numeric types, and whether a dashboard built from rollups still matches the raw data.

## Practice list and interview questions

### Practice problems

| Problem | Level | Idea |
|---|---|---|
| Running Sum of 1d Array | Easy | Build the prefix |
| Range Sum Query, Immutable | Easy | Subtract two totals |
| Find Pivot Index | Easy | Left total against the rest |
| Subarray Sum Equals K | Medium | Map of counts |
| Contiguous Array | Medium | Zero becomes -1 |
| Subarray Sums Divisible by K | Medium | Equal remainders |
| Range Sum Query 2D, Immutable | Medium | Grid prefix |
| Product of Array Except Self | Medium | Prefix and suffix products |
| Corporate Flight Bookings | Medium | Difference array |
| Range Sum Query, Mutable | Medium | Fenwick tree |
| Shortest Subarray with Sum at Least K | Hard | Deque of prefixes |
| Count of Range Sum | Hard | Prefixes with merge sort or a tree |

### Interview questions

#### Basic

1. What is a prefix sum, and what does it cost to build and query?
   - Follow-up: why have one more entry than the input?
2. How would you find an index where the left and right sums are equal?
   - Follow-up: can you do it in constant extra space?

#### Intermediate

3. Count the subarrays with sum `k`. Why not a sliding window?
   - Follow-up: what if you need only the longest one?
4. How do you find subarrays whose sum is divisible by `k`?
   - Follow-up: what changes in Go?
5. Apply a million range increments to a large array.
   - Follow-up: what if reads happen between updates?

#### Senior and staff

6. Values now change while queries arrive. What do you use?
   - Follow-up: how would you serve this to many users at once?
7. A dashboard computes traffic from a counter and shows a huge negative spike. Why?
8. You need running totals over a dataset too large for one machine. How?

#### Live problem

9. "Given request logs with start and end times, find the minute with the most requests in flight." Solve it, then make it work on a continuous stream.

## Answer outlines

### 1. The idea

An array of totals of every prefix, `O(n)` to build and `O(1)` a range query. The extra leading zero is the empty prefix, so ranges starting at 0 need no special case.

### 2. Pivot index

Find the total first. Walk the array keeping the left total; the right side is the total minus the left total minus the current value. `O(n)` time, `O(1)` space.

### 3. Sum k

For each running total, count earlier totals equal to `total - k`, using a map that starts with `{0: 1}`. With negative values the sum does not move one way, so a window cannot decide when to shrink. For longest, store the first index of each total.

### 4. Divisible by k

Two prefixes with the same remainder bound a subarray divisible by `k`. Count matching remainders. In Go, make negative remainders positive.

### 5. Range increments

A difference array, `O(1)` an update and `O(n)` to rebuild. If reads are mixed in, use a Fenwick tree over the differences, which gives point reads and range updates in `O(log n)`.

### 6. Changing values

A Fenwick or segment tree. For many users, think about locking or a single writer, sharding by key, and whether slightly stale snapshots are acceptable.

### 7. Negative spike

The counter was reset, for example by a restart, and the code subtracted blindly. Detect a drop and treat it as a reset, or use the monitoring system's counter-aware rate function. Other causes include readings arriving out of order or mixing two sources.

### 8. Too large for one machine

Total each partition, take a prefix sum of the partition totals for offsets, then finish each partition. Order must be defined across partitions.

### 9. Requests in flight

Add 1 at each start and subtract 1 at each end, sort by time and keep a running total. Fix whether the end minute counts. For a stream in time order, keep a min-heap of end times and expire those that have passed. Late or unfinished requests need a rule, such as a waiting period and a timeout.

## Quick recall

- `prefix[0]` is 0, and the sum of `left..right` is `prefix[right+1] - prefix[left]`.
- Sum `k`: look up `total - k`, then record `total`.
- Count needs a count map. Longest needs the first index.
- Range updates: mark the start and one past the end.
- Data changes: Fenwick tree.
- Negative values break windows, not prefix sums.

Review these after 1, 3, 7, 21 and 60 days:

1. Write the range sum formula.
2. Why does the map start with `{0: 1}`?
3. How do you turn "equal zeros and ones" into a sum question?
4. What does a difference array store?
5. What is `-7 % 5` in Python and in Go?
6. Why can prefix sums not find a range maximum?
7. What does a Fenwick tree improve, and what does it cost?
8. Why did a negative duration break Cloudflare's DNS software?

## Wrapping up and further reading

Prefix sums trade a little memory for not repeating work. When a question mentions ranges, write the difference of two totals on the board first, then ask what you need to remember about earlier totals. Also ask whether the values can change and whether they can be negative.

Further reading:

- [Python documentation: itertools.accumulate](https://docs.python.org/3/library/itertools.html#itertools.accumulate)
- [Python documentation: collections.deque](https://docs.python.org/3/library/collections.html#collections.deque)
- [Go specification: arithmetic operators](https://go.dev/ref/spec#Arithmetic_operators)
- [Go time package: monotonic clocks](https://pkg.go.dev/time#hdr-Monotonic_Clocks)
- [Prometheus: query functions](https://prometheus.io/docs/prometheus/latest/querying/functions/)
- [Cloudflare: How and why the leap second affected Cloudflare DNS](https://blog.cloudflare.com/how-and-why-the-leap-second-affected-cloudflare-dns/)
