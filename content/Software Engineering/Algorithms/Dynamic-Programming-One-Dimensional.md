---
title: "Dynamic programming in one dimension"
date: 2026-12-29
tags: algorithms, coding, dynamic-programming, interview
---

How many ways can you climb a staircase taking one or two steps at a time? A simple recursive function gets the right answer, but becomes painfully slow by about 45 stairs. Why, and how do you make it instant?

The short answer is that the recursion solves the same smaller problems over and over. Dynamic programming solves each one once, stores the answer and builds up to the result. The work is in saying what a "smaller problem" is.

## Why it matters

Interviewers use dynamic programming to see whether you can define a state, write a recurrence and improve memory. The one-dimensional problems teach the method that the harder ones reuse.

This builds on [backtracking](Backtracking.md) and [complexity analysis](Complexity-Analysis-and-the-Coding-Interview-Approach.md).

## The pieces involved

Two properties make it work:

- **Overlapping subproblems:** the same subproblem appears many times.
- **Optimal substructure:** the best answer is built from best answers to smaller ones.

```mermaid
flowchart TD
    F5["ways(5)"] --> F4["ways(4)"]
    F5 --> F3a["ways(3)"]
    F4 --> F3b["ways(3)"]
    F4 --> F2a["ways(2)"]
    F3a --> F2b["ways(2)"]
    F3a --> F1a["ways(1)"]
```

`ways(3)` is already computed twice here, and the repetition grows exponentially.

### Five steps

1. **State:** what does `dp[i]` mean? Say it in a sentence.
2. **Recurrence:** how does `dp[i]` follow from earlier ones?
3. **Base cases.**
4. **Order** of computation.
5. **Answer:** which entry, and can memory shrink?

### Top down or bottom up

```python
from functools import lru_cache

def ways_memo(n):
    @lru_cache(maxsize=None)
    def ways(i):
        if i <= 1:
            return 1
        return ways(i - 1) + ways(i - 2)

    return ways(n)

def ways_table(n):
    previous, current = 1, 1
    for _ in range(n - 1):
        previous, current = current, previous + current
    return current
```

Memoisation follows the recurrence directly and only computes what is needed, but can hit Python's recursion limit. A table uses a loop and often needs only the last few values.

## Recognising the pattern

| The problem says | Think of |
|---|---|
| Number of ways | Sum over the choices |
| Fewest or most to reach a total | Minimum or maximum over the choices |
| Pick items with no two adjacent | Take or skip |
| Best run ending here | State ends at index `i` |
| Can a string be split into words | `dp[i]` true or false for each prefix |
| Longest increasing sequence | Best ending at each element, or binary search |

## Worked problems

### 1. House robber (medium)

Take values from a line, never two neighbours. State: the best total using the first `i` houses.

```python
def rob(values):
    skip, best = 0, 0
    for value in values:
        skip, best = best, max(best, skip + value)
    return best
```

For each house: leave it, keeping `best`, or take it, adding to the best from two back. The values are assumed non-negative.

### 2. Coin change (medium)

Fewest coins to make an amount, or -1.

```python
def fewest_coins(coins, amount):
    best = [0] + [amount + 1] * amount
    for value in range(1, amount + 1):
        for coin in coins:
            if coin <= value:
                best[value] = min(best[value], best[value - coin] + 1)
    return best[amount] if best[amount] <= amount else -1
```

State: `best[v]` is the fewest coins for value `v`. `O(amount × coins)`. The greedy choice fails for coins such as 1, 3, 4.

That running time depends on the **value** of the amount, not the number of digits, so it is called pseudo-polynomial.

### 3. Number of ways to make change (medium)

Order does not matter.

```python
def change_ways(coins, amount):
    ways = [1] + [0] * amount
    for coin in coins:
        for value in range(coin, amount + 1):
            ways[value] += ways[value - coin]
    return ways[amount]
```

The coin loop is outside, so each combination is counted once. Swapping the loops counts orderings instead. Coins are assumed distinct and positive.

### 4. Maximum subarray (medium)

Largest sum of a contiguous, non-empty block. State: the best sum of a block **ending** at `i`.

```python
def largest_block(values):
    best = current = values[0]
    for value in values[1:]:
        current = max(value, current + value)
        best = max(best, current)
    return best
```

This is Kadane's algorithm: either extend the block or start again here.

### 5. Word break (medium)

Can the text be cut into dictionary words?

```python
def can_split(text, words):
    words = set(words)
    longest = max(map(len, words), default=0)
    reachable = [True] + [False] * len(text)
    for end in range(1, len(text) + 1):
        for start in range(max(0, end - longest), end):
            if reachable[start] and text[start:end] in words:
                reachable[end] = True
                break
    return reachable[-1]
```

### 6. Longest increasing subsequence (medium)

Not necessarily contiguous, strictly increasing.

