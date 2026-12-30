---
title: "Sliding window: answering questions about every subarray in one pass"
date: 2026-12-29
tags: algorithms, coding, sliding window, arrays, strings, python, go, interview
---

You have a million response times and want the worst five-minute average. Or a string, and want the longest stretch with no repeated character. The obvious method looks at every stretch separately and adds it up from scratch, although neighbouring stretches are almost identical. Why start again each time?

The short answer is to keep one window over the data and update it as it moves: add what comes in on the right and remove what drops off the left. Each element enters once and leaves at most once, so the whole job takes one pass.

## Why it matters

Sliding window problems are common in coding rounds, and infrastructure work uses the same idea constantly: rate limits, moving averages, error rates over the last few minutes and alerts that fire on a burst.

It is a special form of [two pointers](Two-Pointers.md), where both pointers move forward and mark the ends of a range. It usually needs a [hash map or counter](Arrays-Strings-and-Hashing.md) to describe what is inside the window. The [rate limiter design](../System%20Design/Design-a-Rate-Limiter.md) shows the same idea in a system design setting.

## The pieces involved

A window is a contiguous run of items, from index `left` to index `right`. Contiguous means with no gaps: a subarray or substring, not any selection of items.

```mermaid
flowchart LR
    A["Item enters on the right"] --> W["Window state: sum, counts or positions"]
    W --> C{"Is the window still valid?"}
    C -->|No| S["Remove items from the left"]
    S --> C
    C -->|Yes| U["Update the best answer"]
    U --> A
```

There are three parts to decide before writing code:

- What do you keep about the window? A sum, a count of each character, or the last position of each.
- When is the window valid?
- When do you record an answer?

There are two kinds of window. A fixed window always has the same size. A variable window grows on the right and shrinks on the left as needed.

For `[2, 1, 5, 1, 3, 2]` and a fixed size of 3:

| Window | Change | Sum |
|---|---|---|
| 2, 1, 5 | first window | 8 |
| 1, 5, 1 | add 1, remove 2 | 7 |
| 5, 1, 3 | add 3, remove 1 | 9 |
| 1, 3, 2 | add 2, remove 5 | 6 |

## When a window works

A variable window is correct only if growing and shrinking have a predictable effect. Ask: once a window is invalid, can adding more items make it valid again? For the longest window problems the answer must be no, so that it is safe to move `left` forward and never go back.

That property holds for "no repeated characters", "at most `k` different values" and "sum at most a limit, with no negative numbers".

It fails for sums with negative numbers, because adding an item can raise or lower the sum. In a test, asking for the shortest subarray of `[5, -4, 6]` with a sum of at least 6, the window method answered 3. The correct answer is 1, the subarray `[6]`.

```mermaid
flowchart TD
    Q["Question about a contiguous range?"] -->|No| O["Not a sliding window"]
    Q -->|Yes| F{"Is the size fixed?"}
    F -->|Yes| FX["Fixed window"]
    F -->|No| M{"Does growing only push one way: towards invalid, or towards valid?"}
    M -->|Yes| V["Variable window"]
    M -->|No| P["Prefix sums, a deque or another method"]
```

Say this check aloud in an interview, and ask whether values can be negative.

### Why it is linear

There is a `while` loop inside a `for` loop, but `left` only moves forward. It moves at most `n` times over the whole run. So the total work is `O(n)`, assuming each update to the state takes constant time.

## Reusable templates

These use `add`, `remove` and `valid` as placeholders for whatever your problem needs.

### Longest valid window

```python
left = best = 0
for right, item in enumerate(items):
    add(item)
    while not valid():
        remove(items[left])
        left += 1
    best = max(best, right - left + 1)
```

Shrink while the window is invalid, then record.

### Shortest valid window

```python
left = 0
best = None
for right, item in enumerate(items):
    add(item)
    while valid():
        length = right - left + 1
        best = length if best is None else min(best, length)
        remove(items[left])
        left += 1
```

Record while the window is valid, shrinking as you go. Notice that the two templates are mirror images, and mixing them up is a common error.

