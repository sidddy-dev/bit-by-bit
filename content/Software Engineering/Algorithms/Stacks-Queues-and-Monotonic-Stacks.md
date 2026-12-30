---
title: "Stacks, queues and monotonic stacks: handling things in the right order"
date: 2026-12-29
tags: algorithms, coding, stack, queue, monotonic stack, python, go, interview
---

Your editor knows that a closing bracket is in the wrong place. Your browser's back button returns you to the last page, not the first. A worker takes jobs in the order they arrived. And an interviewer asks, for every day in a list, how long until a warmer one, expecting something better than checking every later day. What connects these?

The short answer is that each depends on the order in which you take things back out. A stack returns the newest item first. A queue returns the oldest first. A monotonic stack keeps only the items that could still matter, in sorted order, and that turns many slow double loops into a single pass.

## Why it matters

Stacks and queues appear in parsing, undo, function calls, tree and graph traversal, and every system that buffers work. Monotonic stacks are a common medium-to-hard interview pattern that looks difficult until you have seen it once.

This article builds on [arrays and hashing](Arrays-Strings-and-Hashing.md) and on [complexity analysis](Complexity-Analysis-and-the-Coding-Interview-Approach.md). The monotonic deque also solves a case the [sliding window](Sliding-Window.md) template cannot.

## The pieces involved

```mermaid
flowchart LR
    subgraph stack["Stack: last in, first out"]
        P["push"] --> T["top"] --> O["pop"]
    end
    subgraph queue["Queue: first in, first out"]
        E["add at the back"] --> M["waiting items"] --> D["take from the front"]
    end
```

A stack is like a pile of plates: you add and remove at the top. A queue is like a line at a counter: you join at the back and are served from the front. A deque, short for double-ended queue, lets you add and remove at both ends.

| Structure | Python | Go | Cost of add and remove |
|---|---|---|---|
| Stack | `list` with `append` and `pop` | slice with `append` and reslice | `O(1)` amortised |
| Queue | `collections.deque` | slice, ring buffer or channel | `O(1)` |
| Deque | `collections.deque` | slice or ring buffer | `O(1)` at both ends |

Amortised means averaged over many operations: an occasional one is slow, such as when a list grows, but the average stays constant.

## Recognising the pattern

| The question says | Think of |
|---|---|
| Matching or nested pairs | Stack |
| Undo, or go back to the most recent | Stack |
| Process in arrival order, or level by level | Queue |
| Next or previous greater or smaller element | Monotonic stack |
| Maximum or minimum of every window | Monotonic deque |
| How far can each bar or value extend | Monotonic stack |

```mermaid
flowchart TD
    Q["Does the newest item need handling first?"] -->|Yes| S["Stack"]
    Q -->|No| F["Does the oldest need handling first?"]
    F -->|Yes| QU["Queue"]
    F -->|No| N["Looking for the nearest larger or smaller?"]
    N -->|Yes| M["Monotonic stack or deque"]
    N -->|No| O["Consider a heap or another structure"]
```

## Reusable templates

### Stack: match what was opened last

```python
def balanced(text):
    pairs = {")": "(", "]": "[", "}": "{"}
    stack = []
    for ch in text:
        if ch in "([{":
            stack.append(ch)
        elif ch in pairs:
            if not stack or stack.pop() != pairs[ch]:
                return False
    return not stack
```

### Queue

```python
from collections import deque

queue = deque(["first", "second"])
queue.append("third")
print(queue.popleft())  # first
```

### Monotonic stack: next greater value

For each position, find the first larger value to its right. Keep a stack of positions still waiting for an answer. When a larger value arrives, it answers everyone smaller at the top.

```python
def next_greater(nums):
    answer = [-1] * len(nums)
    waiting = []  # indexes without an answer yet
    for i, x in enumerate(nums):
        while waiting and nums[waiting[-1]] < x:
            answer[waiting.pop()] = x
        waiting.append(i)
    return answer
```

The same in Go:

```go
func nextGreater(nums []int) []int {
	answer := make([]int, len(nums))
	for i := range answer {
		answer[i] = -1
	}
	var waiting []int
	for i, x := range nums {
		for len(waiting) > 0 && nums[waiting[len(waiting)-1]] < x {
			answer[waiting[len(waiting)-1]] = x
			waiting = waiting[:len(waiting)-1]
		}
		waiting = append(waiting, i)
	}
	return answer
}
```

