---
title: "Arrays, strings and hashing for coding interviews"
date: 2026-12-29
tags: algorithms, coding, arrays, strings, hashing, python, go, interview
---

You are asked whether two words are anagrams, or which items appear most often, or whether a list contains a certain pair. Your first idea is to compare everything with everything. It works on the examples and is far too slow on real input. What do you reach for instead?

Very often the answer is a hash table: remember what you have already seen, so that you can ask about it in one step. Arrays, strings and hash tables are the most common tools in coding interviews, and most later patterns are built on them.

## Why it matters

In interviews these problems open many coding rounds, and weak handling of them ends the round early. In production the same ideas are everywhere: deduplicating events, counting requests per client, indexing records by ID, and choosing which server holds a key.

Read [complexity analysis and the interview approach](Complexity-Analysis-and-the-Coding-Interview-Approach.md) first. It covers the routine used here, and solves two starter problems (two numbers with a target sum, and the first unique character) that are not repeated.

## The pieces involved

```mermaid
flowchart LR
    K["Key: a word, number or tuple"] --> H["Hash function"]
    H -->|"a large number"| I["Index into the table"]
    I --> S0["Slot 0"]
    I --> S1["Slot 1: key and value"]
    I --> S2["Slot 2"]
    A["Array: items side by side in memory"] -.->|"the table is built on one"| S1
```

An array stores items next to each other, so it can jump straight to position `i`. A hash table adds a step in front: a hash function turns a key into a number, and that number chooses a position in an array. You get direct access by name instead of by position.

## Arrays and strings

### Arrays

An array is a block of memory holding items of the same size side by side. The address of item `i` is the start plus `i` times the item size, so reading it is `O(1)`. Inserting or removing in the middle means shifting everything after it, which is `O(n)`.

In other words, the items sit one after another with no gaps, like a row of identical lockers. Take `[10, 20, 30, 40]`, where each number takes 4 bytes and the array starts at address 1000:

```text
index:       0        1        2        3
         +--------+--------+--------+--------+
value:   |   10   |   20   |   30   |   40   |
         +--------+--------+--------+--------+
address:  1000     1004     1008     1012
```

- Block of memory: one continuous stretch, here bytes 1000 to 1015.
- Same size: every box is 4 bytes.
- Side by side: the next box starts where the previous one ends.

So the computer can calculate where any item is, without searching:

```text
address = start + index × size
item 3  = 1000  + 3     × 4    = 1012  →  40
```

That is one calculation whether the array has 4 items or 4 million, which is what `O(1)` (constant time) means. If the sizes differed, this formula would not work.

The price is that no gaps are allowed. To insert `15` after `10`, everything behind it has to move right, assuming there is a free box at the end:

```text
before:  [10][20][30][40][  ]
shift:   [10][  ][20][30][40]
insert:  [10][15][20][30][40]
```

The more items there are to move, the longer it takes. That is `O(n)`.

To memorise: same size and side by side gives fast reading, but slow inserting in the middle.

A dynamic array, such as a Python list or a Go slice, keeps spare capacity and grows when full, so appending is `O(1)` amortized. A Python list holds references to objects rather than the objects themselves.

Go slices have a trap worth knowing. A slice is a view onto an underlying array, so two slices can share memory:

```go
a := []int{1, 2, 3, 4}
b := a[:2]
b = append(b, 99)   // there is spare capacity, so this overwrites a[2]
// a is now [1 2 99 4]
```

Writing `b := a[:2:2]` limits the capacity, so that `append` copies instead.

### Strings

A string is an array of bytes or characters that, in Python and Go, cannot be changed. "Changing" one builds a new one, so collect pieces and join them once.

```python
"".join(pieces)          # O(total length)
```

Ask what a "character" means. These two strings look identical and are not equal:

```console
$ python3 -c 'a, b = "caf\u00e9", "cafe\u0301"; print(a, b, a == b, len(a), len(b))'
café café False 4 5
```

The first uses one code point for `é`, the second an `e` followed by a combining accent. `unicodedata.normalize("NFC", text)` makes them match. In Go, `len("café")` is 5 because it counts bytes, while `len([]rune("café"))` is 4.

