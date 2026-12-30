---
title: "Complexity analysis and how to approach a coding interview"
date: 2026-12-29
tags: algorithms, coding, complexity, big o, python, go, interview
---

Your solution passes the three examples in the interview. Then the interviewer asks, "What if the input has ten million items?" Would it still finish? And how would you know without running it?

The short answer is that you count how the work grows as the input grows. That is complexity analysis. It lets you reject a slow idea before writing it, choose a better data structure and explain your choice. In an interview it works together with a simple routine: understand the problem, try an example, state a basic solution, improve it, code it and test it.

## Why it matters

In coding rounds you are normally expected to state the time and space cost of your solution without being asked, and to defend it. Infrastructure and reliability roles also have these rounds, often dressed up as operations tasks such as counting errors in a log or limiting request rates.

In production the same thinking explains why a script that was fine with 100 hosts takes hours with 10,000, why one nested loop can pin a CPU, and why a single strange input can stall a service. Slow code shows up as high CPU use, covered in [scheduling](../../Linux/Scheduling.md), and memory-hungry code ends up with the out of memory killer, covered in [virtual memory](../../Linux/Virtual_Memory.md).

You only need basic Python to follow along.

## The approach at a glance

```mermaid
flowchart TD
    C["1. Clarify inputs, outputs and limits"] --> E["2. Work an example by hand, then an edge case"]
    E --> B["3. State a simple solution and its cost"]
    B --> Q{"Fast enough for the limits?"}
    Q -->|No| O["4. Find repeated work and remove it"]
    O --> Q
    Q -->|Yes| A["5. Agree the plan with the interviewer"]
    A --> W["6. Write the code, talking as you go"]
    W --> T["7. Trace it with your examples"]
    T --> S["8. State time and space, and trade-offs"]
    T -->|Bug found| W
```

Read it from the top. You start by making sure you are solving the right problem. You then put a simple solution on the table early, because a working slow answer is better than an unfinished clever one. The loop in the middle is where most of the interview happens: you look for work that is being done more than once and remove it. Only then do you write code.

In a 45 minute round, a reasonable split is about 5 minutes to clarify, 10 to design, 20 to code and 10 to test and discuss. Treat it as a guide, not a rule.

## Big O from first principles

Say you want to find a name in a list of `n` names. If you check them one by one, the worst case takes `n` checks. Double the list and you double the work. We write that as `O(n)`, read "order n".

Big O describes how the number of basic steps grows as the input grows. It ignores two things on purpose:

- Constant factors. `3n` steps and `n` steps are both `O(n)`.
- Smaller terms. `n^2 + 100n` is `O(n^2)`, because for large `n` the square dominates.

Here `n^2` means `n` multiplied by itself, and `log n` means roughly how many times you can halve `n` before reaching 1. For a million, that is about 20.

### The common classes

| Class | Name | Typical source | Rough steps when n is 1,000,000 |
|---|---|---|---|
| `O(1)` | Constant | Hash map lookup, array index | 1 |
| `O(log n)` | Logarithmic | Binary search | 20 |
| `O(n)` | Linear | One pass | 1,000,000 |
| `O(n log n)` | Linearithmic | Good sorting | 20,000,000 |
| `O(n^2)` | Quadratic | Comparing every pair | 1,000,000,000,000 |
| `O(2^n)` | Exponential | Trying every subset | Impossible |
| `O(n!)` | Factorial | Trying every order | Impossible |

The gap between `n log n` and `n^2` is where most interview problems live. At a hundred million simple steps a second, which is only a rough figure, twenty million steps take a fraction of a second and a trillion take hours.

### Worst case, average case and amortized

- Worst case is the most work any input of size `n` can cause. Give this unless you say otherwise.
- Average or expected case is what happens over typical or random inputs. A hash map lookup is `O(1)` on average, but `O(n)` if many keys collide.
- Amortized cost spreads an occasional expensive step over many cheap ones. Appending to a Python list is amortized `O(1)`: now and then it must grow and copy, but not often enough to change the average over many appends.