Here -1 means "none". If -1 can be a real value, return positions or use a different marker.

Trace `[2, 1, 5, 3]`:

| Value | Popped and answered | Stack of waiting values |
|---|---|---|
| 2 | nothing | 2 |
| 1 | nothing | 2, 1 |
| 5 | 1 then 2, answer 5 | 5 |
| 3 | nothing | 5, 3 |

The result is `[5, 5, -1, -1]`. The values on the stack never increase from bottom to top, which is what "monotonic" means here.

### Why it is linear

There is a `while` inside a `for`, but each position is pushed once and popped at most once. That is at most `2n` operations, so `O(n)`. Say this out loud: it is the follow-up you will get.

## Worked problems

### 1. Balanced brackets (easy)

Use `balanced` above. For `{[()]}` it returns true, and for `([)]` false.

Cost: `O(n)` time and space. Edge cases: an empty string is balanced, a lone closer fails on the empty stack check, and unclosed openers fail at the end.

### 2. A queue from two stacks (easy)

Push onto one stack. To remove, pop from a second. When the second is empty, move everything across, which reverses the order.

```python
class TwoStackQueue:
    def __init__(self):
        self.inbox, self.outbox = [], []

    def push(self, item):
        self.inbox.append(item)

    def pop(self):
        if not self.outbox:
            while self.inbox:
                self.outbox.append(self.inbox.pop())
        return self.outbox.pop()
```

Cost: each item is moved across once, so `pop` is `O(1)` amortised, although one call can be `O(n)`. Edge case: popping an empty queue raises `IndexError`.

### 3. Days until a warmer day (medium)

For each day, how many days until a strictly warmer one? Store positions, so you can subtract.

```python
def days_until_warmer(temps):
    answer = [0] * len(temps)
    waiting = []
    for today, temp in enumerate(temps):
        while waiting and temps[waiting[-1]] < temp:
            earlier = waiting.pop()
            answer[earlier] = today - earlier
        waiting.append(today)
    return answer
```

For `[73, 74, 75, 71, 69, 72, 76, 73]` the answer is `[1, 1, 4, 2, 1, 1, 0, 0]`. Cost: `O(n)` time and space. Edge cases: equal temperatures do not count as warmer, and days with no warmer day stay 0.

### 4. Largest rectangle in a histogram (hard)

Given bar heights, find the largest rectangle that fits under them. A bar's rectangle stretches until a lower bar on each side. Keep positions with increasing heights. When a lower bar arrives, the taller ones can extend no further right.

```python
def largest_rectangle(heights):
    best = 0
    stack = []  # positions, with increasing heights
    for i, h in enumerate(heights + [0]):
        while stack and heights[stack[-1]] >= h:
            height = heights[stack.pop()]
            width = i if not stack else i - stack[-1] - 1
            best = max(best, height * width)
        stack.append(i)
    return best
```

The extra 0 at the end forces every bar to be popped. After popping, the new top is the nearest lower bar on the left, and `i` is the nearest on the right.

For `[2, 1, 5, 6, 2, 3]` the answer is 10, from the bars of height 5 and 6 at height 5. Cost: `O(n)` time and space. Edge cases: an empty list gives 0, and equal heights are handled because the later pop computes the full width.

### 5. Maximum of every window (hard)

For each window of `k` values, report the largest. Keep a deque of positions whose values decrease from front to back. The front is always the maximum.

```python
from collections import deque

def window_maximums(nums, k):
    window = deque()  # positions, values decreasing
    result = []
    for i, x in enumerate(nums):
        while window and nums[window[-1]] <= x:
            window.pop()
        window.append(i)
        if window[0] <= i - k:
            window.popleft()
        if i >= k - 1:
            result.append(nums[window[0]])
    return result
```

For `[1, 3, -1, -3, 5, 3, 6, 7]` with `k = 3` the answer is `[3, 3, 5, 5, 6, 7]`.