In an interview, ask "can I assume lowercase English letters?" The answer changes your data structure and your space cost.

## How hashing works

A hash function turns a key into a number. It must give the same result for equal keys, be fast, and spread different keys evenly. The table takes that number modulo its size, or something equivalent, to pick a slot.

In other words, the key (such as a name) becomes a number, and the number decides which box of an array to use. Take an array with 8 boxes and a toy hash function that adds up the character codes of the letters:

```text
key      hash function        number     number % 8     slot
"cat" →  99 + 97 + 116    =    312    →      0      →    0
"cow" →  99 + 111 + 119   =    329    →      1      →    1
"dog" →  100 + 111 + 103  =    314    →      2      →    2

slot:    0       1       2       3   4   5   6   7
       [cat]   [cow]   [dog]   [ ] [ ] [ ] [ ] [ ]
```

`%` (modulo) is the remainder after division. `312 ÷ 8` leaves 0, so `cat` goes in slot 0. The result is always from 0 to 7, so it always fits the array.

| Rule | Meaning | If broken |
|---|---|---|
| Same result for equal keys | `"cat"` always gives the same number while the program runs | You store it in one box and search in another |
| Fast | Working out the number is cheap | Every read and write becomes slow |
| Spreads keys evenly | Different keys usually land in different boxes | Keys pile into the same box |

The toy function is bad at the third rule, because it ignores the order of the letters:

```text
"cat" → 312 → slot 0
"act" → 312 → slot 0     same letters, same sum
```

Real hash functions take the order into account and spread keys much better.

"Or something equivalent" means there are other ways to turn the number into a slot. When the size is a power of two, such as 8, `number & 7` is a quicker bit operation that gives the same result here.

To memorise: key, then number, then slot. It works like an array, except that the index is calculated from the key.

### Collisions

Two different keys can land on the same slot. This is a collision, and every table needs a plan for it.

```mermaid
flowchart TD
    C["Two keys want the same slot"] --> CH["Chaining: the slot holds a small list of entries"]
    C --> OA["Open addressing: try another slot in a fixed sequence"]
```

In the earlier example, `cat` is already in slot 0 and `act` also wants slot 0. The table needs a rule so that one does not overwrite the other.

With chaining, each slot holds a small list, so both keys stay in slot 0:

```text
slot 0 → [cat] → [act]
slot 1 → [cow]
slot 2 → [dog]
slot 3 → (empty)
```

To find `act`, go to slot 0 and walk the list: `cat`? No. `act`? Yes.

With open addressing, each slot holds only one key, so `act` looks for another free slot. The simplest sequence is "try the next one":

```text
act wants slot 0

slot 0 [cat]  taken ─┐
slot 1 [cow]  taken ─┤ keep moving
slot 2 [dog]  taken ─┘
slot 3 [act]  free, put it here
```

To find `act`, follow the same path: slot 0, 1, 2, 3. Reaching an empty slot first would mean the key is not there.

This creates a catch when deleting. If you simply empty slot 1 (`cow`), a search for `act` stops there and wrongly says "not found". So the table leaves a "deleted" marker, often called a tombstone, and searches continue past it.

| | Chaining | Open addressing |
|---|---|---|
| Where the extra key goes | A list in the same slot | A different slot |
| Can it hold more keys than slots? | Yes | No, it must grow first |
| Deleting | Remove from the list | Leave a marker |

To memorise: chaining means "share the box", and open addressing means "find another box".

Java's `HashMap` uses chaining and turns a very long chain into a tree. CPython's `dict` and `set` use open addressing.

Either way, a lookup finds the slot and then compares keys for equality. With few collisions that is `O(1)` on average. If everything collides, it degrades to a linear search, `O(n)` per operation and `O(n^2)` to insert `n` items.

### Load factor and resizing

The load factor is the number of entries divided by the number of slots. As it rises, collisions become more common, so the table grows and every entry is placed again. That one operation is `O(n)`, but it happens rarely enough that insertion stays `O(1)` amortized.