### The three symbols

Strictly, `O` is an upper bound, `Ω` (omega) is a lower bound and `Θ` (theta) means both, a tight bound. In interviews people say "Big O" and mean the tight bound. Saying `n` steps is `O(n^2)` is technically true and useless, so give the tightest one you can justify.

### Space

Space complexity counts the memory you use as the input grows. Say whether you include the input. Usually you report auxiliary space, the extra memory your solution needs. Recursion uses memory too: each pending call takes a stack frame, so a recursion `n` levels deep uses `O(n)` space even if you create no lists.

## Analysing real code

### Loops: add or multiply

Steps that happen one after another add, and the larger one wins. Steps nested inside each other multiply.

```python
for x in items:          # n times
    total += x
for x in items:          # n times again: n + n, still O(n)
    biggest = max(biggest, x)

for x in items:          # n times
    for y in items:      # n times for each x: O(n^2)
        check(x, y)
```

A loop that only visits later items, `for j in range(i + 1, n)`, does about `n^2 / 2` steps. That is still `O(n^2)`.

Two different inputs need two letters. Looping over `a` and, inside it, over `b` is `O(a * b)`, not `O(n^2)`.

### Halving and recursion

If each step throws away half of what is left, you take `O(log n)` steps. If each call makes two more calls and the input shrinks by only one, you take `O(2^n)`.

For recursion, draw the tree of calls and add up the work level by level. Merge sort splits the list in two and does `O(n)` work merging at each level. There are `log n` levels, so the total is `O(n log n)`.

```mermaid
flowchart TD
    A["8 items: 8 units of merge work"] --> B1["4 items"]
    A --> B2["4 items"]
    B1 --> C1["2 items"]
    B1 --> C2["2 items"]
    B2 --> C3["2 items"]
    B2 --> C4["2 items"]
```

Each row of the tree adds up to 8 items of work, and there are 3 levels of merging for 8 items, because `8 = 2^3`. The single items at the bottom need no merging.

### Hidden costs

One line can contain a loop. These costs come from the official Python documentation and describe CPython:

| Operation | Cost | Use instead when it matters |
|---|---|---|
| `x in list` | `O(n)` | A `set` or `dict`, `O(1)` on average |
| `list.pop(0)` or `list.insert(0, x)` | `O(n)` | `collections.deque`, `O(1)` at both ends |
| `list[i:j]` | `O(j - i)` | Pass indexes instead of copying slices |
| `sorted(items)` | `O(n log n)` | Sort once, outside the loop |
| `min(list)`, `max(list)` | `O(n)` | A running value or a heap |
| `text = text + piece` in a loop | Can copy the text each time | Collect pieces and use `"".join(pieces)` |

CPython can sometimes extend a string in place, but you should not rely on it.

### Amortized cost, shown properly

Imagine an array that doubles its capacity when full. Adding `n` items causes copies of 1, 2, 4, and so on up to about `n`. Those add up to less than `2n`. So `n` appends cost `O(n)` in total, which is `O(1)` each on average, even though one append now and then is expensive. Real implementations grow by different factors, but any constant factor above 1 gives the same result.

The same argument explains a loop that looks quadratic but is not: a `while` inside a `for` whose pointer only moves forward. The pointer can move at most `n` times across the whole run, so the total is `O(n)`.

## From input size to algorithm

Ask how large the input can be. The answer narrows the choice of algorithm before you have thought of one. These are rough guides for compiled languages with a time limit of a second or two. Python is often many times slower, so lean one row safer.

| Input size up to | Complexity you can usually afford | What to think about |
|---|---|---|
| 10 | `O(n!)` | Try every order |
| 20 | `O(2^n)` | Try every subset, backtracking |
| 500 | `O(n^3)` | Three nested loops, some dynamic programming |
| 5,000 | `O(n^2)` | All pairs, two-dimensional dynamic programming |
| 1,000,000 | `O(n log n)` | Sorting, heaps, binary search |
| 100,000,000 | `O(n)` | One pass, hashing, two pointers |
| Far larger | `O(log n)` or `O(1)` | Binary search, a formula, or do not load it all |

