---
title: "Backtracking: trying choices and undoing them"
date: 2026-12-29
tags: algorithms, coding, backtracking, recursion, interview
---

You need every way to choose 3 servers from 8 for a test group, or an arrangement of jobs that satisfies a dozen rules, or a filled-in Sudoku. There is no formula that jumps to the answer. How do you search all the possibilities without losing track?

The short answer is backtracking: build a solution one choice at a time, go deeper, and when a path cannot work or is finished, undo the last choice and try the next one. Stopping bad paths early is what makes it practical.

## Why it matters

Subsets, permutations, combination sum, word search and N queens are standard questions. They test recursion, careful state handling and whether you can estimate an exponential cost honestly.

This builds on [graphs: BFS and DFS](Graphs-BFS-and-DFS.md) and [tries](Tries.md).

## The pieces involved

Backtracking is depth first search over a tree of partial solutions. For subsets of `[1, 2, 3]`:

```mermaid
flowchart TD
    R["[ ]"] --> A["[1]"]
    R --> B["[2]"]
    R --> C["[3]"]
    A --> D["[1,2]"]
    A --> E["[1,3]"]
    D --> F["[1,2,3]"]
    B --> G["[2,3]"]
```

Every backtracking solution has the same three questions:

1. What is the current partial solution?
2. What choices can extend it?
3. When is it complete, or hopeless?

And the same rhythm: **choose, explore, undo**.

## Recognising the pattern

| The problem says | Shape |
|---|---|
| All subsets, all combinations | For each start position, add one and recurse |
| All orderings | Choose any unused item |
| All ways to reach a target sum | Track the remainder; stop below zero |
| Place items under constraints | Place one, check, recurse |
| Find a path in a grid | Mark, explore neighbours, unmark |

If only the **number** of ways or the best value is wanted, and subproblems repeat, dynamic programming is usually far faster. If `n` is around 20 or less, exponential search is often intended.

## Templates

### Subsets

```python
def subsets(items):
    result, chosen = [], []

    def explore(start):
        result.append(chosen[:])  # copy: chosen keeps changing
        for i in range(start, len(items)):
            chosen.append(items[i])
            explore(i + 1)
            chosen.pop()

    explore(0)
    return result
```

There are `2^n` subsets, each up to `n` long, so `O(n × 2^n)`.

### Permutations

```python
def permutations(items):
    result, chosen, used = [], [], [False] * len(items)

    def explore():
        if len(chosen) == len(items):
            result.append(chosen[:])
            return
        for i, item in enumerate(items):
            if used[i]:
                continue
            used[i] = True
            chosen.append(item)
            explore()
            chosen.pop()
            used[i] = False

    explore()
    return result
```

`n!` orderings: 10 items give 3.6 million.

### Handling duplicates

Sort first, then skip a value already tried at the same level.

```python
def unique_subsets(items):
    items = sorted(items)
    result, chosen = [], []

    def explore(start):
        result.append(chosen[:])
        for i in range(start, len(items)):
            if i > start and items[i] == items[i - 1]:
                continue
            chosen.append(items[i])
            explore(i + 1)
            chosen.pop()

    explore(0)
    return result
```

`i > start` is the key: the same value may be used deeper in the path, but not twice as a sibling.

## Worked problems

### 1. Combination sum (medium)

Positive candidates, each usable any number of times. Find all combinations adding to the target.

```python
def combination_sum(candidates, target):
    candidates = sorted(set(candidates))
    result, chosen = [], []

    def explore(start, remaining):
        if remaining == 0:
            result.append(chosen[:])
            return
        for i in range(start, len(candidates)):
            value = candidates[i]
            if value > remaining:
                break  # later ones are larger still
            chosen.append(value)
            explore(i, remaining - value)  # i again: reuse allowed
            chosen.pop()

    explore(0, target)
    return result
```

Passing `i` rather than `0` avoids listing the same combination in different orders. Sorting allows the loop to stop early. This pruning needs positive numbers.

### 2. Generate parentheses (medium)

```python
def parentheses(n):
    result = []

    def explore(text, opened, closed):
        if closed == n:
            result.append(text)
            return
        if opened < n:
            explore(text + "(", opened + 1, closed)
        if closed < opened:
            explore(text + ")", opened, closed + 1)

    explore("", 0, 0)
    return result
```

Only valid prefixes are ever built, so no checking is needed at the end. Strings are immutable, so there is nothing to undo.

### 3. N queens (hard)

Place `n` queens so that none attack each other. One per row; track used columns and diagonals.

```python
def queens(n):
    columns, falling, rising = set(), set(), set()
    placement, solutions = [], []

    def explore(row):
        if row == n:
            solutions.append(placement[:])
            return
        for column in range(n):
            if column in columns or row - column in falling or row + column in rising:
                continue
            columns.add(column)
            falling.add(row - column)
            rising.add(row + column)
            placement.append(column)
            explore(row + 1)
            placement.pop()
            columns.remove(column)
            falling.remove(row - column)
            rising.remove(row + column)

    explore(0)
    return solutions
```

Cells on one diagonal share `row - column` or `row + column`, so each check is `O(1)`.

### 4. Word search (medium)

```python
def word_exists(board, word):
    rows, columns = len(board), len(board[0])

    def explore(r, c, i):
        if i == len(word):
            return True
        if not (0 <= r < rows and 0 <= c < columns) or board[r][c] != word[i]:
            return False
        board[r][c] = None
        found = (explore(r + 1, c, i + 1) or explore(r - 1, c, i + 1)
                 or explore(r, c + 1, i + 1) or explore(r, c - 1, i + 1))
        board[r][c] = word[i]
        return found

    return any(explore(r, c, 0) for r in range(rows) for c in range(columns))
```

