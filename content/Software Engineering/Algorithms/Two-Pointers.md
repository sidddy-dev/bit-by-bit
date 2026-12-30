---
title: "Two pointers: turning nested loops into one pass"
date: 2026-12-29
tags: algorithms, coding, two pointers, arrays, python, go, interview
---

You need two numbers in a sorted list that add up to a target. You could try every pair, and for a million numbers that is about half a trillion pairs. Or you could start with one finger on the smallest number and one on the largest, and move one of them each step. That takes at most a million steps. Why is it safe to skip almost every pair?

The short answer is that the order in the data lets you prove, after each comparison, that one element can never be part of an answer. You throw it away by moving a pointer past it. A "pointer" here is only an index into the list.

## Why it matters

Two pointers is one of the most frequent interview patterns, because it shows whether you can replace a nested loop with an argument about why work can be skipped. The same technique appears in merging sorted files, joining sorted data, parsing text and compacting a list without extra memory.

Read [arrays, strings and hashing](Arrays-Strings-and-Hashing.md) first. Hashing solves many of the same problems by spending memory. Two pointers often needs none, provided the data is ordered or has some other structure you can use.

## The pieces involved

There are four common shapes.

```mermaid
flowchart TD
    T["Two pointers"] --> O["Opposite ends: start at both ends and move inwards"]
    T --> R["Reader and writer: both move forward, the writer lags"]
    T --> M["Two sequences: one pointer in each"]
    T --> F["Slow and fast: one moves twice as far"]
```

- Opposite ends suits sorted data, pairs and symmetry checks.
- Reader and writer rewrites a list in place.
- Two sequences merges or compares sorted lists.
- Slow and fast finds cycles and middles, mainly in linked lists, which have their own article later.

A sliding window is a close relative, where two forward pointers mark the ends of a range. It also gets its own article.

## Why moving a pointer is safe

Take the sorted list `[2, 7, 11, 15]` and a target of 18.

| Left | Right | Sum | Decision |
|---|---|---|---|
| 2 | 15 | 17 | Too small, move left up |
| 7 | 15 | 22 | Too big, move right down |
| 7 | 11 | 18 | Found |

At the first step the sum 17 is too small. The 2 has just been tried with the largest remaining number and still falls short. With any smaller partner it would fall further short. So 2 cannot be in any answer, and you can drop it. The same reasoning drops the 15 when a sum is too big.

```mermaid
flowchart TD
    S["left at start, right at end"] --> C{"left before right?"}
    C -->|No| N["No answer"]
    C -->|Yes| Q{"Compare the sum with the target"}
    Q -->|Equal| Y["Answer found"]
    Q -->|Too small| L["Move left forward"]
    Q -->|Too big| R["Move right back"]
    L --> C
    R --> C
```

Every step removes one element, so there are at most `n - 1` steps.

The invariant, a statement that stays true through the whole loop, is: if an answer exists, it lies between `left` and `right`. In an interview, say the invariant before you write the loop. It tells you which pointer to move and when to stop.

## Recognising the pattern

Think of two pointers when you see:

- A sorted array or string, and a question about pairs or triples.
- "In place" or "with `O(1)` extra space", for removing, moving or partitioning items.
- A check from both ends, such as a palindrome or reversing.
- Two sorted inputs to merge, intersect or compare.
- A nested loop where the inner index never needs to go back.

It is usually the wrong tool when the data is unsorted and you must report original positions, because sorting loses them. A hash map is simpler there. If you may sort, include the `O(n log n)` cost, and keep the original positions beside the values if you need them.

## Reusable templates

### Opposite ends

```python
def is_palindrome(text: str) -> bool:
    left, right = 0, len(text) - 1
    while left < right:
        if not text[left].isalnum():
            left += 1
        elif not text[right].isalnum():
            right -= 1
        elif text[left].lower() != text[right].lower():
            return False
        else:
            left += 1
            right -= 1
    return True
```

Each turn of the loop moves at least one pointer, which guarantees that it ends.

### Reader and writer

```python
def move_to_front(items: list, keep) -> int:
    write = 0
    for value in items:          # the reader
        if keep(value):
            items[write] = value
            write += 1
    return write                 # the first `write` items are the result
```

The writer never passes the reader, so nothing is overwritten before it is read.

### Two sequences

