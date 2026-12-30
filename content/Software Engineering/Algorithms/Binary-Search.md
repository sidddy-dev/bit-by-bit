---
title: "Binary search: finding the boundary, including in the answer"
date: 2026-12-29
tags: algorithms, coding, binary search, python, go, git bisect, interview
---

You have a sorted list of a million items and need to find one. Checking them one by one could take a million steps. Halving the list each time takes about twenty. Everyone knows that idea, so why do so many people write it wrong?

The short answer is that the idea is easy and the boundaries are fiddly. The cure is to stop thinking "find this value" and start thinking "find the first place where a yes or no question turns to yes". One small function then covers almost every variation.

## Why it matters

Binary search appears directly in coding rounds and, more often, in disguise: find the smallest capacity that works, the first bad build or the time an error began. Operations engineers use it when they bisect a range of commits or configuration changes.

This builds on [complexity analysis](Complexity-Analysis-and-the-Coding-Interview-Approach.md) and [two pointers](Two-Pointers.md).

## The pieces involved

Picture a row of answers to one question, all "no" and then all "yes".

```text
value      1    3    5    7    9    11
>= 7 ?     no   no   no   yes  yes  yes
                          ^
                 first yes: the boundary
```

Binary search finds that boundary. Look in the middle. If the answer is yes, the boundary is here or to the left. If no, it is to the right.

```mermaid
flowchart TD
    S["low and high bound the unknown part"] --> M["Check the middle"]
    M --> Q{"Is the answer yes?"}
    Q -->|Yes| H["high = middle"]
    Q -->|No| L["low = middle + 1"]
    H --> E{"low below high?"}
    L --> E
    E -->|Yes| M
    E -->|No| D["low is the first yes"]
```

The invariant is the sentence that stays true on every step: everything before `low` is no, and everything from `high` on is yes. When they meet, you have the boundary.

Each step halves what is left, so it takes about `log2(n)` steps: 20 for a million and 30 for a billion.

## Recognising the pattern

| Clue | Think of |
|---|---|
| Input is sorted or rotated | Search on positions |
| "First", "last", "how many of" | Boundary search |
| "Smallest value that is enough" | Search on the answer |
| "Largest value that still fits" | Search on the answer, then step back one |
| Required time is `O(log n)` | Halving |
| Testing a candidate is easy, finding it is not | Search on the answer |

The requirement is not really that the data is sorted. It is that the answer to your question changes only once.

## Reusable templates

### The first yes

```python
def first_true(low, high, ok):
    """Smallest x in [low, high) with ok(x) true, or high if there is none."""
    while low < high:
        middle = (low + high) // 2
        if ok(middle):
            high = middle
        else:
            low = middle + 1
    return low
```

The range includes `low` and excludes `high`. Keep that convention and there is nothing to adjust: the loop always shrinks, and `low` is the answer.

### Sorted lists

```python
def lower_bound(nums, target):
    return first_true(0, len(nums), lambda i: nums[i] >= target)

def upper_bound(nums, target):
    return first_true(0, len(nums), lambda i: nums[i] > target)

def search(nums, target):
    i = lower_bound(nums, target)
    return i if i < len(nums) and nums[i] == target else -1
```

`lower_bound` is the first position not below the target. `upper_bound` is the first above it. The difference is how many times the target occurs.

Python ships these as `bisect.bisect_left` and `bisect.bisect_right`. Use them unless you are asked to write the search.

### The same in Go

```go
func firstTrue(low, high int, ok func(int) bool) int {
	for low < high {
		middle := low + (high-low)/2
		if ok(middle) {
			high = middle
		} else {
			low = middle + 1
		}
	}
	return low
}
```

Go's standard library offers `sort.Search` and `slices.BinarySearch`. `low + (high-low)/2` avoids overflow, which the incident below is about.

## Searching the answer space

Sometimes nothing is sorted, but the possible answers are. If a capacity of 15 is enough, then 16 is enough too. That is the same no-then-yes row, laid over numbers you choose.

```mermaid
flowchart LR
    A["Lowest possible answer"] --> B["No, no, no"]
    B --> C["First capacity that works"]
    C --> D["Yes, yes, yes"]
    D --> E["Highest possible answer"]
```

Four questions set it up:

1. What number am I choosing?
2. What is the smallest and largest it could be?
3. How do I test one choice?
4. If a choice works, do all larger ones work too?

If the fourth answer is no, binary search gives a wrong result without any error.

The cost is the number of steps times the cost of one test: `O(test × log(range))`.