### Signals that point to a pattern

```mermaid
flowchart TD
    S["What does the problem ask?"] --> A{"Need fast lookup or counting?"}
    A -->|Yes| H["Hash map or set"]
    A -->|No| B{"Sorted input, or a yes/no answer that flips once?"}
    B -->|Yes| BS["Binary search"]
    B -->|No| C{"A contiguous run of items?"}
    C -->|Yes| W["Sliding window or prefix sums"]
    C -->|No| D{"Repeatedly need the smallest or largest?"}
    D -->|Yes| HP["Heap"]
    D -->|No| E{"Connections between things?"}
    E -->|Yes| G["Graph search"]
    E -->|No| F["Try recursion, then cache repeated subproblems"]
```

This is a starting guess, not a rule. Each of these patterns gets its own article later in the coding track.

## A reusable interview template

Use this as a checklist you say out loud.

### Clarify

- What are the inputs and their types? How large can they be?
- What should happen with empty input, duplicates, negative numbers or bad data?
- Is the input sorted? Can I change it? Does it fit in memory?
- If several answers are valid, which one do you want?

### Plan

- "Here is a small example, and the answer I expect."
- "The simple approach is this. It costs this much time and space."
- "The repeated work is here. I can remove it with this data structure."
- "That gives this cost. Shall I code it?"

### Code

Keep a small skeleton in your head:

```python
def solve(items: list[int]) -> int:
    if not items:                 # agreed behaviour for empty input
        return 0

    state = {}                    # whatever must be remembered
    best = 0
    for i, value in enumerate(items):
        # 1. use what is already in state
        # 2. update the answer
        # 3. add the current item to state
        ...
    return best
```

Use clear names. Put a hard sub-step in its own small function. If you forget an exact library call, say so and state what you expect it to do.

### Test

- Trace your own example line by line, with the values of your variables.
- Then try empty input, one item, all equal items, and the largest size.
- When you find a bug, say what it is, then fix it. That is a good sign, not a failure.

### When you are stuck

Solve a smaller version by hand and watch what you do. Ask what you are computing twice. Ask what would be easy if the input were sorted, or if you already knew the answer for the first `n - 1` items. Say your thinking aloud, because the interviewer can only help with what they can hear.

## Worked problems

Try each one yourself for a few minutes before reading the solution.

### 1. Two numbers that add up to a target (easy)

Given a list of numbers and a target, return the positions of two different items whose sum is the target, or an empty list.

Simple approach: try every pair. `O(n^2)` time, `O(1)` space. The repeated work is searching the list again and again for one particular value, `target - x`. Remember what you have seen:

```python
def two_sum(nums: list[int], target: int) -> list[int]:
    seen: dict[int, int] = {}      # value -> position
    for i, x in enumerate(nums):
        if target - x in seen:
            return [seen[target - x], i]
        seen[x] = i
    return []
```

For `[2, 7, 11, 15]` and target 9: at position 0 we need 7, have not seen it, and store 2. At position 1 we need 2, have seen it, and return `[0, 1]`.

Cost: `O(n)` average time, `O(n)` space. You traded memory for speed. Edge cases: fewer than two items, and duplicates such as `[3, 3]` with target 6, which works because you look before you store.

The same idea in Go:

```go
func twoSum(nums []int, target int) (int, int, bool) {
    seen := make(map[int]int, len(nums))
    for i, x := range nums {
        if j, ok := seen[target-x]; ok {
            return j, i, true
        }
        seen[x] = i
    }
    return 0, 0, false
}
```

### 2. First character that appears only once (easy)

Return the position of the first non-repeating character in a string, or -1.

Calling `s.count(ch)` for every character is `O(n^2)`. Count everything once, then look again:

```python
from collections import Counter

def first_unique(s: str) -> int:
    counts = Counter(s)
    for i, ch in enumerate(s):
        if counts[ch] == 1:
            return i
    return -1
```

Cost: two passes, so `O(n)` time. Space is `O(k)`, where `k` is the number of different characters. If the alphabet is fixed, such as lowercase English letters, that is `O(1)`.

### 3. Busiest period in a log (medium)

You have request timestamps in seconds, already sorted. What is the largest number of requests inside any window of `window` seconds, where `window` is at least 1?

Counting from each starting point again is `O(n^2)`. Instead keep two positions and move them only forward:

```python
def max_per_window(timestamps: list[int], window: int) -> int:
    best = left = 0
    for right, t in enumerate(timestamps):
        while t - timestamps[left] >= window:
            left += 1
        best = max(best, right - left + 1)
    return best
```

For timestamps `[1, 2, 3, 10, 11, 30]` and a window of 5, the answer is 3, from the times 1, 2 and 3. Two requests exactly `window` seconds apart count as different windows.

Cost: `O(n)` time, because `left` moves at most `n` times in total, and `O(1)` extra space. Ask what happens if the log is not sorted: sorting adds `O(n log n)`. This pattern is called a sliding window.

### 4. Smallest capacity that finishes on time (medium to hard)

Jobs must run in the given order, one after another. Each job has a size. On each day you can process a total of at most `capacity`, and a job cannot be split. What is the smallest capacity that finishes within `days` days? Assume at least one job, positive sizes and `days` of at least 1.

Trying every capacity upwards works but can be very slow when sizes are large. The key observation: if a capacity is enough, every larger capacity is enough too. The answer to "is this enough?" flips from no to yes exactly once, so you can binary search for that point.

```python
def min_capacity(jobs: list[int], days: int) -> int:
    def days_needed(capacity: int) -> int:
        used, total = 1, 0
        for job in jobs:
            if total + job > capacity:
                used += 1
                total = 0
            total += job
        return used

    lo, hi = max(jobs), sum(jobs)   # hi always works
    while lo < hi:
        mid = (lo + hi) // 2
        if days_needed(mid) <= days:
            hi = mid                # works, try smaller
        else:
            lo = mid + 1            # too small
    return lo
```

For jobs 1 to 10 and 5 days, the answer is 15: the days are 1 to 5, then 6 and 7, then 8, then 9, then 10.

Cost: each check is `O(n)`, and the search takes `O(log S)` checks, where `S` is the sum of the sizes. Total `O(n log S)` time and `O(1)` extra space. This pattern is called binary search on the answer, and it appears in capacity planning questions.

## Common mistakes

### Coding before agreeing the problem

Wrong: start typing after the first sentence. Right: repeat the problem in your own words, confirm one example and one edge case, then plan.

### A list used as a set

Wrong, `O(n^2)`, because `x not in seen` scans a list:

```python
seen = []
for x in items:
    if x not in seen:
        seen.append(x)
```

Right, `O(n)` on average:

```python
seen = set()
unique = []
for x in items:
    if x not in seen:
        seen.add(x)
        unique.append(x)
```

For this exact task, `list(dict.fromkeys(items))` does the same and keeps the order.

### Removing from the front of a list

Wrong: `queue.pop(0)` shifts every remaining item. Right: use `collections.deque` and `popleft()`.

### Saying O(1) space while recursing or sorting

Recursion uses stack frames, and many sort functions use extra memory. Count them.

### Treating average as guaranteed

Say "`O(1)` on average" for hash lookups. If the input can be chosen by an attacker, mention collisions.

### Ignoring the size of the values

Loops that run up to a number `k`, not up to the number of items, cost `O(k)`. A list of three items with values in the billions can still be slow.

### Optimising the wrong thing

Speeding up an `O(n)` setup step changes nothing when an `O(n^2)` loop follows it. Find the dominant term first.

## Hands-on lab

Goal: see the difference between linear and quadratic growth with your own eyes, then diagnose a slow function.

You need Python 3. Nothing is installed or changed. Save this as `growth.py`:

```python
import time

def with_list(items):
    seen, out = [], []
    for x in items:
        if x not in seen:
            seen.append(x)
            out.append(x)
    return out

def with_set(items):
    seen, out = set(), []
    for x in items:
        if x not in seen:
            seen.add(x)
            out.append(x)
    return out

def measure(fn, n):
    data = list(range(n))
    start = time.perf_counter()
    fn(data)
    return time.perf_counter() - start

for n in (2_000, 4_000, 8_000, 16_000):
    print(f"{n:>6}  list {measure(with_list, n):.4f}s  set {measure(with_set, n):.5f}s")
```

Run `python3 growth.py`. This is the output from one run on an Apple M4 laptop:

```console
  2000  list 0.0074s  set 0.00008s
  4000  list 0.0318s  set 0.00018s
  8000  list 0.1207s  set 0.00026s
 16000  list 0.4723s  set 0.00045s
```

Your numbers will differ, but the shape should not. Each time `n` doubles, the list version takes about four times as long, which is the signature of `O(n^2)`. The set version grows roughly in step with `n`. Very small timings are noisy.

Verify your understanding by predicting the list time for 32,000 before you add it to the loop.

### Break it

This function is meant to report which users appear in both of two large lists. It passes small tests and hangs on large input:

```python
def common_users(today: list[str], yesterday: list[str]) -> list[str]:
    result = []
    for user in today:
        if user in yesterday and user not in result:
            result.append(user)
    return result
```

Find both hidden linear searches, state the current cost using two letters for the two list sizes, and rewrite it to run in linear time on average while keeping the order from `today`. Then time both versions to prove it.

### Cleanup

Delete `growth.py`.

## A real incident: Cloudflare and a regular expression, 2019

This is a public postmortem. It is a clear case of code whose cost grew much faster than its input.

Symptom: on 2 July 2019, CPU use on the cores serving web traffic in Cloudflare's network went to nearly 100%, and visitors to sites behind it received 502 errors.

Detection: a synthetic test of the web application firewall paged three minutes after a rule change was deployed, followed by alerts for failing end-to-end tests and a global drop in traffic. Some people first suspected an attack. Live CPU data showed the firewall was responsible.

Root cause: a new firewall rule contained a regular expression that backtracked enormously. A backtracking engine tries one way to match, and when that fails, steps back and tries another. The postmortem reduces the critical part to `.*.*=.*` and counts the steps:

| Input | Steps to match |
|---|---|
| `x=x` | 23 |
| `x=xx` | 33 |
| `x=xxx` | 45 |
| `x=` followed by 20 `x` characters | 555 |

The input grows by one character at a time, but the extra work per character keeps increasing. A slightly different pattern, `.*.*=.*;`, needed 5,353 steps for the 20 character case, which did not even match.

Contributing factors listed by Cloudflare included: a CPU usage protection had been removed by mistake during a refactoring, the regular expression engine had no complexity guarantee, tests did not detect excessive CPU use, and the rule went to the whole network at once without a staged rollout.

Fix: they used a global switch to turn off the firewall component, and traffic and CPU recovered by 14:09 UTC. The postmortem says the outage lasted 27 minutes.

Prevention: restoring the CPU protection, reviewing existing rules, adding performance profiling to tests, staged rollouts, and moving to an engine with run time guarantees.

Lessons for you: the cost of one line can depend on the input in ways that small tests never show. Test with long and hostile inputs, not only typical ones, and know the guarantees of the libraries you call.