```python
def merge(a: list[int], b: list[int]) -> list[int]:
    i = j = 0
    out: list[int] = []
    while i < len(a) and j < len(b):
        if a[i] <= b[j]:
            out.append(a[i])
            i += 1
        else:
            out.append(b[j])
            j += 1
    out.extend(a[i:])
    out.extend(b[j:])
    return out
```

Do not forget the leftovers. Using `<=` keeps equal items from `a` first, which makes the merge stable.

## Worked problems

Try each for a few minutes before reading the solution.

### 1. Remove duplicates from a sorted list (easy)

Rewrite a sorted list so that its first `k` items are the distinct values in order, and return `k`. Use `O(1)` extra space.

Building a new list is easy but uses `O(n)` space. Use a reader and a writer. Keep a value only if it differs from the last one kept.

```python
def remove_duplicates(nums: list[int]) -> int:
    write = 0
    for value in nums:
        if write == 0 or value != nums[write - 1]:
            nums[write] = value
            write += 1
    return write
```

In Go, you can return the shortened slice:

```go
func removeDuplicates(nums []int) []int {
    write := 0
    for _, value := range nums {
        if write == 0 || value != nums[write-1] {
            nums[write] = value
            write++
        }
    }
    return nums[:write]
}
```

Cost: `O(n)` time, `O(1)` space. Edge cases: an empty list, and a list where every value is the same. To allow each value twice, compare with `nums[write - 2]` once `write` is at least 2.

### 2. A pair with a given sum, sorted input (easy to medium)

Return the positions of two items that add up to the target, or an empty list.

```python
def pair_with_sum(nums: list[int], target: int) -> list[int]:
    left, right = 0, len(nums) - 1
    while left < right:
        total = nums[left] + nums[right]
        if total == target:
            return [left, right]
        if total < target:
            left += 1
        else:
            right -= 1
    return []
```

Cost: `O(n)` time, `O(1)` space. The condition is `left < right`, not `<=`, because the two items must be different.

### 3. The container that holds the most water (medium)

Each number is the height of a wall, and walls are one unit apart. Pick two walls. The water they hold is the shorter height times the distance between them. Find the largest amount.

All pairs is `O(n^2)`. Start with the widest container. Any other container is narrower, so to do better it needs a taller short wall. Moving the taller wall inwards cannot help, because the water is still limited by the shorter one. So move the shorter.

```python
def max_water(heights: list[int]) -> int:
    left, right = 0, len(heights) - 1
    best = 0
    while left < right:
        best = max(best, min(heights[left], heights[right]) * (right - left))
        if heights[left] <= heights[right]:
            left += 1
        else:
            right -= 1
    return best
```

Cost: `O(n)` time, `O(1)` space. For `[1, 8, 6, 2, 5, 4, 8, 3, 7]` the answer is 49, from the walls of height 8 and 7, which are 7 apart. No sorting is involved: the safety argument comes from the geometry.

### 4. Three numbers that add to zero (medium)

Return every distinct triple of values from the list that sums to zero.

All triples is `O(n^3)`. Sort, fix the first number, and use opposite ends on the rest to find the other two.

```python
def three_sum(nums: list[int]) -> list[list[int]]:
    nums = sorted(nums)
    result: list[list[int]] = []
    for i in range(len(nums) - 2):
        if nums[i] > 0:
            break                        # three positives cannot reach zero
        if i > 0 and nums[i] == nums[i - 1]:
            continue                     # same first value as before
        left, right = i + 1, len(nums) - 1
        while left < right:
            total = nums[i] + nums[left] + nums[right]
            if total < 0:
                left += 1
            elif total > 0:
                right -= 1
            else:
                result.append([nums[i], nums[left], nums[right]])
                left += 1
                right -= 1
                while left < right and nums[left] == nums[left - 1]:
                    left += 1            # skip repeated second values
    return result
```

For `[-1, 0, 1, 2, -1, -4]` the result is `[[-1, -1, 2], [-1, 0, 1]]`.

Cost: `O(n^2)` time, since sorting at `O(n log n)` is smaller. Extra space is `O(n)` here for the sorted copy, not counting the output. The duplicate handling is what interviewers watch: skip a repeated first value, and after a match skip repeated second values.

### 5. Trapped rain water (hard)

The numbers are bar heights of width one. How much water stays between the bars after rain?

Above each position, the water reaches the lower of the tallest bar to its left and the tallest to its right. Computing both maximums in arrays takes `O(n)` time and `O(n)` space. Two pointers removes the arrays.

