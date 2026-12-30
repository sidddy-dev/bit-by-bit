---
title: "Two-dimensional dynamic programming and knapsack"
date: 2026-12-29
tags: algorithms, coding, dynamic-programming, interview
---

You have a bag that holds 5 kg and several items, each with a weight and a value. Which should you take? Taking the best value per kilogram first sounds right and can give the wrong answer. What works?

The short answer: when one number is not enough to describe a subproblem, use two. For the bag, the state is "which items have I considered" and "how much room is left". Fill a table of those, one cell at a time.

## Why it matters

Two-dimensional dynamic programming covers string comparison, grid paths and limited budgets. Interviewers look for a clear state, correct edges and the trick that reduces the table to one row.

This builds on [dynamic programming in one dimension](Dynamic-Programming-One-Dimensional.md).

## The pieces involved

| Shape | State | Examples |
|---|---|---|
| Grid | Row and column | Unique paths, minimum path sum |
| Two sequences | Prefix of each | Longest common subsequence, edit distance |
| Items and budget | Item and capacity | Knapsack, subset sum |
| Interval | Start and end | Longest palindromic subsequence |

```mermaid
flowchart LR
    D["cell (i-1, j-1)"] --> C["cell (i, j)"]
    U["cell (i-1, j)"] --> C
    L["cell (i, j-1)"] --> C
```

In a two-sequence table, each cell usually depends on the three neighbours already filled. Filling row by row is then a safe order.

## Grid paths

Count the routes from the top left to the bottom right, moving only right or down. Cells marked 1 are blocked.

```python
def count_paths(grid):
    row = [0] * len(grid[0])
    row[0] = 1
    for line in grid:
        for c, blocked in enumerate(line):
            if blocked:
                row[c] = 0
            elif c > 0:
                row[c] += row[c - 1]
    return row[-1]
```

Before the update `row[c]` holds the count from above; `row[c - 1]` is already the count from the left.

## Two sequences

### Longest common subsequence (medium)

The longest run of characters found in both strings in order, not necessarily touching. State: the answer for the first `i` characters of `a` and `j` of `b`.

```python
def common_length(a, b):
    table = [[0] * (len(b) + 1) for _ in range(len(a) + 1)]
    for i, x in enumerate(a, 1):
        for j, y in enumerate(b, 1):
            if x == y:
                table[i][j] = table[i - 1][j - 1] + 1
            else:
                table[i][j] = max(table[i - 1][j], table[i][j - 1])
    return table[-1][-1]
```

### Edit distance (medium)

Fewest insertions, deletions and replacements to turn `a` into `b`.

```python
def edit_distance(a, b):
    previous = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        current = [i]
        for j, y in enumerate(b, 1):
            current.append(min(
                previous[j] + 1,             # delete x
                current[j - 1] + 1,          # insert y
                previous[j - 1] + (x != y),  # keep or replace
            ))
        previous = current
    return previous[-1]
```

The first row and column are the cost of building or deleting a whole prefix. Time `O(len(a) × len(b))`, memory one row.

## Knapsack

### 0/1 knapsack (medium)

Each item is used at most once. State: the best value using the items seen so far within capacity `c`.

```python
def best_value(items, capacity):
    best = [0] * (capacity + 1)
    for weight, value in items:
        for c in range(capacity, weight - 1, -1):
            best[c] = max(best[c], best[c - weight] + value)
    return best[capacity]
```

Capacity goes **downwards**, so `best[c - weight]` still refers to the table without this item. Going upwards would let an item be taken repeatedly, which is the **unbounded** knapsack.

Weights are assumed to be positive integers.

### Why greedy fails

With capacity 5 and items (weight, value) of (1, 6), (2, 10) and (3, 12): the best value per kilogram is (1, 6), then (2, 10), totalling 16 with 2 kg unused. Taking (2, 10) and (3, 12) gives 22.

### Split into equal halves (medium)

Can a list of non-negative integers be split into two groups with equal sums?

```python
def can_halve(values):
    total = sum(values)
    if total % 2:
        return False
    reachable = 1  # bit s is set if some subset adds to s
    for value in values:
        reachable |= reachable << value
    return bool(reachable >> (total // 2) & 1)
```

Python's large integers make a compact table of yes and no answers.

## Recovering the choice

The one-row trick throws away history. To list the chosen items or the edits, keep the full table and walk back from the last cell, asking which neighbour produced it.

```python
def chosen_items(items, capacity):
    table = [[0] * (capacity + 1)]
    for weight, value in items:
        previous = table[-1]
        table.append([
            max(previous[c], previous[c - weight] + value) if c >= weight else previous[c]
            for c in range(capacity + 1)
        ])
    chosen, c = [], capacity
    for i in range(len(items), 0, -1):
        if table[i][c] != table[i - 1][c]:
            chosen.append(items[i - 1])
            c -= items[i - 1][0]
    return chosen[::-1]
```