In other words, the table watches how full it is, and moves to a bigger one before it gets crowded.

```text
load factor = entries ÷ slots = 3 ÷ 4 = 0.75   (75% full)
```

With 4 slots, `cat` (312) and `bee` (300) both get slot 0, because both divide evenly by 4:

```text
4 slots:   0            1       2     3
         [cat, bee]   [cow]   [ ]   [ ]
```

The table doubles to 8 slots, and every key's slot is calculated again using `% 8`:

```text
8 slots:   0       1      2     3      4      5     6     7
         [cat]   [cow]   [ ]   [ ]   [bee]   [ ]   [ ]   [ ]

load factor: 3 ÷ 8 = 0.375
```

Keys cannot just be copied to the same positions, because the slot depends on the table size. `bee` was in slot 0 and now belongs in slot 4.

Real tables decide when to grow for you. Java's `HashMap` does it at 0.75 by default, and CPython's `dict` at about two thirds.

"Amortized" means the average cost when the rare expensive step is spread over all the cheap ones:

```text
insert, insert, insert ...   cheap (one step each)
table full → move all        expensive (n steps)
insert, insert, insert ...   cheap again, for much longer
```

Because the size doubles each time, resizes get further apart. If a table resizes at 4, 8, 16 and 32 entries, that is 60 moves for 32 inserts, fewer than 2 extra per insert. This stays true however large the table grows.

To memorise: too full, so double the size and place everything again.

### What can be a key

A key must not change while it is in the table, otherwise it would be looked for in the wrong slot. In Python, lists, dictionaries and sets cannot be keys. Use a tuple or a `frozenset`.

```python
seen = {}
seen[(3, 4)] = "ok"      # a tuple works
seen[[3, 4]] = "no"      # TypeError: a list is not hashable
```

If you define `__eq__` on your own class, define `__hash__` too, so that equal objects have equal hashes.

### Order

A Python `dict` keeps insertion order, which the language guarantees since 3.7. A `set` does not promise any order. Go map iteration order is unspecified and deliberately varies, so never depend on it.

### Randomised hashes

Python mixes a random seed into the hashes of strings and bytes, so `hash("interview")` differs from one run to the next unless `PYTHONHASHSEED` is fixed. This makes it hard to prepare colliding keys in advance. It also means you must not store these hashes or use them to choose a server. Use a stable hash such as SHA-256 for that.

## Recognising the pattern

| The problem says | Think of | What you store |
|---|---|---|
| "Have we seen it before?", duplicates | Set | The items |
| "How many of each?", most frequent | Counter | Item to count |
| "Find the partner of this item" | Map | Value to position |
| "Group the ones that are alike" | Map of lists | A shared key to its members |
| "Values from 1 to n, no extra space" | The array itself | Put each value at its own index |
| "Only 26 letters" | Fixed array of counts | 26 numbers |

The key question in grouping problems is: what is the same for all members of a group and different between groups? Choosing that key is usually the whole problem.

If the input is already sorted, or you may sort it, two pointers or binary search may use less memory than hashing. Say so as an alternative.

## Reusable templates

```python
from collections import Counter, defaultdict

# Seen: stop at the first repeat
def first_repeat(items):
    seen = set()
    for item in items:
        if item in seen:
            return item
        seen.add(item)
    return None

# Count
def most_common_one(items):
    counts = Counter(items)
    return counts.most_common(1)[0][0] if counts else None

# Group by a key
def group_by(items, key_of):
    groups = defaultdict(list)
    for item in items:
        groups[key_of(item)].append(item)
    return groups
```

The Go versions use maps. A `map[T]struct{}` acts as a set, reading a missing key gives the zero value, and `value, ok := m[key]` tells you whether it was there.

```go
counts := make(map[string]int)
for _, word := range words {
    counts[word]++
}
```

## Worked problems

Try each for a few minutes before reading the solution.

### 1. Are two strings anagrams? (easy)

Two strings are anagrams if one is a rearrangement of the other.

Sorting both and comparing is `O(n log n)`. Counting is `O(n)`:

```python
from collections import Counter

def is_anagram(a: str, b: str) -> bool:
    return Counter(a) == Counter(b)
```

Space is `O(k)` for `k` distinct characters. Ask whether case and spaces count, and whether text needs Unicode normalising. Be ready to write the counting loop by hand if the interviewer does not want `Counter`.

The solution counts how many times each letter appears in both strings. An anagram uses exactly the same letters, the same number of times, so order can be ignored and only the counts matter.

```text
Counter("listen")  →  l:1  i:1  s:1  t:1  e:1  n:1
Counter("silent")  →  s:1  i:1  l:1  e:1  n:1  t:1
same letters, same counts       →  True

Counter("aab")     →  a:2  b:1
Counter("abb")     →  a:1  b:2
same letters, different counts  →  False
```

`Counter` is a dictionary, which is a hash table: the key is the letter and the value is its count. By hand it looks like this:

```python
def count(text):
    counts = {}
    for letter in text:
        counts[letter] = counts.get(letter, 0) + 1
    return counts

def is_anagram(a, b):
    return count(a) == count(b)
```

For `"aab"`, the dictionary grows one letter at a time:

```text
read 'a'  →  {'a': 1}
read 'a'  →  {'a': 2}
read 'b'  →  {'a': 2, 'b': 1}
```

`==` on two dictionaries checks that they have the same keys with the same values. The order in which the letters were added does not matter.

Each letter is read once and each dictionary update is `O(1)` on average, so counting is `O(n)`. Sorting does extra work to put the letters in order.

`"Listen"` and `"Silent"` give `False`, because `L` and `l` are different characters. Spaces count too. To ignore both, apply `.lower().replace(" ", "")` to each string first.

### 2. Group anagrams (medium)

Given a list of words, put the anagrams together.

Comparing every pair is slow and awkward. Instead find a key that anagrams share. The letters in sorted order work: `eat`, `tea` and `ate` all become `aet`.

```python
from collections import defaultdict

def group_anagrams(words: list[str]) -> list[list[str]]:
    groups: defaultdict[str, list[str]] = defaultdict(list)
    for word in words:
        groups["".join(sorted(word))].append(word)
    return list(groups.values())
```

What does `groups: defaultdict[str, list[str]] = defaultdict(list)` mean? It creates an empty dictionary called `groups`, and notes what will go in it.

```text
groups:   defaultdict[str, list[str]]   =   defaultdict(list)
──┬───    ─────────────┬─────────────       ───────┬─────────
 name          type hint (a label)          creates the object
```

- The right side does the work: `defaultdict(list)` is a dictionary that gives a new key an empty list automatically.
- The middle only describes it: the keys are strings and the values are lists of strings, such as `{"aet": ["eat", "tea"], "ant": ["tan"]}`.

Python does not enforce a type hint when the code runs. It helps readers, and editors such as VS Code can use it to warn you about mistakes. So `groups = defaultdict(list)` behaves the same, and the short version is fine in an interview.

The function line uses hints too: `words: list[str]` means it takes a list of strings, and `-> list[list[str]]` means it returns a list of lists of strings.

For `n` words of length up to `m`, the cost is `O(n m log m)` time and `O(n m)` space. If words use only lowercase letters, a tuple of 26 counts is an alternative key, giving `O(n m)` time.

The idea is to give every word a label made from its sorted letters. Anagrams get the same label, so they land in the same group.

```text
"tea"  →  sorted()  →  ['a', 'e', 't']  →  "".join()  →  "aet"
```

`sorted()` returns a list, and a list cannot be a dictionary key, so `"".join()` turns it back into a string.

Here is a trace for `["eat", "tea", "tan", "ate", "nat", "bat"]`:

```text
word    key     groups after this step
eat     aet     aet: [eat]
tea     aet     aet: [eat, tea]
tan     ant     aet: [eat, tea]        ant: [tan]
ate     aet     aet: [eat, tea, ate]   ant: [tan]
nat     ant     aet: [eat, tea, ate]   ant: [tan, nat]
bat     abt     aet: [eat, tea, ate]   ant: [tan, nat]   abt: [bat]
```