```python
def trapped_water(heights: list[int]) -> int:
    left, right = 0, len(heights) - 1
    left_max = right_max = total = 0
    while left < right:
        if heights[left] <= heights[right]:
            left_max = max(left_max, heights[left])
            total += left_max - heights[left]
            left += 1
        else:
            right_max = max(right_max, heights[right])
            total += right_max - heights[right]
            right -= 1
    return total
```

Why is it enough to know only one side? You process the side whose current bar is lower. That guarantees there is a bar on the other side at least as tall as this side's maximum, so this side's maximum alone decides the water level.

Cost: `O(n)` time, `O(1)` space. For `[0, 1, 0, 2, 1, 0, 1, 3, 2, 1, 2, 1]` the answer is 6.

## Common mistakes

### Using <= when the items must differ

Wrong, because both pointers can reach the same element and use it twice:

```python
while left <= right:
```

Right for pairs:

```python
while left < right:
```

Binary search does use `<=` in one of its forms. Do not copy the condition without asking what it means here.

### A branch that moves nothing

Every path through the loop must move a pointer or return, otherwise the loop never ends.

### Sorting when positions matter

Wrong: sort, then return indexes into the sorted list as if they were the original ones. Right: sort pairs of value and position.

```python
ordered = sorted((value, index) for index, value in enumerate(nums))
```

### Forgetting the precondition

Opposite ends on an unsorted list gives wrong answers without any error. State the assumption, or check it in a test.

### Skipping duplicates in the wrong place

Skipping before you have recorded a match can lose valid answers such as `[0, 0, 0]`. Record first, then skip.

### Changing a list while iterating by index

Calling `list.remove` or `pop` in the middle shifts items and costs `O(n)` each time. Use a reader and writer, then cut the tail once.

## Hands-on lab

Goal: see the speed difference, then find a bug by testing against a slow but obviously correct solution. That second skill is worth having in every coding round.

You need Python 3. Nothing is installed or changed. Save this as `pointers.py`:

```python
import time

def brute(nums, target):
    for i in range(len(nums)):
        for j in range(i + 1, len(nums)):
            if nums[i] + nums[j] == target:
                return [i, j]
    return []

def fast(nums, target):
    left, right = 0, len(nums) - 1
    while left < right:
        total = nums[left] + nums[right]
        if total == target:
            return [left, right]
        if total < target:
            left += 1
        else:
            right -= 1
    return []

for n in (1_000, 2_000, 4_000, 8_000):
    data = list(range(n))
    for name, fn in (("brute", brute), ("two pointers", fast)):
        start = time.perf_counter()
        fn(data, -1)                      # no pair exists: the worst case
        print(f"{n:>5} {name:<13} {time.perf_counter() - start:.5f}s")
```

Run `python3 pointers.py`. In one run on an Apple M4 laptop, the brute force version took about 0.02, 0.05, 0.14 and 0.52 seconds. At the larger sizes, each doubling made it close to four times slower. Small timings are noisy. The two pointer version took 0.0002 seconds or less at every size.

### Break it

This version passes `[2, 7, 11, 15]` with target 9. Save it as `bug_hunt.py`:

```python
import random

def brute(nums, target):
    return any(nums[i] + nums[j] == target
               for i in range(len(nums)) for j in range(i + 1, len(nums)))

def buggy(nums, target):
    left, right = 0, len(nums) - 1
    while left <= right:
        total = nums[left] + nums[right]
        if total == target:
            return [left, right]
        if total < target:
            left += 1
        else:
            right -= 1
    return []

random.seed(1)
for trial in range(10_000):
    nums = sorted(random.sample(range(20), random.randint(2, 6)))
    target = random.randint(0, 30)
    if bool(buggy(nums, target)) != brute(nums, target):
        print("trial", trial, nums, target, buggy(nums, target))
        break
```

Run it. Read the failing case, explain in one sentence what went wrong, fix one character and run it again. Then write the same kind of test for `three_sum`.

### Cleanup

Delete `pointers.py` and `bug_hunt.py`.

## A real incident: Cloudbleed, a pointer past the end

This comes from Cloudflare's own incident report of February 2017.

Symptom: a researcher at Google's Project Zero reported corrupted web pages in responses that had passed through Cloudflare. Cloudflare's servers were reading past the end of a buffer and returning other memory, which could include cookies, authentication tokens and request bodies. Search engines had cached some of it.

Root cause: an HTML parser tracked its position with a pointer, `p`, and the end of the buffer with another, `pe`. The generated code checked for the end with equality:

```c
if ( ++p == pe )
    goto _test_eof;
```

In one error path, on a page that ended with an unfinished tag, the parser failed to step `p` back before moving on. `p` was incremented past `pe`, so it was never equal to it again and the parser kept reading. The report says a `>=` check would have caught it. The fault was in how Cloudflare used the parser generator, not in the generator.

```mermaid
flowchart LR
    A["p reaches pe"] --> B["error path does not step back"]
    B --> C["p is incremented again, now past pe"]
    C --> D["check p == pe is false"]
    D --> E["parser reads other memory"]
```

Why it appeared then: the bug had been present for years. A new parser introduced alongside it changed how buffers were passed, which made the leak possible.

Response: Cloudflare used feature switches to disable the affected features, with the first mitigation 47 minutes after the report, and completed the fix worldwide in under 7 hours. The report puts the period of greatest impact at February 13 to 18, with about 1 in 3,300,000 requests potentially leaking memory, and says no evidence of malicious use had been found.

Lessons:

- A loop condition should still hold when a pointer jumps by more than one. Prefer `<` or `>=` to `==` for bounds.
- Test inputs that end in the middle of something.
- A change elsewhere can expose an old bug.
- Kill switches turn a long incident into a short one.

Source: [Cloudflare incident report on the parser memory leak](https://blog.cloudflare.com/incident-report-on-memory-leak-caused-by-cloudflare-parser-bug/).

## Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| Loop never ends | A branch moves no pointer | Each path, with a two item input |
| `IndexError` | An inner `while` lacks a bounds check | Put `left < right` in every inner loop |
| Same element used twice | `<=` where `<` was needed | The loop condition |
| Misses some answers | Input not sorted, or skipping too early | Sort, and record before skipping |
| Duplicate results | Repeated values not skipped | Test with many equal values |
| Wrong answer on empty input | Starting `right` at -1 not handled | Test length 0 and 1 |
| Items lost when rewriting in place | Writer overtook the reader | The writer must never pass the reader |
| Works on small tests only | An edge case in the movement rule | Compare with brute force on random inputs |

## At scale

### Sorted data larger than memory

Merging is the heart of external sorting: sort pieces that fit in memory, write each out, then merge them by reading a little of each at a time. With many pieces, a heap chooses the next smallest, giving `O(n log k)` for `k` pieces. Python's `heapq.merge` does this lazily.

The same forward-only scan is a merge join in a database: two inputs sorted on the join key, one pointer in each.

```python
import heapq

with open("a.log") as a, open("b.log") as b:
    for line in heapq.merge(a, b):
        handle(line)
```

This assumes that each file is already sorted and that lines compare in the right order, for example when each begins with a timestamp in the same format.

### Trade-offs

| Approach | Time | Extra space | Needs |
|---|---|---|---|
| Brute force pairs | `O(n^2)` | `O(1)` | Nothing |
| Hash map | `O(n)` average | `O(n)` | Hashable values |
| Two pointers on sorted data | `O(n)` | `O(1)` | Sorted input |
| Sort, then two pointers | `O(n log n)` | Depends on the sort | Permission to reorder or copy |

### Production concerns

- Data that arrives out of order breaks the precondition of a merge. Check the order as you read, or buffer and sort within a bounded delay.
- Parsers that move positions by hand are a common source of security bugs. In memory-safe languages an overrun raises an error instead of leaking data, but an endless loop is still possible.
- Fuzz anything that parses input from outside: feed it random and truncated data automatically.

## Practice list and interview questions

### Practice problems

Find these by name on a common practice site. Say the invariant aloud before coding.

| Problem | Difficulty | Shape |
|---|---|---|
| Valid Palindrome | Easy | Opposite ends |
| Move Zeroes | Easy | Reader and writer |
| Squares of a Sorted Array | Easy | Opposite ends |
| Merge Sorted Array | Easy | Two sequences, from the back |
| Two Sum II, input sorted | Medium | Opposite ends |
| Sort Colors | Medium | Three pointers |
| 3Sum Closest | Medium | Fix one, then opposite ends |
| Boats to Save People | Medium | Greedy with opposite ends |
| 4Sum | Medium | Fix two, then opposite ends |
| Median of Two Sorted Arrays | Hard | Merge first, then binary search |

### Interview questions

Answer each out loud before reading the outlines.

#### Basic

1. When can you use two pointers from opposite ends?
   - Follow-up: what if the list is not sorted?
2. How do you remove items from an array in place?
   - Follow-up: why is calling remove in a loop slow?

#### Intermediate

3. Prove that the pair search never misses an answer.
   - Follow-up: what is the invariant?
4. In the water container problem, why move the shorter wall?
   - Follow-up: what if both are equal?
5. How would you extend three sum to `k` numbers?
   - Follow-up: what does it cost?

#### Senior and staff

6. Merge 500 sorted log files into one. How?
   - Follow-up: one file is slightly out of order. Now what?
7. When would you prefer a hash map even though the data is sorted, or two pointers even though it is not?
8. How do you test a function that walks through untrusted input?

#### Live problem

9. "Given two lists of user sessions, each sorted by start time and without overlaps inside a list, return the periods covered by both." Explain your approach, then code it.

## Answer outlines

### 1. Opposite ends

When each comparison proves that one end can be discarded, usually because the data is sorted or because of symmetry. If unsorted, sort first or use a hash map.

### 2. In place removal

A writer index collects kept items, then the tail is cut. Each call to remove searches and shifts, so a loop of them is `O(n^2)`.

### 3. Correctness

Invariant: if an answer exists, both of its items are within the range. When the sum is too small, the left item fails even with the largest candidate, so removing it preserves the invariant. The case for too large is the mirror. The range shrinks each step, so it ends.

### 4. Shorter wall

Every narrower container that keeps the shorter wall holds no more than the current one. If both are equal, either may move.

### 5. k numbers

Sort, fix values recursively until two remain, then use opposite ends, skipping duplicates at each level. Time `O(n^(k-1))` for `k` of at least 3. A hash of pair sums can trade memory for time.

### 6. Merging many files

Read line by line, keep the next line of each file in a heap, output the smallest and refill from that file: `O(n log k)` time and `O(k)` memory. Check open file limits, merging in rounds if needed. For disorder, keep a bounded buffer for a time window and report lines later than that.

### 7. Choosing

Hash map when original positions matter and sorting would lose them, or when lookups are many and unordered. Two pointers on unsorted data is still right when the safety argument does not need order, as with the water container or palindromes.

### 8. Testing

Empty, one item, truncated and oversized inputs, compare with a simple reference, run fuzzing with bounds checking tools, and put a limit on time and steps.

### 9. Overlapping sessions

Keep one pointer in each list. The overlap of the two current sessions runs from the later start to the earlier end, if that is not empty. Then advance whichever session ends first, because it cannot overlap anything later. `O(m + n)` time.

```python
def overlaps(a: list[tuple[int, int]], b: list[tuple[int, int]]) -> list[tuple[int, int]]:
    i = j = 0
    result: list[tuple[int, int]] = []
    while i < len(a) and j < len(b):
        start = max(a[i][0], b[j][0])
        end = min(a[i][1], b[j][1])
        if start < end:
            result.append((start, end))
        if a[i][1] < b[j][1]:
            i += 1
        else:
            j += 1
    return result
```

This treats a session as including its start but not its end, so sessions that only touch do not overlap. Ask the interviewer which they want.

## Quick recall

- A pointer is an index. Moving it throws elements away.
- State the invariant before writing the loop.
- Four shapes: opposite ends, reader and writer, two sequences, slow and fast.
- Use `left < right` when the two items must differ.
- Every path must make progress.
- Sorting loses positions.
- Test against brute force.

Review these after 1, 3, 7, 21 and 60 days:

1. Why can the smallest value be discarded when the sum is too small?
2. What does the writer pointer guarantee?
3. Why move the shorter wall?
4. How do you avoid duplicate triples?
5. What is the time cost of three sum?
6. In trapped water, why is one side's maximum enough?
7. How do you find the overlap of two time ranges?
8. What let the Cloudflare parser run past its buffer?

## Wrapping up and further reading

The code for two pointers is short. The skill is in the sentence that justifies it: "after this comparison, I know this element can never be part of an answer, because". If you can finish that sentence, write the loop. If you cannot, you probably need a different tool, and saying so is also a good answer.

Further reading:

- [Python documentation: heapq.merge](https://docs.python.org/3/library/heapq.html#heapq.merge)
- [Python documentation: time complexity of built-in types](https://docs.python.org/3/builtins/time-complexity.html)
- [Cloudflare incident report, February 2017](https://blog.cloudflare.com/incident-report-on-memory-leak-caused-by-cloudflare-parser-bug/)