The cell is restored even when the word is found. For many words, use a trie.

### 5. Palindrome partitioning (medium)

Split a string so that every piece reads the same both ways.

```python
def palindrome_splits(text):
    result, pieces = [], []

    def explore(start):
        if start == len(text):
            result.append(pieces[:])
            return
        for end in range(start + 1, len(text) + 1):
            piece = text[start:end]
            if piece == piece[::-1]:
                pieces.append(piece)
                explore(end)
                pieces.pop()

    explore(0)
    return result
```

## Pruning

The difference between a second and a year is usually pruning:

- Reject a choice as soon as it breaks a rule.
- Stop when even the best remaining choices cannot reach the goal.
- Sort so that failure appears early.
- Try the most constrained decision first, such as the Sudoku cell with the fewest options.
- Cache repeated states, which moves towards dynamic programming.

## Common mistakes

### Appending the list itself

Every result ends up as the same, emptied list. Append a copy.

### Forgetting to undo

State leaks into sibling branches.

### Returning early without restoring

A found path leaves the grid marked.

### Duplicate results

Fix the order of choices, or skip equal siblings.

### Claiming polynomial time

Say exponential or factorial, and give the size limit it works for.

## Hands-on lab

Goal: measure what pruning is worth.

You need Python 3.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > prune.py <<'EOF'
from itertools import permutations

def brute(n):
    tried = found = 0
    for placement in permutations(range(n)):
        tried += 1
        if len({r - c for r, c in enumerate(placement)}) == n and \
           len({r + c for r, c in enumerate(placement)}) == n:
            found += 1
    return found, tried

def pruned(n):
    tried = found = 0

    def explore(row, columns, falling, rising):
        nonlocal tried, found
        if row == n:
            found += 1
            return
        for c in range(n):
            if c not in columns and row - c not in falling and row + c not in rising:
                tried += 1
                explore(row + 1, columns | {c}, falling | {row - c}, rising | {row + c})

    explore(0, set(), set(), set())
    return found, tried

for n in (6, 8, 9):
    (a, full), (b, small) = brute(n), pruned(n)
    assert a == b
    print(f"n={n}: {a:>3} solutions | brute force checked {full:>7} | backtracking placed {small:>5}")
EOF
python3 prune.py
```

It prints:

```text
n=6:   4 solutions | brute force checked     720 | backtracking placed   152
n=8:  92 solutions | brute force checked   40320 | backtracking placed  2056
n=9: 352 solutions | brute force checked  362880 | backtracking placed  8393
```

### Break it

- Remove the `[:]` copy in `subsets` and explain the output.
- Count how many steps `combination_sum` takes with and without the `break`.
- Write a Sudoku solver that picks the cell with the fewest candidates first, and compare with left to right.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Where it shows up

- Constraint solvers behind timetabling and placement use backtracking with much stronger pruning.
- Package managers resolving versions must try choices and undo them when a conflict appears.
- Regular expression engines that backtrack can take exponential time on certain patterns and inputs, which is a real denial of service risk, known as ReDoS.

## Practice list and interview questions

### Practice problems

1. Subsets and Subsets II (medium)
2. Permutations and Permutations II (medium)
3. Combination Sum I and II (medium)
4. Letter Combinations of a Phone Number (medium)
5. Word Search (medium)
6. N-Queens (hard)
7. Sudoku Solver (hard)

### Interview questions

#### Basic

1. What is backtracking?
2. Why copy the current path?
3. How many subsets and permutations are there?

#### Intermediate

4. How do you avoid duplicate results?
5. What is pruning?
6. Backtracking or dynamic programming?

#### Senior and staff

7. How would you bound the running time of a search in production?
8. What is catastrophic backtracking in regular expressions?

#### Live problem

9. "Assign 12 services to 3 maintenance windows so that no dependent pair shares a window."

## Answer outlines

### 1. Backtracking

Depth first search of partial solutions with undo.

### 2. Copy

The list is shared and mutated as the search continues.

### 3. Counts

`2^n` and `n!`.

### 4. Duplicates

Sort and skip equal siblings, or use counts of each value.

### 5. Pruning

Cutting branches that cannot lead to a valid or better answer.

### 6. Which

Backtracking to list solutions; dynamic programming to count or optimise when subproblems repeat.

### 7. Bounding

Limit input size, depth, time and results; prune well; run in the background with cancellation; accept a heuristic answer.

### 8. ReDoS

Nested or overlapping repetition makes the engine try exponentially many ways before failing. Use safer patterns, limits or an engine without backtracking.

### 9. Windows

It is graph colouring with three colours. Order services by most conflicts, try each window, reject immediately on a clash and undo. Skip windows that are equivalent because they are still empty. State the worst case `3^12` and report if none exists.

## Quick recall

- Choose, explore, undo.
- Copy on save.
- `start` index for combinations, `used` flags for permutations.
- Sort and skip equal siblings.
- Prune early.
- Cost is exponential: say so.

Review these after 1, 3, 7, 21 and 60 days:

1. Write `subsets` from memory.
2. What does `i > start` prevent?
3. Why pass `i` in combination sum?
4. How are diagonals identified?
5. Give two pruning ideas.

## Wrapping up and further reading

Draw the first two levels of the choice tree before writing code. If you can name the state, the choices and the stopping rule, the code follows the template.

Further reading:

- [Python: itertools combinatoric iterators](https://docs.python.org/3/library/itertools.html)
- [OWASP: regular expression denial of service](https://owasp.org/www-community/attacks/Regular_expression_Denial_of_Service_-_ReDoS)
- [Princeton Algorithms: graphs and depth first search](https://algs4.cs.princeton.edu/41graph/)