```python
from bisect import bisect_left

def longest_increasing(values):
    tails = []  # tails[k]: smallest end of a subsequence of length k + 1
    for value in values:
        i = bisect_left(tails, value)
        if i == len(tails):
            tails.append(value)
        else:
            tails[i] = value
    return len(tails)
```

`O(n log n)`. The plain version, with `dp[i]` as the longest ending at `i`, is `O(n²)`. `tails` is not itself a subsequence; only its length is the answer.

## Common mistakes

### A vague state

If you cannot say what `dp[i]` means, the recurrence will not follow.

### Wrong base case

Check the empty input and size one.

### Loop order

It decides whether you count combinations or orderings, and whether an item is reused.

### Initialising with zero for a minimum

Use a value larger than any answer.

### Recursion depth

Use a table for large inputs in Python.

## Hands-on lab

Goal: see the cost of repeated work.

You need Python 3.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > stairs.py <<'EOF'
import time
from functools import lru_cache

calls = 0

def plain(i):
    global calls
    calls += 1
    return 1 if i <= 1 else plain(i - 1) + plain(i - 2)

for n in (20, 25, 30):
    calls = 0
    start = time.perf_counter()
    answer = plain(n)
    print(f"plain    n={n}: {answer:>8} in {calls:>8} calls, {time.perf_counter() - start:.3f} s")

@lru_cache(maxsize=None)
def memo(i):
    return 1 if i <= 1 else memo(i - 1) + memo(i - 2)

start = time.perf_counter()
answer = memo(30)
info = memo.cache_info()
print(f"memoised n=30: {answer:>8} in {info.misses:>8} computations, {time.perf_counter() - start:.6f} s")

try:
    memo.cache_clear()
    memo(100_000)
except RecursionError:
    print("memoised n=100000: RecursionError")
EOF
python3 stairs.py
```

Expected: the plain calls grow about eleven times for every five more stairs, while the memoised version computes 31 values. A large input breaks the recursive form.

### Break it

- Swap the loops in `change_ways` and explain the new numbers.
- Make `rob` return the chosen houses, not only the total.
- Change `bisect_left` to `bisect_right` and find what now counts.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Where it shows up

- `diff` tools compare files using dynamic programming over two sequences, the next topic.
- Caching the results of expensive, repeated computations, in build systems for example, is the same idea of memoisation.
- Route and resource planning problems with stages use it.

## Practice list and interview questions

### Practice problems

1. Climbing Stairs (easy)
2. House Robber I and II (medium)
3. Coin Change I and II (medium)
4. Maximum Product Subarray (medium)
5. Decode Ways (medium)
6. Word Break (medium)
7. Longest Increasing Subsequence (medium)

### Interview questions

#### Basic

1. What is dynamic programming?
2. Memoisation or tabulation?
3. Why is plain recursive Fibonacci slow?

#### Intermediate

4. How do you find the state?
5. How do you reduce memory?
6. Dynamic programming or greedy?

#### Senior and staff

7. How would you reconstruct the choices, not only the value?
8. When does a pseudo-polynomial solution become too slow?

#### Live problem

9. "Given daily on-call load, choose rest days to maximise covered load with no two consecutive working days."

## Answer outlines

### 1. Definition

Solving each overlapping subproblem once and combining them.

### 2. Which

Memoisation follows the recursion; tables avoid depth limits and allow memory savings.

### 3. Fibonacci

The same values are recomputed exponentially often.

### 4. State

The smallest information that decides the future from here.

### 5. Memory

Keep only the entries the recurrence still needs.

### 6. Greedy

Greedy commits to one choice with a proof; dynamic programming compares all choices.

### 7. Reconstruction

Store the choice taken at each state and walk back from the answer.

### 8. Pseudo-polynomial

When the numeric value is huge, such as an amount of billions; consider approximation or a different formulation.

### 9. On-call

It is the house robber problem. State it, give the two-variable solution and handle the empty list.

## Quick recall

- Say what `dp[i]` means.
- Recurrence, base, order, answer.
- Loop order decides what is counted.
- Shrink memory.
- Memoise or tabulate.

Review these after 1, 3, 7, 21 and 60 days:

1. Write Kadane from memory.
2. The house robber recurrence?
3. Why is the coin loop outside for combinations?
4. What is in `tails`?
5. What makes coin change pseudo-polynomial?

## Wrapping up and further reading

Do not memorise solutions. Practise saying the state in one sentence, then the choices at that state. The code follows.

Further reading:

- [Python: functools.lru_cache](https://docs.python.org/3/library/functools.html#functools.lru_cache)
- [cp-algorithms: longest increasing subsequence](https://cp-algorithms.com/dynamic_programming/longest_increasing_subsequence.html)
- [MIT 6.006: dynamic programming lectures](https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/)
