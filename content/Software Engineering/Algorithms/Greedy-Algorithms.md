---
title: "Greedy algorithms: when taking the best now is enough"
date: 2026-12-29
tags: algorithms, coding, greedy, interview
---

You have coins of 1, 3 and 4 and need to make 6. Taking the biggest coin first gives 4, 1, 1: three coins. But 3, 3 uses two. Yet with everyday currency, biggest first works. When can you trust the obvious choice?

The short answer is that a greedy algorithm makes the choice that looks best now and never revisits it. It is correct only when you can show that this choice never rules out the best answer. Without that argument, you have a guess.

## Why it matters

Greedy problems are short to code and easy to get wrong. Interviewers care about your reasoning: why this choice is safe, or a counterexample showing that it is not. Many well-known algorithms are greedy, including Dijkstra, Kruskal and scheduling by earliest finish.

This builds on [intervals](Intervals.md), [heaps](Heaps-and-Priority-Queues.md) and [shortest paths](Shortest-Paths.md).

## The pieces involved

```mermaid
flowchart TD
    A["Choose a rule: largest, earliest end, smallest ratio"] --> B["Try small cases and hunt for a counterexample"]
    B -->|Found one| C["Change the rule or use dynamic programming"]
    B -->|None| D["Argue why the choice is safe"]
    D --> E["Sort or use a heap, then one pass"]
```

### Two ways to prove it

**Exchange argument.** Take any best solution. Show that swapping one of its choices for the greedy choice does not make it worse. Repeat until it equals the greedy solution.

**Staying ahead.** Show that after each step the greedy solution is at least as far along as any other.

For meetings: choosing the one that ends first leaves at least as much time as any other first choice, so a best solution can use it instead.

## Recognising the pattern

| The problem says | Likely rule |
|---|---|
| Maximum number of non-overlapping items | Earliest end first |
| Minimise total waiting time | Shortest job first |
| Deadlines, minimise the worst lateness | Earliest deadline first |
| Can you reach the end? | Track the farthest reach |
| Repeatedly combine the two smallest | A min-heap |
| Take parts of items for maximum value | Highest value per unit weight |
| Circular route with enough supply | Restart after the first failure |

Signs that greedy is **not** enough: choices interact, such as whole items in a knapsack; you need to count all ways; or a small counterexample appears. Then think of dynamic programming.

## Worked problems

### 1. Can you reach the end? (medium)

`jumps[i]` is the longest jump from position `i`.

```python
def can_reach_end(jumps):
    farthest = 0
    for i, jump in enumerate(jumps):
        if i > farthest:
            return False
        farthest = max(farthest, i + jump)
    return True
```

Everything up to `farthest` is reachable, so only that number matters. `O(n)` time, constant space.

### 2. Fewest jumps (medium)

```python
def fewest_jumps(jumps):
    steps, window_end, farthest = 0, 0, 0
    for i in range(len(jumps) - 1):
        farthest = max(farthest, i + jumps[i])
        if i == window_end:
            if farthest == i:
                return -1
            steps, window_end = steps + 1, farthest
    return steps
```

It is breadth first search without a queue: each window holds the positions reachable in the same number of jumps.

### 3. Gas station (medium)

Stations form a circle. At station `i` you gain `gas[i]` and spend `cost[i]` to reach the next. Where can you start and complete the loop?

```python
def starting_station(gas, cost):
    if sum(gas) < sum(cost):
        return -1
    start = tank = 0
    for i, (g, c) in enumerate(zip(gas, cost)):
        tank += g - c
        if tank < 0:
            start, tank = i + 1, 0
    return start
```

If you run dry at `i` starting from `s`, no station between `s` and `i` can work either, since you arrived at each with fuel to spare. So skip them all. With enough total fuel, the remaining candidate must succeed.

### 4. Task scheduling with cooldown (medium)

Each task takes one unit, and identical tasks need `n` units between them. What is the shortest total time?

```python
from collections import Counter

def least_time(tasks, n):
    if not tasks:
        return 0
    counts = Counter(tasks).values()
    most = max(counts)
    tied = sum(1 for count in counts if count == most)
    return max(len(tasks), (most - 1) * (n + 1) + tied)
```

The most frequent task forces a skeleton of `most - 1` blocks of length `n + 1`, plus a final row holding every task tied for most frequent. Other tasks fill the gaps, and if there are too many to fit, no idle time is needed.

### 5. Join files at the lowest cost (medium)

Merging two files costs the sum of their sizes. Merge all files as cheaply as possible.

```python
import heapq

def merge_cost(sizes):
    heap = list(sizes)
    heapq.heapify(heap)
    total = 0
    while len(heap) > 1:
        combined = heapq.heappop(heap) + heapq.heappop(heap)
        total += combined
        heapq.heappush(heap, combined)
    return total
```

Small files are merged early, so their bytes are copied most often. This is the idea behind Huffman coding.

### 6. Hand out candies (hard)

Children stand in a line with ratings. Each gets at least one candy, and a child rated higher than a neighbour gets more than that neighbour.

```python
def fewest_candies(ratings):
    candies = [1] * len(ratings)
    for i in range(1, len(ratings)):
        if ratings[i] > ratings[i - 1]:
            candies[i] = candies[i - 1] + 1
    for i in range(len(ratings) - 2, -1, -1):
        if ratings[i] > ratings[i + 1]:
            candies[i] = max(candies[i], candies[i + 1] + 1)
    return sum(candies)
```