Why discard from the back? A smaller value that arrived earlier can never be the maximum again, because the newer one is at least as large and will stay longer. Cost: `O(n)` time and `O(k)` space. Edge cases: `k` of 1 returns the input, and check that `k` is between 1 and the length.

```mermaid
flowchart LR
    N["New value arrives"] --> R["Remove smaller values from the back"]
    R --> A["Add it at the back"]
    A --> E["Remove the front if it left the window"]
    E --> F["Front is the maximum"]
```

## Common mistakes

### Using a list as a queue

Wrong: `items.pop(0)`, which shifts every remaining item, `O(n)` each time. Right: `deque.popleft()`, which is `O(1)`.

### Popping without checking

Wrong: `stack.pop()` on input you have not checked. Right: test `if not stack` first, and decide what an empty stack means.

### Forgetting what is left at the end

A bracket checker that never checks the final stack accepts `((`. For histograms, the bars still on the stack must be processed, which the extra 0 does.

### Storing values when you need positions

If the answer involves distance or a window, store positions. You can always look up the value.

### Getting strictness wrong

`<` and `<=` differ when values repeat. Decide whether equal counts, then test with duplicates.

### Deep recursion

Recursion uses the call stack, and Python limits its depth to about 1,000 by default. Deeply nested input raises `RecursionError`:

```python
def depth(node):
    return 1 + max((depth(child) for child in node), default=0)
```

Use your own stack instead:

```python
def depth_without_recursion(tree):
    deepest = 0
    stack = [(tree, 1)]
    while stack:
        node, level = stack.pop()
        deepest = max(deepest, level)
        stack.extend((child, level + 1) for child in node)
    return deepest
```

Go's stacks grow as needed, up to a large limit, 1 GB by default on 64-bit systems, after which the program dies. Depth from untrusted input should be limited in any language.

## Hands-on lab

Goal: find a subtle bug by random testing, see why a list is a poor queue and watch a queue grow when work arrives faster than it is done.

You need Python 3. Nothing is installed or changed.

### Break it

This passes the usual temperature example. Save it as `bug_hunt.py`:

```python
import random

def brute(temps):
    return [next((j - i for j in range(i + 1, len(temps)) if temps[j] > t), 0)
            for i, t in enumerate(temps)]

def buggy(temps):
    answer = [0] * len(temps)
    waiting = []
    for today, temp in enumerate(temps):
        while waiting and temps[waiting[-1]] <= temp:
            earlier = waiting.pop()
            answer[earlier] = today - earlier
        waiting.append(today)
    return answer

usual = [73, 74, 75, 71, 69, 72, 76, 73]
print("usual example correct:", buggy(usual) == brute(usual))

random.seed(1)
for trial in range(10_000):
    temps = [random.randint(70, 73) for _ in range(random.randint(1, 5))]
    if buggy(temps) != brute(temps):
        print("trial", trial, temps, "got", buggy(temps), "want", brute(temps))
        break
```

Run `python3 bug_hunt.py`. Find the one character at fault and explain it before fixing it.

### Measure it

Save as `queue_speed.py`:

```python
import time
from collections import deque

for size in (50_000, 100_000):
    items = list(range(size))
    start = time.perf_counter()
    while items:
        items.pop(0)
    slow = time.perf_counter() - start

    items = deque(range(size))
    start = time.perf_counter()
    while items:
        items.popleft()
    fast = time.perf_counter() - start

    print(f"{size} items: list {slow:.3f}s, deque {fast:.3f}s")
```

Predict what doubling the size does to each, then run it.

### Watch a backlog

Save as `backlog.py`. It runs in simulated time, so it finishes at once:

```python
from collections import deque

def simulate(limit=None, ticks=60, arrive=100, serve=80):
    queue = deque()
    rejected = waited = 0
    for now in range(ticks):
        for _ in range(arrive):
            if limit is not None and len(queue) >= limit:
                rejected += 1
            else:
                queue.append(now)
        for _ in range(min(serve, len(queue))):
            waited = now - queue.popleft()
    print(f"limit={limit}: backlog {len(queue)}, last wait {waited}, rejected {rejected}")

simulate()
simulate(limit=400)
```