## Worked problems

### 1. Find a value (easy)

Use `search` above.

```python
numbers = [1, 3, 5, 7, 9, 11]
print(search(numbers, 7), search(numbers, 4))  # 3 -1
```

Cost: `O(log n)` time, `O(1)` space. Edge cases: empty list, one item, and targets smaller or larger than everything.

### 2. First and last occurrence (medium)

```python
def first_and_last(nums, target):
    start = lower_bound(nums, target)
    if start == len(nums) or nums[start] != target:
        return (-1, -1)
    return (start, upper_bound(nums, target) - 1)

print(first_and_last([2, 4, 4, 4, 6], 4))  # (1, 3)
```

Cost: two searches, still `O(log n)`. Finding one match and walking outward is `O(n)` when the list is full of it.

### 3. Search a rotated sorted list (medium)

A sorted list of distinct values was rotated, such as `[6, 7, 9, 1, 3, 4]`. At any middle, at least one half is still in order. Check whether the target lies inside that half.

```python
def search_rotated(nums, target):
    low, high = 0, len(nums) - 1
    while low <= high:
        middle = (low + high) // 2
        if nums[middle] == target:
            return middle
        if nums[low] <= nums[middle]:  # the left half is in order
            if nums[low] <= target < nums[middle]:
                high = middle - 1
            else:
                low = middle + 1
        else:  # the right half is in order
            if nums[middle] < target <= nums[high]:
                low = middle + 1
            else:
                high = middle - 1
    return -1
```

This one uses a range that includes both ends, because it looks for an exact item and not a boundary. Cost: `O(log n)`. With repeated values the test for the ordered half can fail, and the worst case becomes `O(n)`.

### 4. Smallest capacity to finish in time (medium)

Items of given sizes must be processed in order, in at most `days` batches. What is the smallest batch capacity that works?

```python
def days_needed(sizes, capacity):
    days, load = 1, 0
    for size in sizes:
        if load + size > capacity:
            days, load = days + 1, 0
        load += size
    return days

def minimum_capacity(sizes, days):
    return first_true(max(sizes), sum(sizes), lambda c: days_needed(sizes, c) <= days)

print(minimum_capacity([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 5))  # 15
```

The smallest choice is the largest item, or it would never fit. The largest is the total, which always works. `first_true` returns `high` if nothing below it works, so the total is covered.

Cost: `O(n log(total))`. Edge cases: one batch gives the total, as many batches as items gives the largest item, and the list must not be empty.

### 5. Median of two sorted lists (hard)

Find the median in `O(log)` time without merging. Choose how many items to take from the shorter list for the left half. The rest must come from the longer one. Search for the first split where nothing on the left is larger than what follows it on the right.

```python
def median_of_two(a, b):
    if len(a) > len(b):
        a, b = b, a
    total = len(a) + len(b)
    half = (total + 1) // 2
    i = first_true(0, len(a), lambda i: a[i] >= b[half - i - 1])  # taken from a
    j = half - i  # taken from b
    left = max(([a[i - 1]] if i else []) + ([b[j - 1]] if j else []))
    if total % 2:
        return left
    right = min(([a[i]] if i < len(a) else []) + ([b[j]] if j < len(b) else []))
    return (left + right) / 2

print(median_of_two([1, 3], [2]), median_of_two([1, 2], [3, 4]))  # 2 2.5
```

Cost: `O(log(min(n, m)))` time, `O(1)` space. Edge cases: one list empty, and all of one list smaller than the other. At least one value must exist.

## Common mistakes

### A loop that never ends

Wrong: `low = middle` with `middle = (low + high) // 2`. When the two are one apart, `middle` equals `low` and nothing changes. Right: use `low = middle + 1`, or round the middle up.

### Mixing range conventions

Wrong: `high = len(nums)` with `while low <= high`, which reads past the end. Pick including or excluding `high`, and keep every line consistent.

### Searching unsorted data

No error is raised. You just get a wrong answer.

### A test that is not monotonic

If a larger value can fail after a smaller one works, halving may discard the answer.

### Not checking the result

A boundary search returns a position even when the target is absent. Check the index and the value.

### Halving floating point numbers until they are equal

They may never be. Loop a fixed number of times, such as 100, or stop at a tolerance.

## Hands-on lab

Goal: find a boundary bug by random testing, measure what halving saves and use binary search on a git history.

You need Python 3 and git. The last part creates a temporary repository and deletes it.

### Break it