`groups.values()` drops the labels and keeps the groups.

`defaultdict(list)` creates an empty list the first time you use a new key. Comparing every pair of 10,000 words would take about 50 million comparisons, while this handles each word once.

To memorise: same sorted letters, same key, same group.

Can you use `defaultdict` in an interview? It is part of the standard library, so it is normally fine. When unsure, ask, and know the plain version too:

```python
def group_anagrams(words):
    groups = {}
    for word in words:
        key = "".join(sorted(word))
        if key not in groups:
            groups[key] = []
        groups[key].append(word)
    return list(groups.values())
```

A shorter option with a normal dictionary is `groups.setdefault(key, []).append(word)`.

Be ready for one follow-up: reading a missing key with `[]` adds it to a `defaultdict`. To check without adding it, use `in` or `.get()`.

```python
from collections import defaultdict

d = defaultdict(list)
d["xyz"]          # returns [] and also creates the key
print(len(d))     # 1
```

Built-ins such as `Counter`, `defaultdict` and `deque` are usually fine. If the question is to build that very thing, such as "design a hash map", do not use the ready-made one.

In Go:

```go
func groupAnagrams(words []string) map[string][]string {
    groups := make(map[string][]string)
    for _, word := range words {
        runes := []rune(word)
        slices.Sort(runes)
        key := string(runes)
        groups[key] = append(groups[key], word)
    }
    return groups
}
```

`slices` is in the standard library from Go 1.21.

### 3. The k most frequent items (medium)

Given a list, return the `k` items that appear most often. Ties may be returned in any order, and `k` is not larger than the number of distinct items.

Counting is easy. Sorting the counts costs `O(u log u)` for `u` distinct items, and a heap of size `k` costs `O(u log k)`. There is also a linear method: a count can never exceed `n`, so make one bucket per possible count.

```python
from collections import Counter

def top_k_frequent(items: list[int], k: int) -> list[int]:
    counts = Counter(items)
    buckets: list[list[int]] = [[] for _ in range(len(items) + 1)]
    for item, count in counts.items():
        buckets[count].append(item)

    result: list[int] = []
    for count in range(len(items), 0, -1):
        for item in buckets[count]:
            if len(result) == k:
                return result
            result.append(item)
    return result
```

Cost: `O(n)` time and space. Mention the heap too. It uses less extra memory beyond the counts and suits a small `k`.

### 4. Longest consecutive sequence (medium)

Given unsorted numbers, find the length of the longest run of consecutive values. For `[100, 4, 200, 1, 3, 2]` the answer is 4, for 1, 2, 3 and 4.

Sorting gives `O(n log n)`. For `O(n)` on average, put everything in a set and count upwards only from the start of a run:

```python
def longest_consecutive(nums: list[int]) -> int:
    values = set(nums)
    best = 0
    for x in values:
        if x - 1 not in values:      # x starts a run
            end = x
            while end + 1 in values:
                end += 1
            best = max(best, end - x + 1)
    return best
```

There is a `while` inside a `for`, yet it is linear: each value is walked over by only the one run it belongs to. Without the "starts a run" check it would be `O(n^2)`. Looping over `values` rather than `nums` also avoids repeating work for duplicates.

### 5. First missing positive number (hard)

Find the smallest positive integer that is not in the list, in `O(n)` time and `O(1)` extra space. You may change the list.

A set solves it in linear time but uses `O(n)` space. The insight: with `n` items, the answer is between 1 and `n + 1`. So the array itself can be the table, by putting value `v` at index `v - 1`.

```python
def first_missing_positive(nums: list[int]) -> int:
    n = len(nums)
    for i in range(n):
        while 1 <= nums[i] <= n and nums[nums[i] - 1] != nums[i]:
            j = nums[i] - 1
            nums[i], nums[j] = nums[j], nums[i]
    for i, x in enumerate(nums):
        if x != i + 1:
            return i + 1
    return n + 1
```