Run it, then change `ticks` to 600. Without a limit, the backlog and the waiting time keep growing. With a limit, both stay flat and the excess is rejected instead. Which would your users prefer?

### Cleanup

Delete the three files.

## A real incident: Slack's job queue locks up

Slack's engineers described this in a post about redesigning their job queue. Web requests put slow work, such as notifications and link previews, on a queue held in Redis, and workers processed it.

What happened: contention in the database made jobs run slowly. Jobs arrived faster than they finished, so the queue grew until Redis reached its memory limit.

Impact: with no free memory, no new jobs could be added, so features that depended on the queue failed.

The trap: taking a job off the queue also needed a little free memory, to move it to a list of jobs in progress. So even after the database problem was fixed, the queue stayed stuck and needed extensive manual work to recover.

```mermaid
flowchart LR
    DB["Slow database"] --> W["Workers fall behind"]
    W --> G["Queue grows"]
    G --> M["Memory full"]
    M --> A["Cannot add jobs"]
    M --> R["Cannot remove jobs either"]
```

The post also notes that removing a job took work proportional to the queue's length, so a long queue became harder to empty.

Response: the team added Kafka, a durable log on disk, in front of Redis to absorb build-up, and later separated job execution from Redis, so each could scale.

Lessons:

- A queue only absorbs a burst. If arrivals exceed capacity for long, something must give.
- Set a limit and decide what happens at the limit, before it is reached.
- Check that draining a full queue needs no resource the full queue has used up.
- A cost that grows with queue length is dangerous exactly when the queue is long.