Source: [Details of the Cloudflare outage on July 2, 2019](https://blog.cloudflare.com/details-of-the-cloudflare-outage-on-july-2-2019/).

## Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| Right on small input, times out on large | Complexity too high for the limits | Count nested loops and hidden linear calls |
| Memory limit exceeded | Storing all pairs, or copying slices | What grows with `n`, and whether indexes would do |
| `RecursionError` in Python | Recursion deeper than the interpreter allows, about 1,000 by default | Rewrite with a loop or an explicit stack |
| Loop never ends | A binary search bound or pointer does not move | Trace a case with two items |
| Off by one answer | Unclear whether a boundary is included | Write the meaning of each index in a comment |
| Fails only on some inputs | Empty input, one item, duplicates, negatives | Run each edge case by hand |
| Fast in testing, slow in production | Test data too small or too kind | Test with realistic size and worst case data |

## At scale

Senior candidates are expected to say where Big O stops being enough.

### What Big O leaves out

- Constants matter at real sizes. An `O(n)` solution that makes a network call per item is slower than an `O(n log n)` one that works in memory.
- Memory layout matters. Walking an array is usually much faster than following pointers across memory, because nearby data is already in the CPU cache.
- Disk and network come first. Count round trips. One query inside a loop over `n` rows is the familiar "N+1 query" problem; fetching in batches fixes it.

### When the data does not fit

Ask what changes if the input is far larger than memory:

- Process it as a stream, keeping only a summary.
- Sort it in chunks on disk and merge the chunks.
- Split it by a hash of the key across machines, so each key is handled in one place.
- Accept an approximate answer from a compact structure, such as a Bloom filter for membership or HyperLogLog for counting distinct items.

The log problem above is a good example. A service receiving requests continuously cannot keep every timestamp for ever. It keeps a queue of the timestamps inside the window, or counts per second in buckets, trading some precision for bounded memory.

### Trade-offs to say out loud

| You gain | You often pay |
|---|---|
| Speed, through hashing or caching | Memory, and stale data for caches |
| Less memory, by streaming | Only one pass, fewer questions you can answer |
| Fast queries, through indexing or presorting | Time and space up front, slower updates |
| Parallel throughput | Coordination, uneven partitions and harder failures |

### In production code

- Bound the inputs that users control: length, count and nesting depth.
- Put timeouts and resource limits around work whose cost depends on the data.
- Profile before optimising, and keep a test with large input for code that must stay fast.

## Practice list and interview questions

### Practice problems

These are well-known problems you can find by name on common practice sites. Practise the whole routine, not only the code, and give yourself 20 to 40 minutes each.

| Problem | Difficulty | What it trains |
|---|---|---|
| Two Sum | Easy | Trading memory for time |
| Valid Anagram | Easy | Counting |
| Contains Duplicate | Easy | Sets |
| Best Time to Buy and Sell Stock | Easy | One pass with a running value |
| Group Anagrams | Medium | Choosing a good hash key |
| Product of Array Except Self | Medium | Reusing work from both directions |
| Longest Substring Without Repeating Characters | Medium | Sliding window |
| Koko Eating Bananas | Medium | Binary search on the answer |
| Capacity To Ship Packages Within D Days | Medium | The same idea as worked problem 4 |
| Trapping Rain Water | Hard | Improving from quadratic to linear |

### Interview questions

Answer each out loud before reading the outlines.

#### Basic

1. What does `O(n log n)` mean, and where does it come from?
   - Follow-up: why do constants not appear?
2. What is the difference between time and space complexity?
   - Follow-up: does recursion count towards space?

#### Intermediate

3. Is appending to a dynamic array `O(1)`?
   - Follow-up: what would happen if it grew by a fixed number of slots each time?
4. When is a hash map lookup not `O(1)`?
   - Follow-up: what could an attacker do with that?
5. A `while` loop sits inside a `for` loop. Is it necessarily `O(n^2)`?
   - Follow-up: show how you would argue it.

#### Senior and staff

6. Your `O(n^2)` solution passes. The input grows a thousand times. What do you do?
   - Follow-up: the data no longer fits on one machine. Now what?
7. Two solutions are `O(n)` and `O(n log n)`. Can the second be the better choice?

#### Live problem

8. "Given a large log file of request lines, print the ten client addresses with the most requests." Clarify it, give a simple solution and a better one, state the costs, and say what changes if the file is 500 GB.

## Answer outlines

### 1. `O(n log n)`

The work grows a little faster than linearly. It typically comes from splitting the data into halves repeatedly, giving `log n` levels, with `O(n)` work per level, as in merge sort. Constants are dropped because Big O describes growth, and constants depend on the machine and language.

### 2. Time and space

Time is how the number of steps grows, space is how memory grows. Report auxiliary space and include recursion depth.

### 3. Appending

Amortized `O(1)` when capacity grows by a constant factor, because the total copying is proportional to `n`. Growing by a fixed number of slots copies every few appends, which adds up to `O(n^2)` over `n` appends.

### 4. Hash map lookup

It is `O(n)` in the worst case, when many keys collide. Hashing and comparing a long key also costs time in proportion to its length. An attacker who can choose keys might force collisions to use up CPU. Randomised hashing and input limits reduce the risk.

### 5. Nested loops

Not necessarily. If the inner pointer only moves forward and is never reset, it moves at most `n` times in total, so the whole thing is `O(n)`.

### 6. A thousand times more data

A quadratic solution now does a million times more work. Improve the algorithm with hashing, sorting or a window before adding hardware. When one machine is not enough, partition by key, aggregate locally and merge, and discuss uneven keys and failures.

### 7. `O(n log n)` over `O(n)`

Yes, if it uses much less memory, has smaller constants at real sizes, has a better worst case or is much simpler. State which of these applies.

### 8. Top ten addresses

Clarify the log format, what counts as a request and how to handle ties and bad lines. Simple solution: count with a hash map, then sort the counts, `O(n + u log u)` for `n` lines and `u` distinct addresses. Better: keep a heap of size ten, `O(n + u log 10)`, which is effectively `O(n)`. Read line by line so memory depends on `u`, not on file size. For 500 GB, check whether the counts fit in memory. If not, partition lines by a hash of the address into smaller files or across machines, count each part, and merge the top tens. That is exact because each address lives in exactly one part.

A compact version of the in-memory solution:

```python
import heapq
from collections import Counter
from collections.abc import Iterable

def top_clients(lines: Iterable[str], k: int = 10) -> list[tuple[str, int]]:
    counts: Counter[str] = Counter()
    for line in lines:
        parts = line.split(maxsplit=1)
        if parts:                      # skip blank lines
            counts[parts[0]] += 1
    return heapq.nlargest(k, counts.items(), key=lambda item: item[1])
```

This assumes the address is the first field on each line. Pass it an open file object, so the file is read one line at a time.

## Quick recall

- Big O is how work grows with input size.
- Sequential steps add. Nested steps multiply.
- Halving gives `log n`.
- Include hidden loops and recursion depth.
- Check the input limits before choosing an algorithm.
- Clarify, example, simple solution, improve, code, test, state costs.
- A monotonic pointer makes a nested loop linear.

Review these after 1, 3, 7, 21 and 60 days:

1. Name the classes from constant to factorial in order.
2. What is the cost of `x in some_list`?
3. Why is appending amortized `O(1)`?
4. What is auxiliary space?
5. When can you binary search on the answer?
6. What input size rules out `O(n^2)` in an interview?
7. What do you do before writing any code?
8. What made Cloudflare's regular expression dangerous?

## Wrapping up and further reading

Complexity analysis is a habit more than a theory: before you write a loop, ask how many times it runs when the input is large. Pair that with a calm routine in the interview and you will be able to explain not only what your code does, but why it is the right code. The rest of the coding track teaches the individual patterns.

Further reading:

- [Python documentation: time complexity of built-in types](https://docs.python.org/3/builtins/time-complexity.html)
- [Python documentation: collections.deque](https://docs.python.org/3/library/collections.html#collections.deque)
- [Python documentation: heapq](https://docs.python.org/3/library/heapq.html)
- [MIT OpenCourseWare: Introduction to Algorithms, 6.006](https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/)
- [Cloudflare postmortem, July 2019](https://blog.cloudflare.com/details-of-the-cloudflare-outage-on-july-2-2019/)