Trace `[3, 4, -1, 1]`. Value 3 swaps to index 2, giving `[-1, 4, 3, 1]`. At index 1, value 4 swaps to index 3, giving `[-1, 1, 3, 4]`, and then value 1 swaps to index 0, giving `[1, -1, 3, 4]`. The first index holding the wrong value is 1, so the answer is 2.

Cost: each swap puts one value in its final place, so there are at most `n` swaps and the time is `O(n)`. The check `nums[nums[i] - 1] != nums[i]` stops duplicates from looping for ever. Compute `j` before swapping, because `nums[i]` changes during the assignment.

## Common mistakes

### A key that is not unique to the group

Wrong, because `ad` and `bc` have the same sum:

```python
key = sum(ord(ch) for ch in word)
```

Right: use something that identifies the letters exactly, such as `"".join(sorted(word))`.

### Changing a collection while looping over it

Wrong, because it raises `RuntimeError`:

```python
for key in counts:
    if counts[key] == 1:
        del counts[key]
```

Right: build a new one, or loop over a copy.

```python
counts = {key: value for key, value in counts.items() if value > 1}
```

### Creating a grid with shared rows

Wrong, because all three rows are the same list:

```python
grid = [[0] * 3] * 3
```

Right:

```python
grid = [[0] * 3 for _ in range(3)]
```

### Forgetting what defaultdict does on a read

Reading a missing key of a `defaultdict` creates it. Use `key in d` or `d.get(key)` when you only want to check.

### Claiming O(1) for long keys

Hashing and comparing a string takes time in proportion to its length. With long keys, include that in your estimate.

## Hands-on lab

Goal: watch a hash table degrade when keys collide, then fix a grouping bug.

You need Python 3. Nothing is installed or changed. Save this as `collide.py`:

```python
import time

class Bad:
    def __init__(self, value):
        self.value = value

    def __hash__(self):
        return 1                      # every key collides

    def __eq__(self, other):
        return isinstance(other, Bad) and self.value == other.value

class Good(Bad):
    def __hash__(self):
        return hash(self.value)

def build(cls, n):
    keys = [cls(i) for i in range(n)]
    start = time.perf_counter()
    set(keys)
    return time.perf_counter() - start

for n in (1_000, 2_000, 4_000, 8_000):
    print(f"{n:>5}  good {build(Good, n):.5f}s  bad {build(Bad, n):.3f}s")
```

Run `python3 collide.py`. One run on an Apple M4 laptop printed:

```console
 1000  good 0.00003s  bad 0.021s
 2000  good 0.00010s  bad 0.081s
 4000  good 0.00012s  bad 0.347s
 8000  good 0.00028s  bad 1.518s
```

Each time `n` doubles, the colliding version takes about four times as long, which is quadratic. The only difference is the hash function.

Predict the time for 16,000 colliding keys before trying it.

### Break it

This function passes a quick test with `["eat", "tea", "tan"]` and gives wrong groups on other input:

```python
from collections import defaultdict

def group_anagrams_buggy(words):
    groups = defaultdict(list)
    for word in words:
        groups[sum(ord(ch) for ch in word)].append(word)
    return list(groups.values())
```

Find two short words that it wrongly puts together, explain why, and give two different correct keys with their costs.

### Cleanup

Delete `collide.py`.

## A real incident: hash flooding, 2011

This is a publicly disclosed vulnerability that affected many platforms at once, rather than one company's outage.

What happened: in December 2011, researchers Alexander Klink and Julian Wälde reported that several languages and web servers used predictable hash functions. An advisory listed Java, PHP, Python, Ruby, the V8 JavaScript engine and servers such as Tomcat and Jetty among those affected.

Root cause: web frameworks put request parameters into a hash table. With a predictable hash function, an attacker could prepare many parameter names that all collide, and there was often no limit on the number of parameters. That is the worst case from the lab, on demand.

```mermaid
sequenceDiagram
    participant A as Attacker
    participant W as Web server
    participant H as Hash table
    A->>W: one request with many colliding parameter names
    W->>H: insert each parameter
    H->>H: compare with every earlier entry
    Note over W,H: CPU stays busy while other requests wait
```