### Counting valid windows

If every smaller window inside a valid one is also valid, then each `right` contributes `right - left + 1` valid subarrays ending there. To count subarrays with exactly `k` of something, subtract: at most `k` minus at most `k - 1`.

## Worked problems

Try each for a few minutes before reading the solution.

### 1. Largest sum of k consecutive numbers (easy)

Assume `1 <= k <= len(nums)`. Summing every window from scratch costs `O(n k)`. Slide instead.

```python
def max_sum(nums: list[int], k: int) -> int:
    total = sum(nums[:k])
    best = total
    for right in range(k, len(nums)):
        total += nums[right] - nums[right - k]
        best = max(best, total)
    return best
```

Cost: `O(n)` time, `O(1)` space. Negative numbers are fine here, because the size is fixed. Start `best` with the first window, not with 0, or an all-negative list gives a wrong answer.

### 2. Longest substring without repeating characters (medium)

Trying every substring is at least `O(n^2)`. Remember where each character was last seen, and when it repeats inside the window, jump `left` past the earlier copy.

```python
def longest_unique(text: str) -> int:
    last: dict[str, int] = {}
    left = best = 0
    for right, ch in enumerate(text):
        if ch in last and last[ch] >= left:
            left = last[ch] + 1
        last[ch] = right
        best = max(best, right - left + 1)
    return best
```

The condition `last[ch] >= left` matters. In `abba`, the second `a` was last seen before the current window, so `left` must not move back.

Cost: `O(n)` time, and space for each distinct character.

In Go, iterate over runes so that accented characters count as one:

```go
func longestUnique(text string) int {
    last := make(map[rune]int)
    left, best := 0, 0
    for right, ch := range []rune(text) {
        if at, ok := last[ch]; ok && at >= left {
            left = at + 1
        }
        last[ch] = right
        best = max(best, right-left+1)
    }
    return best
}
```

The built-in `max` needs Go 1.21 or later.

### 3. Shortest subarray with at least a given sum (medium)

All numbers are positive and the target is above 0. Return the length, or 0 if there is none.

```python
def shortest_at_least(nums: list[int], target: int) -> int:
    left = total = 0
    best = 0
    for right, value in enumerate(nums):
        total += value
        while total >= target:
            length = right - left + 1
            if best == 0 or length < best:
                best = length
            total -= nums[left]
            left += 1
    return best
```

For `[2, 3, 1, 2, 4, 3]` and a target of 7 the answer is 2, from `[4, 3]`. Cost: `O(n)` time, `O(1)` space. If numbers may be negative, this is wrong. Use prefix sums with a monotonic deque instead.

### 4. Longest substring with at most k distinct characters (medium)

Keep a count of each character in the window. Shrink while there are too many kinds.

```python
from collections import Counter

def longest_k_distinct(text: str, k: int) -> int:
    counts: Counter[str] = Counter()
    left = best = 0
    for right, ch in enumerate(text):
        counts[ch] += 1
        while len(counts) > k:
            counts[text[left]] -= 1
            if counts[text[left]] == 0:
                del counts[text[left]]      # so that len() counts real kinds
            left += 1
        best = max(best, right - left + 1)
    return best
```

Cost: `O(n)` time, `O(k)` space. Deleting keys that reach zero is the step people forget.

### 5. Minimum window containing all characters (hard)

Return the shortest part of `text` that contains every character of `needed`, including repeats, or an empty string.

Track how many characters are still missing. A negative count means the window has spares.

```python
from collections import Counter

def min_window(text: str, needed: str) -> str:
    if not needed:
        return ""
    want = Counter(needed)
    missing = len(needed)
    left = 0
    best_start, best_length = 0, len(text) + 1
    for right, ch in enumerate(text):
        if want[ch] > 0:
            missing -= 1
        want[ch] -= 1
        while missing == 0:
            if right - left + 1 < best_length:
                best_start, best_length = left, right - left + 1
            want[text[left]] += 1
            if want[text[left]] > 0:
                missing += 1
            left += 1
    return "" if best_length > len(text) else text[best_start:best_start + best_length]
```