## Common mistakes

### Off-by-one in indices

Row `i` of the table usually means item or character `i - 1`.

### `[[0] * n] * m`

This makes `m` references to one row. Use a list comprehension.

### Wrong direction in knapsack

Downwards for use once, upwards for unlimited use.

### Reducing memory too early

Get the two-dimensional version right first.

### Forgetting pseudo-polynomial cost

Knapsack is `O(items × capacity)`. A capacity of billions is not practical.

## Hands-on lab

Goal: watch the loop direction change the meaning, and compare greedy with the table.

You need Python 3.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > knapsack.py <<'EOF'
items = [(1, 6), (2, 10), (3, 12)]
capacity = 5

def solve(direction):
    best = [0] * (capacity + 1)
    for weight, value in items:
        cells = range(weight, capacity + 1)
        if direction == "down":
            cells = reversed(cells)
        for c in cells:
            best[c] = max(best[c], best[c - weight] + value)
        print(f"  {direction:4} after ({weight}, {value}): {best}")
    return best[capacity]

print("down:", solve("down"))
print("up:  ", solve("up"))

room, total = capacity, 0
for weight, value in sorted(items, key=lambda i: i[1] / i[0], reverse=True):
    if weight <= room:
        room, total = room - weight, total + value
print("greedy by value per kg:", total)

wrong = [[0] * 3] * 2
wrong[0][0] = 9
print("shared rows:", wrong)
EOF
python3 knapsack.py
```

Expected: downwards gives 22. Upwards gives 30, because the 1 kg item is taken five times. Greedy gives 16. Changing one cell of the shared rows changes both.

### Break it

- Make `edit_distance` keep the full table and print the edits.
- Charge 2 for a replacement and see how answers change.
- Time `best_value` as capacity grows by factors of ten.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Where it shows up

- `diff` and version control find a smallest set of edits between files, closely related to common subsequences.
- Spell checkers rank suggestions by edit distance.
- DNA sequence alignment uses the same table with different costs.
- Fitting workloads onto machines is a packing problem, though schedulers use fast heuristics rather than exact tables.

## Practice list and interview questions

### Practice problems

1. Unique Paths II (medium)
2. Minimum Path Sum (medium)
3. Longest Common Subsequence (medium)
4. Edit Distance (medium)
5. Partition Equal Subset Sum (medium)
6. Target Sum (medium)
7. Longest Palindromic Subsequence (medium)

### Interview questions

#### Basic

1. When do you need two dimensions?
2. What is the 0/1 knapsack?

#### Intermediate

3. Why iterate capacity downwards?
4. How do you reduce a table to one row?
5. Why does greedy fail here but work for fractions?

#### Senior and staff

6. How do you recover the edits with little memory?
7. What if the capacity is enormous?

#### Live problem

8. "You have a fixed memory budget and a set of caches, each with a size and a hit saving. Which do you enable?"

## Answer outlines

### 1. Two dimensions

When the future depends on two independent things, such as two positions or an item and a budget.

### 2. 0/1

Choose items once each to maximise value within a weight limit.

### 3. Downwards

So the current item is not counted twice.

### 4. One row

Keep only what the recurrence reads; save the diagonal if needed.

### 5. Greedy

With fractions you can fill the remaining space exactly; with whole items you cannot.

### 6. Edits

Hirschberg's method combines dynamic programming with divide and conquer to use linear memory.

### 7. Huge capacity

Index by value instead if values are small, round the weights for an approximation or use meet in the middle for few items.

### 8. Caches

A 0/1 knapsack. Ask about units, whether savings are independent and how large the numbers are.

## Quick recall

- State needs two numbers.
- Fill in an order that has dependencies ready.
- Down for once, up for many.
- Full table to reconstruct.
- Watch the numeric size.

Review these after 1, 3, 7, 21 and 60 days:

1. Write the edit distance recurrence.
2. Which three cells feed a two-sequence cell?
3. What happens if knapsack goes upwards?
4. A counterexample to greedy?
5. Why is `[[0]*n]*m` wrong?

## Wrapping up and further reading

Draw a small table by hand before coding. If you can fill three cells and explain them, you have the recurrence.

Further reading:

- [cp-algorithms: knapsack](https://cp-algorithms.com/dynamic_programming/knapsack.html)
- [MIT 6.006: introduction to algorithms](https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/)
- [Git: diff algorithm options](https://git-scm.com/docs/git-diff)