Impact, according to the advisory: a single crafted request could keep a CPU at 100%, possibly for hours depending on the server, using little bandwidth. The same kind of attack had been described for Perl in 2003.

Detection: the advisory does not describe one. In general, you would look for a few requests with unusual parameter counts alongside saturated CPU.

Fixes: the advisory lists patched versions. Some added limits on parameters. Python added optional hash randomisation in releases such as 3.2.3, and Python 3.3 turned it on by default.

Lessons:

- "`O(1)` on average" assumes the input is not chosen to hurt you.
- Limit the size and count of everything a user can send.
- Know which of your hash tables hold attacker-controlled keys.

Sources: [oCERT advisory 2011-003](http://ocert.org/advisories/ocert-2011-003.html) and [Python data model: `__hash__`](https://docs.python.org/3/reference/datamodel.html#object.__hash__).

## Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| `TypeError: unhashable type` | A list, dict or set used as a key | Convert to a tuple or `frozenset` |
| `KeyError` | Missing key read directly | `get`, `in` or `defaultdict` |
| `RuntimeError` about size changing | Modified while iterating | Loop over a copy |
| Unrelated items grouped together | Key is not unique to a group | Test with words that share a sum or length |
| Lookups fail for equal-looking text | Unicode form, case or spaces differ | `repr()`, normalise |
| Output order varies between runs | Relying on set or Go map order | Sort before comparing |
| Memory grows without limit | Entries are never removed | Bound the size or expire entries |
| Lookup cannot find an object just added | `__eq__` and `__hash__` disagree, or the key changed | Keep keys immutable |

## At scale

### Too many keys for memory

- Split by a hash of the key across files or machines, so each key is counted in one place. Use a stable hash, not Python's randomised `hash()`.
- Accept approximate answers: a Bloom filter answers "definitely not present" or "probably present", a Count-Min sketch estimates frequencies, and HyperLogLog estimates the number of distinct items.

### Spreading keys across servers

Choosing a server with `hash(key) % n` moves most keys when `n` changes. Consistent hashing moves only a small share, which is why caches and distributed databases use it. A very popular key still lands on one server, so watch for hot spots.

### Concurrency

Ordinary Go maps are not safe for concurrent writes, and the program can crash with `concurrent map writes`. Protect them with a mutex, or use `sync.Map` for the cases it is designed for. In Python, do not assume that "read, then update" is atomic. Use a lock.

### Trade-offs

| Choice | You gain | You pay |
|---|---|---|
| Hash table | Fast average lookup | Extra memory, no sorted order |
| Sorted array with binary search | Compact, range queries | `O(n)` insertion |
| Balanced tree or skip list | Order and `O(log n)` operations | More complex, slower single lookups |
| Bloom filter | Very small memory | False positives |

## Practice list and interview questions

### Practice problems

Find these by name on a common practice site. Give yourself 20 to 40 minutes each and say your plan aloud first.

| Problem | Difficulty | What it trains |
|---|---|---|
| Contains Duplicate | Easy | Sets |
| Ransom Note | Easy | Counting |
| Isomorphic Strings | Easy | Two-way mapping |
| Intersection of Two Arrays | Easy | Set operations |
| Product of Array Except Self | Medium | Prefix and suffix products |
| Valid Sudoku | Medium | Choosing keys |
| Encode and Decode Strings | Medium | Safe separators and lengths |
| Insert Delete GetRandom O(1) | Medium | Array plus map together |
| Find All Duplicates in an Array | Medium | The array as its own table |
| Minimum Window Substring | Hard | Counts with a sliding window |

### Interview questions

Answer each out loud before reading the outlines.

#### Basic

1. Why is reading an array element `O(1)`?
   - Follow-up: why is inserting at the front not?
2. How does a hash table find a key?
   - Follow-up: what is a collision?

#### Intermediate

3. What can and cannot be used as a key, and why?
   - Follow-up: what happens if a key changes after insertion?
4. When would you sort instead of hashing?
   - Follow-up: what if the input cannot be modified?

#### Senior and staff

5. When is a hash lookup slow, and how do you defend against it?
   - Follow-up: the keys come from the public internet.
6. You have 10 billion events and need the most frequent users. How?
   - Follow-up: the answer may be approximate. What changes?
7. You add one server to a cache cluster that uses `hash(key) % n`. What happens?
   - Follow-up: how would you fix it?

#### Live problem

8. "Design a structure that supports insert, delete and get a random element, each in `O(1)` on average." Explain your choice before coding.

## Answer outlines

### 1. Array access

The position is computed from the start address and the item size, with no searching. Inserting at the front shifts every item.

### 2. Finding a key

Hash the key, map the hash to a slot, then compare keys. A collision is two keys wanting one slot, resolved by chaining or by probing other slots.

### 3. Keys

Keys need a hash that matches equality and must not change. A changed key would sit in the slot of its old hash and could not be found.

### 4. Sorting instead

When memory is tight, when order or ranges are needed, or when a worst-case guarantee matters. Sorting is `O(n log n)`. If the input must not change, a sorted copy costs `O(n)` space, which removes much of the advantage.

### 5. Slow lookups

Many collisions, resizing pauses, very long keys. For public input: randomised hashing, limits on count and length, request timeouts, rate limits and monitoring of CPU per request.

### 6. Ten billion events

Partition by a hash of the user ID so each user is counted in one partition, count each with a map, keep a local top `k` and merge. For approximate answers, use a Count-Min sketch plus a small heap of candidates, or a heavy-hitters algorithm, and state the error.

### 7. Adding a server

Most keys now map to a different server, so the hit rate collapses and the database takes the load. Use consistent or rendezvous hashing with a stable hash, and warm the new server gradually.

### 8. Insert, delete and random

Keep values in an array and a map from value to array position. To delete, move the last item into the removed item's place, update its position and drop the end.

```python
import random

class RandomSet:
    def __init__(self) -> None:
        self.items: list[int] = []
        self.position: dict[int, int] = {}

    def insert(self, value: int) -> bool:
        if value in self.position:
            return False
        self.position[value] = len(self.items)
        self.items.append(value)
        return True

    def delete(self, value: int) -> bool:
        if value not in self.position:
            return False
        index = self.position.pop(value)
        last = self.items.pop()
        if index < len(self.items):      # the removed value was not at the end
            self.items[index] = last
            self.position[last] = index
        return True

    def get_random(self) -> int:
        return random.choice(self.items)
```

`get_random` assumes the set is not empty.

## Quick recall

- Array: position to item in `O(1)`. Hash table: key to item in `O(1)` on average.
- Set for "seen", counter for "how many", map of lists for "group".
- In grouping, find the key that members share and others do not.
- Keys must not change.
- Values from 1 to `n` can use the array as the table.
- Average is not worst case, especially with hostile input.

Review these after 1, 3, 7, 21 and 60 days:

1. What is the load factor, and why does the table resize?
2. Name two ways to resolve collisions.
3. Why can a list not be a dictionary key?
4. What key groups anagrams?
5. Why is longest consecutive sequence linear despite the inner loop?
6. In first missing positive, where does value `v` go?
7. Why should you not use Python's `hash()` to pick a server?
8. What was the root cause of the 2011 hash flooding attacks?

## Wrapping up and further reading

When you catch yourself searching the same data again and again, ask what you could remember instead, and under which key. That single habit solves a large share of coding questions. Then say what it costs in memory and what happens in the worst case, which is where senior answers stand out.

Further reading:

- [Python documentation: time complexity of built-in types](https://docs.python.org/3/builtins/time-complexity.html)
- [Python documentation: `__hash__`](https://docs.python.org/3/reference/datamodel.html#object.__hash__)
- [Python documentation: collections](https://docs.python.org/3/library/collections.html)
- [Go blog: Go maps in action](https://go.dev/blog/maps)
- [Go blog: Go slices, usage and internals](https://go.dev/blog/slices-intro)
- [oCERT advisory 2011-003](http://ocert.org/advisories/ocert-2011-003.html)