For `ADOBECODEBANC` and `ABC` the answer is `BANC`.

Cost: `O(n + m)` time for text length `n` and needed length `m`, and space for each distinct character. Store positions, not substrings, while searching, so you do not copy text on every improvement.

## Common mistakes

### if instead of while

Wrong, when removing one item may not be enough:

```python
if len(counts) > k:
    shrink()
```

Right:

```python
while len(counts) > k:
    shrink()
```

### Moving left backwards

Wrong: `left = last[ch] + 1` whenever the character was seen. Right: only if that position is inside the window, or take `max(left, last[ch] + 1)`.

### Window length off by one

The length from `left` to `right`, both included, is `right - left + 1`.

### Recalculating the state

Wrong: `sum(nums[left:right + 1])` or `set(text[left:right + 1])` inside the loop. That brings back `O(n^2)`. Update the state as items enter and leave.

### Using a window on the wrong problem

A subsequence, which may skip items, is not a window. Sums with negative values are not safe for a variable window.

### Keeping everything for a time window

Wrong: store every event for ever and filter on each query. Right: drop expired events, or count into fixed buckets.

## Hands-on lab

Goal: find a subtle window bug with random testing, then measure what sliding saves.

You need Python 3. Nothing is installed or changed.

### Break it

This passes `abcabcbb` and `pwwkew`. Save it as `bug_hunt.py`:

```python
import random

def brute(text):
    return max((j - i for i in range(len(text)) for j in range(i + 1, len(text) + 1)
                if len(set(text[i:j])) == j - i), default=0)

def buggy(text):
    last = {}
    left = best = 0
    for right, ch in enumerate(text):
        if ch in last:
            left = last[ch] + 1
        last[ch] = right
        best = max(best, right - left + 1)
    return best

random.seed(3)
for trial in range(10_000):
    text = "".join(random.choice("abc") for _ in range(random.randint(1, 6)))
    if buggy(text) != brute(text):
        print("trial", trial, repr(text), "got", buggy(text), "want", brute(text))
        break
```

Run `python3 bug_hunt.py`. Trace the failing string by hand, writing `left` after each character, and explain the bug in one sentence before fixing it.

### Measure it

Save as `window_speed.py`:

```python
import time

def slow(nums, k):
    return max(sum(nums[i:i + k]) for i in range(len(nums) - k + 1))

def fast(nums, k):
    total = best = sum(nums[:k])
    for right in range(k, len(nums)):
        total += nums[right] - nums[right - k]
        best = max(best, total)
    return best

nums = list(range(100_000))
for k in (10, 100, 1_000, 10_000):
    for name, fn in (("slow", slow), ("fast", fast)):
        start = time.perf_counter()
        fn(nums, k)
        print(f"k={k:<6} {name} {time.perf_counter() - start:.4f}s")
```

Predict how each time changes as `k` grows, then run it.

### Cleanup

Delete `bug_hunt.py` and `window_speed.py`.

## A real incident: SACK Panic in Linux TCP

This is a publicly disclosed vulnerability, not a production outage. The window here is TCP's, a relative of the interview pattern: the sender tracks a range of data that has been sent but not yet confirmed, and the range moves forward as confirmations arrive.

What happened: in June 2019 Netflix published an advisory describing several TCP problems it had found in the Linux and FreeBSD kernels. The most serious for Linux, CVE-2019-11477, was called SACK Panic. SACK, selective acknowledgement, lets a receiver say which pieces of the window arrived out of order.

Root cause, according to the advisory: a crafted sequence of SACKs could trigger an integer overflow and cause a kernel panic. It affected Linux from version 2.6.29 and could be triggered remotely.

```mermaid
sequenceDiagram
    participant A as Attacker
    participant S as Linux server
    A->>S: open connection with a very small segment size
    S->>A: data in many small pieces
    A->>S: crafted selective acknowledgements
    Note over S: bookkeeping counter overflows
    S-->>S: kernel panic
```