This passes the obvious test. Save as `bug_hunt.py`:

```python
import random

def brute(nums, target):
    return nums.index(target) if target in nums else -1

def buggy(nums, target):
    low, high = 0, len(nums) - 1
    while low < high:
        middle = (low + high) // 2
        if nums[middle] == target:
            return middle
        if nums[middle] < target:
            low = middle + 1
        else:
            high = middle - 1
    return -1

print("obvious test:", buggy([1, 3, 5, 7, 9, 11], 5))

random.seed(1)
for trial in range(10_000):
    nums = sorted(random.sample(range(20), random.randint(1, 4)))
    target = random.choice(nums + [random.randrange(20)])
    if buggy(nums, target) != brute(nums, target):
        print("trial", trial, nums, target, "got", buggy(nums, target), "want", brute(nums, target))
        break
```

Run `python3 bug_hunt.py`. Trace the failing case, say which convention the lines disagree on and fix it.

### Measure it

Save as `search_speed.py`:

```python
import bisect
import time

nums = list(range(10_000_000))
targets = range(0, 10_000_000, 500_000)

start = time.perf_counter()
for target in targets:
    nums.index(target)
print(f"linear {time.perf_counter() - start:.4f}s")

start = time.perf_counter()
for target in targets:
    bisect.bisect_left(nums, target)
print(f"binary {time.perf_counter() - start:.4f}s")
```

Estimate the number of comparisons each makes before running it.

### Bisect a history

This makes 100 commits and breaks something at number 73. Git then finds it:

```bash
mkdir bisect-demo && cd bisect-demo && git init -q
git config user.email lab@example.test && git config user.name Lab
git config commit.gpgsign false
for i in $(seq 1 100); do
  if [ $i -lt 73 ]; then echo pass > status; else echo fail > status; fi
  echo $i > build
  git add . && git commit -qm "change $i"
done
git bisect start HEAD HEAD~99
git bisect run grep -qx pass status
git bisect reset
cd .. && rm -rf bisect-demo
```

The first name after `start` is a bad commit and the second a good one. The command given to `run` exits with 0 for good. Expected: git reports that `change 73` is the first bad commit, after about seven tests.

The `-x` matters: it makes `grep` match the whole line. A loose test, such as searching for `ok` in a file that says `broken`, passes every commit and blames the wrong one. Check that your test fails on the bad commit before you trust a bisect.

### Cleanup

Delete `bug_hunt.py` and `search_speed.py`.

## A real incident: the bug in the middle

Joshua Bloch, who wrote Java's `Arrays.binarySearch`, described this in 2006.

Background: the code computed the middle as `(low + high) / 2`, the line almost everyone writes. A well known textbook version had the same line.

What happened: after about nine years in the Java library, a bug was reported when it broke someone's program.

Root cause: for very large arrays, `low + high` is bigger than a 32-bit integer can hold. It wraps to a negative number, and the array access fails. It can happen with about a billion elements or more.

```mermaid
flowchart LR
    A["low + high passes 2 billion"] --> B["Wraps to a negative number"]
    B --> C["Negative middle index"]
    C --> D["Out of bounds error"]
```

Fix: compute `low + (high - low) / 2`.

Lessons:

- A proof or test that assumes numbers never overflow can miss a real limit.
- Code that is correct at today's size may fail when data grows.
- Python integers do not overflow, so this bug cannot happen there. Know whether your language's integers have a fixed size.