Source: [Slack Engineering: Scaling Slack's job queue](https://slack.engineering/scaling-slacks-job-queue/).

## Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| Pop from empty list error | Missing emptiness check | Inputs that start with a closer |
| Wrong only with repeated values | `<` against `<=` | A test with duplicates |
| Last few answers missing | Stack not drained | Sentinel or a final loop |
| Window maximum too old | Expired position not removed | Compare the front with `i - k` |
| Slow on large input | `pop(0)` or a nested scan | Use a deque, check each item is popped once |
| Recursion error | Input too deep | Explicit stack and a depth limit |
| Memory grows steadily | Producer faster than consumer | Queue length and age of the oldest item |

## At scale

### Queues between services

A queue decouples a producer from a consumer: each can fail or slow down for a while without stopping the other. The queue length is then the most honest sign of health.

- Bound it. When full, reject, drop the oldest, or make the producer wait. This pushing back is called backpressure.
- Watch the age of the oldest item, not only the count.
- Move items that keep failing to a dead letter queue, so they do not block the rest.
- Expect redelivery. Make consumers safe to run twice on the same item.
- Plan the recovery. After an outage, a large backlog competes with fresh work.

How long a backlog takes to clear is the backlog divided by spare capacity. A backlog of 600,000 jobs, with 1,000 arriving and 1,200 handled a second, takes 3,000 seconds. The [estimation article](../System%20Design/Back-of-the-Envelope-Estimation.md) covers this style of working.

### Trade-offs

| Choice | You gain | You pay |
|---|---|---|
| Large queue | Survives longer bursts | Long waits, stale work, more memory |
| Small queue | Fast failure, low waiting | More rejected work |
| Durable queue on disk | Survives restarts and memory limits | More latency and operations |
| Last in, first out under overload | Recent requests still succeed | Old requests starve |

### Stacks in production

Stack traces, call depth limits and parsers of untrusted data are all stack problems. Put a limit on nesting depth for JSON, XML or similar input from outside.

## Practice list and interview questions

### Practice problems

| Problem | Level | Idea |
|---|---|---|
| Valid Parentheses | Easy | Stack |
| Implement Queue using Stacks | Easy | Two stacks |
| Min Stack | Medium | Store the minimum beside each item |
| Simplify Path | Medium | Stack of directory names |
| Evaluate Reverse Polish Notation | Medium | Stack of operands |
| Decode String | Medium | Stack of partial results |
| Daily Temperatures | Medium | Monotonic stack |
| Next Greater Element II | Medium | Monotonic stack, two passes |
| Asteroid Collision | Medium | Stack simulation |
| Sliding Window Maximum | Hard | Monotonic deque |
| Largest Rectangle in Histogram | Hard | Monotonic stack |

### Interview questions

#### Basic

1. What is the difference between a stack and a queue? Give a use of each.
   - Follow-up: why not use a Python list as a queue?
2. How would you check that brackets are balanced?
   - Follow-up: report the position of the first error.

#### Intermediate

3. Build a queue from two stacks. What does `pop` cost?
   - Follow-up: what is the worst case for a single call?
4. Design a stack that returns its minimum in `O(1)`.
   - Follow-up: what about repeated minimum values?
5. Explain why a monotonic stack is `O(n)`.

#### Senior and staff

6. Find the maximum of every window in a stream too fast to store.
   - Follow-up: what if the window is defined by time?
7. A queue between two services keeps growing. What do you do?
   - Follow-up: how long will it take to drain?
8. When would you serve the newest request first?

#### Live problem

9. "Build a rate limiter that allows at most `k` requests in any 60 second span." Code it, then discuss running it on several servers.

## Answer outlines

### 1. Stack and queue

A stack returns the newest first: undo, call frames, matching. A queue returns the oldest first: job processing, breadth-first search. `list.pop(0)` is `O(n)`.

### 2. Brackets

Push openers, and on a closer check the top. At the end the stack must be empty. To report a position, push positions, and report the first bad closer or else the earliest unclosed opener.

### 3. Two stacks

Push to the inbox, pop from the outbox, refill when empty. `O(1)` amortised, `O(n)` for the call that transfers.

### 4. Min stack

Store with each item the minimum at that depth, or keep a second stack of minimums, pushing when the new value is less than or equal to the current minimum, so repeats work.

### 5. Linear time

Each element is pushed once and popped at most once, so the total work across all inner loops is bounded by `n`.

### 6. Streaming maximum

A monotonic deque needs memory only for candidates, at most the window size. For time windows, store timestamps and expire from the front by time. Across machines, keep each partition's maximum and combine them.

### 7. Growing queue

Compare arrival and completion rates. Find why consumers slowed, add consumers if the dependency can take it, apply a limit and shed or delay low priority work. Drain time is backlog divided by the spare rate.

### 8. Newest first

Under overload, when old requests have probably been abandoned by their callers. Combine it with expiry, so ancient work is dropped, and check that nothing requires ordering.

### 9. Sliding log rate limiter

Keep a deque of timestamps per client, remove those older than 60 seconds, and allow if fewer than `k` remain. It is exact but uses memory per request. Across servers, keep the state in a shared store with atomic updates, or give each server a share of the limit. The [rate limiter design](../System%20Design/Design-a-Rate-Limiter.md) compares algorithms.

## Quick recall

- Stack: newest first. Queue: oldest first.
- Use `deque` for queues in Python.
- Monotonic stack: pop everything the new value beats.
- Store positions when distance or windows matter.
- Each item in once and out once means `O(n)`.
- Bound every queue and decide what happens when it is full.

Review these after 1, 3, 7, 21 and 60 days:

1. Why is `list.pop(0)` slow?
2. What order do the values have in a next greater element stack?
3. Why does the histogram solution append a 0?
4. Why can smaller, older values leave the window deque?
5. What does amortised `O(1)` mean?
6. What is backpressure?
7. How do you estimate the time to drain a backlog?
8. Why did Slack's full queue stay stuck after the database recovered?

## Wrapping up and further reading

When a problem asks about the nearest, the latest or the next in line, decide the removal order first. If you catch yourself scanning back and forth for the next bigger thing, try keeping the unanswered items on a stack. And for any queue you build at work, ask what happens when it is full.

Further reading:

- [Python documentation: collections.deque](https://docs.python.org/3/library/collections.html#collections.deque)
- [Python documentation: recursion limit](https://docs.python.org/3/library/sys.html#sys.setrecursionlimit)
- [Go documentation: SetMaxStack](https://pkg.go.dev/runtime/debug#SetMaxStack)
- [Amazon Builders' Library: avoiding insurmountable queue backlogs](https://aws.amazon.com/builders-library/avoiding-insurmountable-queue-backlogs/)
- [Slack Engineering: Scaling Slack's job queue](https://slack.engineering/scaling-slacks-job-queue/)