The diagram is a simplified view. A related issue, CVE-2019-11478, let crafted SACKs fragment the queue of unconfirmed data, using excess resources and on older kernels causing an expensive walk through a list.

Fix: patch the kernel. Where patching was not yet possible, the advisory offered either disabling SACK with `net.ipv4.tcp_sack=0` or filtering connections with a very low segment size, noting that the filters could break legitimate connections.

Lessons for window code:

- Sizes and counts chosen by the other side can be extreme. Think about the limits of the variables that hold them.
- Bound how fragmented and how large your window state can grow.
- An average-case structure can be driven to its worst case on purpose.

Source: [Netflix security advisory NFLX-2019-001](https://github.com/Netflix/security-bulletins/blob/master/advisories/third-party/2019-001.md).

## Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| Answer too large | Window not shrunk enough | `while`, not `if` |
| Negative length, or `left` jumps back | `left` moved backwards | `max(left, ...)` |
| Off by one | Length formula | `right - left + 1` |
| Distinct count too high | Zero counts left in the map | Delete keys at zero |
| Times out | State recalculated per step | Incremental updates |
| Wrong with negative numbers | Window not valid for the problem | Prefix sums |
| Memory keeps growing | Old entries never removed | Evict on every update |
| Fails on empty input | No guard | Test length 0 and `k` of 0 |

Print `left`, `right` and the state on a short input. Most window bugs show in five or six characters.

## At scale

### Windows over time

A counter of events in the last `window` seconds keeps a queue and drops old entries:

```python
from collections import deque

class RollingCounter:
    def __init__(self, window: int) -> None:
        self.window = window
        self.times: deque[float] = deque()

    def record(self, now: float) -> int:
        self.times.append(now)
        while now - self.times[0] >= self.window:
            self.times.popleft()
        return len(self.times)
```

This assumes `window` is above 0 and timestamps never go backwards. Use a monotonic clock in real code. Memory grows with the number of events in the window.

### Trading accuracy for memory

| Method | Memory per key | Accuracy |
|---|---|---|
| Keep every timestamp | One entry per event in the window | Exact |
| Count per bucket, such as per second | Fixed by the number of buckets | Off by up to one bucket at the edge |
| Two fixed windows, weighted | Two counters | An estimate that assumes even traffic |
| Fixed window only | One counter | Allows bursts at the boundary |

### Stream processing

Stream systems name these ideas tumbling windows, which do not overlap, sliding or hopping windows, which do, and session windows, which close after a gap. The hard part is late and out-of-order events: you choose how long to wait and what to do with stragglers.

### Across many servers

Each server sees only its own traffic. Sharing counts through a central store gives accuracy at the cost of a network call, while splitting the limit per server is cheap but uneven. Decide what happens if the store is unavailable.

## Practice list and interview questions

### Practice problems

Find these by name on a common practice site. Before coding, say the window state and the validity rule.

| Problem | Difficulty | Kind |
|---|---|---|
| Maximum Average Subarray I | Easy | Fixed |
| Contains Duplicate II | Easy | Fixed, with a set |
| Permutation in String | Medium | Fixed, with counts |
| Find All Anagrams in a String | Medium | Fixed, with counts |
| Minimum Size Subarray Sum | Medium | Shortest valid |
| Max Consecutive Ones III | Medium | Longest valid |
| Fruit Into Baskets | Medium | At most two kinds |
| Longest Repeating Character Replacement | Medium | Longest valid |
| Sliding Window Maximum | Hard | Fixed, with a deque |
| Subarrays with K Different Integers | Hard | Difference of two counts |

### Interview questions

Answer each out loud before reading the outlines.

#### Basic

1. What is a sliding window, and what does it save?
   - Follow-up: what is the difference between a subarray and a subsequence?
2. Why is the nested loop still linear?

#### Intermediate

3. When does a variable window give wrong answers?
   - Follow-up: what would you use instead?
4. How do the longest and shortest templates differ?
5. How do you count subarrays with exactly `k` distinct values?
   - Follow-up: why does subtracting work?

#### Senior and staff

6. How would you find the maximum of every window of size `k` in linear time?
   - Follow-up: what are the invariants of your structure?
7. Count requests per user over the last minute for ten million users. How?
   - Follow-up: memory is limited. What do you give up?
8. Events arrive out of order. How does your window change?

#### Live problem

9. "Alert when more than 5 percent of requests in the last five minutes failed." Design the data structure and code the core of it.

## Answer outlines

### 1. The idea

Keep state for a contiguous range and update it as the ends move, instead of recomputing each range. A subarray is contiguous, a subsequence need not be.

### 2. Linear time

`left` and `right` only move forward, at most `n` steps each.

### 3. Wrong answers

When adding items can turn an invalid window valid or the reverse in both directions, such as sums with negatives. Use prefix sums with a hash map for exact sums, or with a monotonic deque for shortest at-least sums.

### 4. Two templates

Longest: shrink while invalid, then record. Shortest: record and shrink while valid.

### 5. Exactly k

Every subarray with at most `k` distinct values has exactly `k` or at most `k - 1`, so subtract the two counts.

### 6. Window maximum

A deque of indexes with decreasing values. Drop smaller values from the back before adding, and drop the front when it leaves the window. Each index enters and leaves once.

### 7. Ten million users

Per-user bucket counters with expiry, stored in a partitioned in-memory store by user ID. Exactness costs one entry per request. Buckets or two weighted counters reduce memory at the cost of precision.

### 8. Out of order

Use event time, keep buckets addressable by time, wait up to an allowed lateness before finalising and count or report what arrives later.

### 9. Error rate alert

Use a ring of 300 one-second buckets, each holding the second it belongs to, a total and errors. Adding an event resets a stale bucket. To evaluate, sum the buckets that are recent enough. Require a minimum number of requests so that one failure out of two does not page anyone.

```python
class ErrorRate:
    def __init__(self, seconds: int = 300) -> None:
        self.seconds = seconds
        self.buckets = [[-1, 0, 0] for _ in range(seconds)]   # second, total, errors

    def add(self, now: int, failed: bool) -> None:
        bucket = self.buckets[now % self.seconds]
        if bucket[0] != now:
            bucket[:] = [now, 0, 0]
        bucket[1] += 1
        bucket[2] += failed

    def breached(self, now: int, limit: float = 0.05, minimum: int = 100) -> bool:
        total = errors = 0
        for second, count, bad in self.buckets:
            if second >= 0 and now - self.seconds < second <= now:
                total += count
                errors += bad
        return total >= minimum and errors / total > limit
```

Memory is fixed at 300 buckets. Each check reads all of them, which is cheap here. It assumes times are whole seconds that do not go backwards.

## Quick recall

- A window is a contiguous range with state you update as it moves.
- Fixed size, or grow on the right and shrink on the left.
- Check that shrinking is safe before using it.
- Longest: shrink while invalid. Shortest: shrink while valid.
- Length is `right - left + 1`.
- Negative numbers break sum windows.
- Both ends move forward, so it is linear.

Review these after 1, 3, 7, 21 and 60 days:

1. What three things do you decide before coding a window?
2. Why does `abba` catch a common bug?
3. Why delete zero counts?
4. How do you count "exactly k"?
5. When would you use a deque?
6. What is the difference between tumbling and sliding windows?
7. What does keeping one-second buckets give up?
8. What overflowed in SACK Panic's case, in general terms?

## Wrapping up and further reading

Sliding window is two questions: what do I need to know about the current range, and is it safe to drop the left end? Answer both before writing the loop and the code almost writes itself. When the second answer is no, say so and reach for prefix sums or a deque.

Further reading:

- [Python documentation: collections.deque](https://docs.python.org/3/library/collections.html#collections.deque)
- [Python documentation: collections.Counter](https://docs.python.org/3/library/collections.html#collections.Counter)
- [Python documentation: time.monotonic](https://docs.python.org/3/library/time.html#time.monotonic)
- [Netflix security advisory NFLX-2019-001](https://github.com/Netflix/security-bulletins/blob/master/advisories/third-party/2019-001.md)