Source: [Google Research: nearly all binary searches and mergesorts are broken](https://research.google/blog/extra-extra-read-all-about-it-nearly-all-binary-searches-and-mergesorts-are-broken/).

## Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| Loop never ends | Range does not shrink | Both branches move a bound |
| Index out of range | Conventions mixed | Is `high` included? |
| Off by one | Wrong comparison | `>=` against `>` |
| Misses the first or last item | Loop condition | A one item list |
| Wrong answer, no error | Not sorted or not monotonic | The assumption itself |
| Answer space result too small or large | Bounds wrong | The lowest and highest legal values |

## At scale

### Searching data on disk and over a network

A binary search over a file jumps around, and each jump may be a slow read. Databases use B-trees, which compare many keys per block read, so the tree is very shallow. Log search tools often binary search by timestamp to find where to start reading.

### Bisecting in operations

The same idea narrows down a bad deployment, a configuration change or a feature flag. It needs a reliable test. A flaky failure sends the search the wrong way, so repeat each check, and remember that bisection assumes one change introduced the fault and it stayed.

### Capacity by search

To find the load a service can take, raise load until it fails, then halve between the last good and first bad values. Treat the result with care: performance tests are noisy, caches warm up and the boundary moves.

| Approach | Good at | Weak at |
|---|---|---|
| Linear scan | Small or unsorted data | Large data |
| Binary search | Sorted data in memory, one change point | Frequent inserts |
| Hash lookup | Exact keys | Ranges and "nearest" |
| B-tree index | Ranges on disk with updates | More machinery |

## Practice list and interview questions

### Practice problems

| Problem | Level | Idea |
|---|---|---|
| Binary Search | Easy | Exact value |
| Search Insert Position | Easy | Lower bound |
| First Bad Version | Easy | First yes |
| Find First and Last Position | Medium | Two bounds |
| Search in Rotated Sorted Array | Medium | Ordered half |
| Find Minimum in Rotated Sorted Array | Medium | Compare with the right end |
| Koko Eating Bananas | Medium | Search the answer |
| Capacity to Ship Packages | Medium | Search the answer |
| Find Peak Element | Medium | Follow the slope |
| Time Based Key-Value Store | Medium | Search timestamps |
| Median of Two Sorted Arrays | Hard | Search the split |
| Split Array Largest Sum | Hard | Search the answer |

### Interview questions

#### Basic

1. Write a binary search and explain your loop invariant.
   - Follow-up: how many steps for a billion items?
2. What must be true of the data?

#### Intermediate

3. Count how often a value occurs in a sorted list.
4. Search a rotated sorted list.
   - Follow-up: what if values repeat?
5. Why might `(low + high) / 2` be wrong?

#### Senior and staff

6. Find the smallest number of workers that finishes all jobs within an hour.
   - Follow-up: how do you prove the search is valid?
7. A test fails on today's build and passed last week. How do you find the cause?
   - Follow-up: the test is flaky. Now what?
8. Why do databases use B-trees rather than binary search trees on disk?

#### Live problem

9. "Errors started some time last night in a very large log file. Find the first one." Describe the approach.

## Answer outlines

### 1. Invariant

State what is known outside the range, for example everything before `low` is too small and everything from `high` is large enough. About 30 steps for a billion.

### 2. Requirement

The question asked at each position changes from no to yes only once. Sorted data is the usual way to get that.

### 3. Counting

`upper_bound` minus `lower_bound`, two searches.

### 4. Rotated list

One half is always in order. Test whether the target lies in it. With duplicates you may be unable to tell, and the worst case is `O(n)`.

### 5. Midpoint

The sum can overflow fixed-size integers. Use `low + (high - low) / 2`.

### 6. Workers

Search on the worker count, testing whether a schedule fits. It is valid because adding a worker never makes the best schedule worse. Make sure your test finds that best schedule, or is exact for your rules.

### 7. Regression

Bisect the commits with an automated test. If it is flaky, run it several times per step or make it deterministic first, and check the result by reverting the suspect change.

### 8. B-trees

Disk reads are slow and come in blocks. A node holding hundreds of keys makes the tree a few levels deep.

### 9. First error in a log

If lines are in time order, binary search by byte offset, moving to the next line start, to find a time before the errors. The first error itself is not a clean boundary if errors are intermittent, so narrow down with the search and then scan.

## Quick recall

- Find the first yes.
- Include `low`, exclude `high`, and stay consistent.
- Answer space: bounds, test, monotonic.
- `lower_bound` uses `>=`, `upper_bound` uses `>`.
- Fixed-size integers can overflow at the midpoint.
- Wrong assumptions give wrong answers silently.

Review these after 1, 3, 7, 21 and 60 days:

1. Write `first_true` from memory.
2. When does a binary search loop for ever?
3. What are the four questions for an answer space search?
4. Which half of a rotated list is in order?
5. What did Bloch's fix change?
6. What does `git bisect run` expect from the command?
7. Why is flakiness a problem for bisection?

## Wrapping up and further reading

Do not memorise five variants. Memorise one boundary function, then spend your thought on the question you ask it. Before using it, say out loud why the answer can change only once.

Further reading:

- [Python documentation: bisect](https://docs.python.org/3/library/bisect.html)
- [Go documentation: sort.Search](https://pkg.go.dev/sort#Search)
- [Git documentation: git bisect](https://git-scm.com/docs/git-bisect)
- [Google Research: nearly all binary searches and mergesorts are broken](https://research.google/blog/extra-extra-read-all-about-it-nearly-all-binary-searches-and-mergesorts-are-broken/)