One pass satisfies every left neighbour, the other every right neighbour. Taking the maximum satisfies both, and each value is the smallest allowed.

## Common mistakes

### No argument

"It seems right" is not enough. Say why.

### The wrong sort key

Sorting by start, or by length, fails for choosing meetings.

### Greedy for whole items

The best value per weight can leave space that a different set would fill.

### Forgetting the impossible case

Check for no solution before returning a position or count.

### Revisiting choices in your head

If you need to undo a choice, it is not a greedy problem.

## Hands-on lab

Goal: hunt for counterexamples by computer, a useful habit for checking a greedy idea.

You need Python 3.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > hunt.py <<'EOF'
from itertools import combinations

def greedy_coins(coins, amount):
    used = 0
    for coin in sorted(coins, reverse=True):
        used += amount // coin
        amount %= coin
    return used

def best_coins(coins, amount):
    best = [0] + [10**9] * amount
    for value in range(1, amount + 1):
        best[value] = 1 + min((best[value - c] for c in coins if c <= value), default=10**9)
    return best[amount]

def first_failure(coins, limit=100):
    for amount in range(1, limit):
        if greedy_coins(coins, amount) != best_coins(coins, amount):
            return amount, greedy_coins(coins, amount), best_coins(coins, amount)
    return None

print("coins 1,5,10,25:", first_failure([1, 5, 10, 25]))
print("coins 1,3,4:    ", first_failure([1, 3, 4]))

meetings = [(0, 10), (1, 3), (4, 6), (7, 9)]

def pick(order):
    chosen = []
    for start, end in order:
        if all(end <= s or start >= e for s, e in chosen):
            chosen.append((start, end))
    return len(chosen)

best = max(k for k in range(len(meetings) + 1)
           for group in combinations(meetings, k)
           if all(a[1] <= b[0] or b[1] <= a[0] for a, b in combinations(group, 2)))
print("by start time:", pick(sorted(meetings)), "| by end time:",
      pick(sorted(meetings, key=lambda m: m[1])), "| best:", best)
EOF
python3 hunt.py
```

It prints:

```text
coins 1,5,10,25: None
coins 1,3,4:     (6, 3, 2)
by start time: 1 | by end time: 3 | best: 3
```

`None` means no failure was found below 100, which is evidence, not a proof.

### Break it

- Find another coin set where greedy fails, using three coins.
- Write a brute force for the gas station problem and compare on random input.
- Try "shortest meeting first" for choosing meetings and find the counterexample.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Where it shows up

- Schedulers that pick the earliest deadline or highest priority next.
- Bin packing for placing workloads: placing the largest first, into the first node with room, is a common heuristic. It is not optimal, and is used because exact packing is too costly.
- Compression with Huffman coding.
- Autoscalers and load balancers that choose the least loaded target now.

In systems, greedy is often chosen as a good, fast approximation. Say whether your rule is exact or a heuristic.

## Practice list and interview questions

### Practice problems

1. Jump Game (medium)
2. Jump Game II (medium)
3. Gas Station (medium)
4. Task Scheduler (medium)
5. Partition Labels (medium)
6. Queue Reconstruction by Height (medium)
7. Candy (hard)

### Interview questions

#### Basic

1. What makes an algorithm greedy?
2. Give an example where greedy fails.
3. What is the usual complexity?

#### Intermediate

4. How do you prove a greedy choice correct?
5. Why sort meetings by end time?
6. Greedy or dynamic programming?

#### Senior and staff

7. How would you place thousands of workloads on nodes?
8. When is an approximate answer the right choice?

#### Live problem

9. "Given jobs with deadlines and durations, can all be finished in time on one machine?"

## Answer outlines

### 1. Greedy

A locally best choice, never undone.

### 2. Failure

Coins 1, 3, 4 making 6, or a knapsack with whole items.

### 3. Complexity

Often `O(n log n)` from sorting or a heap.

### 4. Proof

Exchange or staying ahead argument.

### 5. End time

It leaves the most room for later choices.

### 6. Choosing

Greedy if a safe choice exists; dynamic programming if choices depend on each other and subproblems overlap.

### 7. Placement

Heuristics such as first fit decreasing with multiple resources, constraints and fragmentation; measure utilisation; rebalance.

### 8. Approximation

When exact answers cost too much or inputs change faster than you can solve. State how far from optimal it can be.

### 9. Deadlines

Sort by deadline and accumulate durations; fail if the running total passes a deadline. Earliest deadline first is optimal for one machine when all jobs are available at the start.

## Quick recall

- Choose, never revisit.
- Hunt for a counterexample first.
- Exchange argument or stays ahead.
- End time for scheduling.
- Heap for repeated smallest.
- Say exact or heuristic.

Review these after 1, 3, 7, 21 and 60 days:

1. Why does the gas station skip stations?
2. State an exchange argument.
3. Which coins break greedy for 6?
4. What does the cooldown formula count?
5. When do you switch to dynamic programming?

## Wrapping up and further reading

The code is rarely the hard part. Say your rule, try to break it on small inputs, then explain why it holds. That order is what an interviewer wants to hear.

Further reading:

- [cp-algorithms: scheduling jobs on one machine](https://cp-algorithms.com/schedules/schedule_one_machine.html)
- [Princeton Algorithms: minimum spanning trees](https://algs4.cs.princeton.edu/43mst/)
- [Python: heapq](https://docs.python.org/3/library/heapq.html)
