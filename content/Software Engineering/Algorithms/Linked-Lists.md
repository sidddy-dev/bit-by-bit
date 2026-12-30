---
title: "Linked lists: moving pointers without losing the list"
date: 2026-12-29
tags: algorithms, coding, linked list, two pointers, lru cache, python, go, interview
---

You are given a chain where each item knows only the next one. You cannot jump to the middle, and you cannot go back. Now reverse it, using no extra memory. It is about ten lines of code, so why do so many candidates get it wrong?

The short answer is that changing one pointer can cut you off from the rest of the list. The skill is to save what you need before you change anything, and to move your pointers in a fixed order.

## Why it matters

Linked list questions test whether you can manage references carefully and handle edge cases, which is why they appear so often. The same structure sits inside real systems: least recently used caches, operating system queues, memory allocators and hash table buckets.

This builds on [two pointers](Two-Pointers.md) and [arrays and hashing](Arrays-Strings-and-Hashing.md).

## The pieces involved

A linked list is made of nodes. Each holds a value and a reference to the next node. The first is the head, and the last points to nothing.

```mermaid
flowchart LR
    H["head"] --> A["3"] --> B["7"] --> C["9"] --> N["None"]
```

A doubly linked list also points backwards, which lets you remove a node without searching for the one before it.

An array is like numbered seats in a row: you can go straight to seat 40. A linked list is like a treasure hunt, where each clue tells you only where the next one is.

| Operation | Array | Linked list |
|---|---|---|
| Read the item at position `i` | `O(1)` | `O(n)` |
| Search for a value | `O(n)` | `O(n)` |
| Insert or remove at the front | `O(n)` | `O(1)` |
| Insert or remove next to a node you hold | `O(n)` | `O(1)` singly after it, doubly on either side |
| Memory | Compact and contiguous | Extra pointer per node, scattered |

The last row matters more than the table suggests. Processors read memory in blocks, so walking a compact array is usually much faster than chasing pointers, even when both are `O(n)`.

## Recognising the pattern

| The question says | Think of |
|---|---|
| Reverse all or part | Three pointers: previous, current, following |
| Middle, or cycle | Slow and fast pointers |
| Something from the end | Two pointers a fixed gap apart |
| Head might change | A dummy node in front |
| Merge or reorder | Build a new chain from existing nodes |
| Constant time get and evict | Hash map with a doubly linked list |

```mermaid
flowchart TD
    Q["Linked list question"] --> H{"Could the head change?"}
    H -->|Yes| D["Add a dummy node"]
    H -->|No| P["Walk from the head"]
    D --> W{"Need the middle, a cycle or a position from the end?"}
    P --> W
    W -->|Yes| SF["Two pointers at different speeds or a gap"]
    W -->|No| R["Save the next node, then relink"]
```

## Reusable templates

### The node, and helpers for testing

```python
class Node:
    def __init__(self, value, next=None):
        self.value = value
        self.next = next

def build(values):
    head = None
    for value in reversed(values):
        head = Node(value, head)
    return head

def to_list(head):
    values = []
    while head:
        values.append(head.value)
        head = head.next
    return values
```

Offer helpers like these in an interview. They make it easy to test your answer.

### Reverse

```python
def reverse(head):
    previous = None
    while head:
        following = head.next  # save it before the link is changed
        head.next = previous
        previous = head
        head = following
    return previous
```

```mermaid
flowchart LR
    S["Save the next node"] --> P["Point current back"]
    P --> A["Move previous forward"]
    A --> C["Move current forward"]
    C --> S
```

In Go:

```go
type Node struct {
	Value int
	Next  *Node
}

func reverse(head *Node) *Node {
	var previous *Node
	for head != nil {
		following := head.Next
		head.Next = previous
		previous, head = head, following
	}
	return previous
}
```

Trace `3, 7, 9`:

| Step | previous | current | List still to do |
|---|---|---|---|
| Start | None | 3 | 3, 7, 9 |
| 1 | 3 | 7 | 7, 9 |
| 2 | 7, 3 | 9 | 9 |
| 3 | 9, 7, 3 | None | empty |

### Slow and fast: the middle

```python
def middle(head):
    slow = fast = head
    while fast and fast.next:
        slow, fast = slow.next, fast.next.next
    return slow
```

When the fast pointer reaches the end, the slow one is half way. With an even number of nodes this returns the second of the two middle ones. Ask which is wanted.

### A gap: remove the nth from the end

```python
def remove_from_end(head, n):
    dummy = Node(None, head)
    lead = trail = dummy
    for _ in range(n):
        lead = lead.next
    while lead.next:
        lead, trail = lead.next, trail.next
    trail.next = trail.next.next
    return dummy.next
```

The dummy node means removing the first node needs no special case. This assumes `n` is between 1 and the length.

## Worked problems

### 1. Reverse a list (easy)

Use `reverse` above. Cost: `O(n)` time, `O(1)` space. Edge cases: an empty list and a single node.

A recursive version is short, but uses `O(n)` call stack and fails on long lists in Python.

### 2. Merge two sorted lists (easy)

Take the smaller head each time and attach it to the result.

```python
def merge(a, b):
    dummy = tail = Node(None)
    while a and b:
        if a.value <= b.value:
            tail.next, a = a, a.next
        else:
            tail.next, b = b, b.next
        tail = tail.next
    tail.next = a or b
    return dummy.next
```

Cost: `O(n + m)` time, `O(1)` space, since the nodes are reused. Edge cases: one or both lists empty, and equal values. Using `<=` keeps the items from `a` first.

### 3. Where does the cycle start? (medium)

A list has a cycle if some node's `next` points back to an earlier one. Walking it never ends.

```python
def cycle_start(head):
    slow = fast = head
    while fast and fast.next:
        slow, fast = slow.next, fast.next.next
        if slow is fast:
            slow = head
            while slow is not fast:
                slow, fast = slow.next, fast.next
            return slow
    return None
```

This is Floyd's method. Why does the second loop work? Say the head is `a` steps from the cycle start, the pointers meet `b` steps into the cycle and the cycle has length `c`. Slow has moved `a + b`, fast twice that, and the difference must be whole laps. So `a + b` is a multiple of `c`. That means walking `a` steps from the meeting point also lands on the cycle start.

```mermaid
flowchart LR
    H["head"] --> A["1"] --> B["2: cycle start"] --> C["3"] --> D["4"] --> E["5"]
    E --> B
```

Cost: `O(n)` time, `O(1)` space. A set of visited nodes is simpler and uses `O(n)` space; say both. Compare with `is`, not `==`: two different nodes can hold the same value.

In Go:

```go
func hasCycle(head *Node) bool {
	slow, fast := head, head
	for fast != nil && fast.Next != nil {
		slow, fast = slow.Next, fast.Next.Next
		if slow == fast {
			return true
		}
	}
	return false
}
```

### 4. A least recently used cache (medium)

Support `get` and `put` in `O(1)`, discarding the least recently used item when full. A hash map finds a node. A doubly linked list keeps the order of use.

```python
class Item:
    def __init__(self, key, value):
        self.key, self.value = key, value
        self.previous = self.next = None

class LRUCache:
    def __init__(self, capacity):
        self.capacity = capacity
        self.items = {}
        self.head, self.tail = Item(None, None), Item(None, None)  # sentinels
        self.head.next, self.tail.previous = self.tail, self.head

    def _unlink(self, item):
        item.previous.next, item.next.previous = item.next, item.previous

    def _push_front(self, item):
        item.previous, item.next = self.head, self.head.next
        self.head.next.previous = item
        self.head.next = item

    def get(self, key):
        item = self.items.get(key)
        if item is None:
            return None
        self._unlink(item)
        self._push_front(item)
        return item.value

    def put(self, key, value):
        if key in self.items:
            self._unlink(self.items[key])
        elif len(self.items) == self.capacity:
            oldest = self.tail.previous
            self._unlink(oldest)
            del self.items[oldest.key]
        item = Item(key, value)
        self.items[key] = item
        self._push_front(item)
```

```mermaid
flowchart LR
    M["Hash map: key to node"] --> L["head, newest, ... , oldest, tail"]
    L --> E["Evict the node before the tail"]
```

The two sentinel nodes mean the list is never empty, so no pointer is ever missing. The node stores its key so that eviction can delete it from the map. Cost: `O(1)` per operation and `O(capacity)` space. This assumes a capacity of at least 1.

In real Python, `collections.OrderedDict` does this for you. Say so, then build it if asked.

### 5. Reverse in groups of k (hard)

Reverse each full group of `k` nodes and leave any remainder as it is.

```python
def reverse_in_groups(head, k):
    dummy = Node(None, head)
    before = dummy
    while True:
        end = before
        for _ in range(k):
            end = end.next
            if end is None:
                return dummy.next
        first, after = before.next, end.next
        previous, current = after, first
        while current is not after:
            following = current.next
            current.next = previous
            previous, current = current, following
        before.next = end
        before = first
```

For `1 2 3 4 5` with `k = 2` the result is `2 1 4 3 5`. First check that `k` nodes remain, then reverse them so the group already points at what follows, then connect the part before. Cost: `O(n)` time, `O(1)` space. Edge cases: `k` of 1, a length that is an exact multiple and `k` longer than the list.

## Common mistakes

### Losing the rest of the list

Wrong: `current.next = previous` before saving `current.next`. Right: save it first.

### Missing the small cases

Test an empty list, one node and two nodes before saying you are done. Most bugs live there.

### Special code for the head

Wrong: several branches for "if it is the first node". Right: add a dummy node and return `dummy.next`.

### Checking `fast.next` without `fast`

Wrong: `while fast.next and fast.next.next` crashes on an empty list. Right: `while fast and fast.next`.

### Comparing values instead of nodes

For cycles and intersections you need the same node, so use `is` in Python.

### Leaving a cycle behind

When reordering, make sure the new last node points to `None`.

## Hands-on lab

Goal: find a pointer bug with random testing, then see why memory layout matters.

You need Python 3. Nothing is installed or changed.

### Break it

This cache passes the obvious test. Save it as `bug_hunt.py`:

```python
import random
from collections import OrderedDict

class Item:
    def __init__(self, key, value):
        self.key, self.value = key, value
        self.previous = self.next = None

class BuggyCache:
    def __init__(self, capacity):
        self.capacity = capacity
        self.items = {}
        self.head, self.tail = Item(None, None), Item(None, None)
        self.head.next, self.tail.previous = self.tail, self.head

    def _unlink(self, item):
        item.previous.next, item.next.previous = item.next, item.previous

    def _push_front(self, item):
        item.previous, item.next = self.head, self.head.next
        self.head.next.previous = item
        self.head.next = item

    def get(self, key):
        item = self.items.get(key)
        if item is None:
            return None
        self._unlink(item)
        self._push_front(item)
        return item.value

    def put(self, key, value):
        if key not in self.items and len(self.items) == self.capacity:
            oldest = self.tail.previous
            self._unlink(oldest)
            del self.items[oldest.key]
        item = Item(key, value)
        self.items[key] = item
        self._push_front(item)

class Model:  # slow to reason about, but obviously right
    def __init__(self, capacity):
        self.capacity, self.items = capacity, OrderedDict()

    def get(self, key):
        if key not in self.items:
            return None
        self.items.move_to_end(key)
        return self.items[key]

    def put(self, key, value):
        self.items[key] = value
        self.items.move_to_end(key)
        if len(self.items) > self.capacity:
            self.items.popitem(last=False)

def run(operations):
    cache, model = BuggyCache(2), Model(2)
    for step, (name, *args) in enumerate(operations):
        try:
            got, want = getattr(cache, name)(*args), getattr(model, name)(*args)
        except KeyError as error:
            return f"step {step}: KeyError {error}"
        if got != want:
            return f"step {step}: got {got}, want {want}"

print("obvious test:", run([("put", 1, 1), ("put", 2, 2), ("get", 1), ("put", 3, 3), ("get", 2)]))

random.seed(1)
for trial in range(1_000):
    ops = [("put", random.randint(1, 3), random.randint(1, 9)) if random.random() < 0.6
           else ("get", random.randint(1, 3)) for _ in range(6)]
    if failure := run(ops):
        print("trial", trial, failure)
        print(ops)
        break
```

Run `python3 bug_hunt.py`. The first line prints `None`, meaning no difference was found. Draw the list after each operation of the failing case, find what is left in it that should not be and fix `put`.

### Measure it

Save as `walk_speed.py`:

```python
import time

class Node:
    def __init__(self, value, next=None):
        self.value, self.next = value, next

values = list(range(1_000_000))
head = None
for value in reversed(values):
    head = Node(value, head)

start = time.perf_counter()
total = 0
for value in values:
    total += value
print(f"list        {time.perf_counter() - start:.3f}s")

start = time.perf_counter()
total, node = 0, head
while node:
    total += node.value
    node = node.next
print(f"linked list {time.perf_counter() - start:.3f}s")
```

Both loops are `O(n)`. Predict the difference, then run it. Expect the linked list to be slower, though in Python often not by much: these nodes were created one after another, and both loops carry the interpreter's overhead. In languages with compact arrays the gap is usually larger.

### Cleanup

Delete the two files.

## A documented failure: Java's HashMap and the endless loop

This is an analysis of a known race, written by Paul Tyma in 2009. It is not a postmortem of one outage.

Background: a Java `HashMap` keeps a linked list in each bucket. When it grew, older versions moved the nodes one at a time to the front of the new lists, which reversed their order. `HashMap` is documented as not safe for several threads at once, yet people used it as a shared cache, expecting at worst a lost entry.

What goes wrong: two threads start resizing together. One saves "this node and its next", then pauses. The other completes the resize, reversing those links. When the first resumes, it works from the old picture and links the nodes into a circle.

```mermaid
sequenceDiagram
    participant A as Thread 1
    participant M as Bucket list
    participant B as Thread 2
    A->>M: remember node X and its next Y
    Note over A: paused
    B->>M: resize: now Y points to X
    A->>M: continue with old references
    Note over M: X and Y point at each other
```

Effect: any later lookup that walks that bucket can loop for ever, keeping a processor busy without raising an error.

Lessons:

- A data race does not only lose data. In a pointer structure it can change control flow.
- Use a structure built for concurrency, such as `ConcurrentHashMap`, or a lock.
- Java 8 changed the resize to keep node order, but `HashMap` is still not safe to share.
- Cycle detection is the problem you practised above.

Sources: [Paul Tyma: A beautiful race condition](https://mailinator.blogspot.com/2009/06/beautiful-race-condition.html) and the [Java HashMap documentation](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/util/HashMap.html).

## Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| `NoneType` has no attribute `next` | Missing end check | Loop condition |
| Result loses nodes | Link changed before saving next | Order of assignments |
| Loop never ends | Cycle created | Last node points to None |
| First node handled wrongly | No dummy node | Head changes |
| Off by one from the end | Gap too small or large | A two node example |
| Cache grows or evicts the wrong key | Old node left linked | Unlink before reinserting |

## At scale

### When linked lists are the right choice

They suit cases where you already hold a reference to a node and need to move or remove it in constant time, such as eviction order in a cache. For plain storage and scanning, arrays usually win because of memory locality.

### Sharing across threads

Every LRU read changes the list, so a single lock becomes a bottleneck. Common answers are to split the cache into shards, each with its own lock, or to use an approximate policy that updates less often, such as sampling a few entries and evicting the oldest.

### Trade-offs

| Choice | You gain | You pay |
|---|---|---|
| Exact LRU | Predictable eviction | A write on every read |
| Approximate LRU | Less contention and memory | Sometimes evicts a useful item |
| Sharded locks | More throughput | Limits are per shard |

A large one-off scan can push all useful items out of an LRU cache. Policies that also count how often an item is used resist this better.

## Practice list and interview questions

### Practice problems

| Problem | Level | Idea |
|---|---|---|
| Reverse Linked List | Easy | Three pointers |
| Merge Two Sorted Lists | Easy | Dummy node |
| Linked List Cycle | Easy | Slow and fast |
| Middle of the Linked List | Easy | Slow and fast |
| Remove Nth Node From End of List | Medium | Gap |
| Add Two Numbers | Medium | Carry while walking |
| Reorder List | Medium | Middle, reverse, merge |
| Copy List with Random Pointer | Medium | Map or interleaving |
| LRU Cache | Medium | Map and doubly linked list |
| Merge k Sorted Lists | Hard | Heap or divide and conquer |
| Reverse Nodes in k-Group | Hard | Count, reverse, connect |

### Interview questions

#### Basic

1. When would you choose a linked list over an array?
   - Follow-up: why is scanning an array often faster?
2. Reverse a linked list.
   - Follow-up: do it recursively, and say what it costs.

#### Intermediate

3. Detect a cycle without extra memory.
   - Follow-up: find where it starts, and justify it.
4. Remove the nth node from the end in one pass.
5. Design an LRU cache.
   - Follow-up: why a doubly linked list?

#### Senior and staff

6. Make your LRU cache safe for many threads.
   - Follow-up: where is the contention?
7. A nightly batch job empties your cache of useful data. Why, and what do you change?

#### Live problem

8. "A service's threads are stuck at full CPU inside a map lookup. What do you suspect?"

## Answer outlines

### 1. List or array

A list when you insert or remove next to nodes you already hold. Arrays for indexing and scanning, because their memory is contiguous.

### 2. Reverse

Save next, relink, advance. `O(n)` time and `O(1)` space. Recursion uses `O(n)` stack and can overflow.

### 3. Cycle

Slow and fast pointers meet if there is a cycle. Restart one at the head, move both one step, and they meet at the start, because the distance travelled before meeting is a multiple of the cycle length.

### 4. Nth from the end

Keep a gap of `n` between two pointers, starting from a dummy node.

### 5. LRU cache

Map from key to node, doubly linked list by recency, sentinels at both ends. Doubly linked so that a node can be removed without searching for its predecessor.

### 6. Thread safety

One lock is correct but contended, since reads reorder the list. Shard by key, or record accesses cheaply and update order in batches, or use an approximate policy.

### 7. Batch job

The scan touches many items once, which makes them the most recent and evicts the popular ones. Bypass the cache for the batch, give it a separate one or use a policy that considers frequency.

### 8. Stuck in a lookup

Take several thread dumps. If threads stay in the same bucket walk, suspect an unsynchronised map corrupted by concurrent writes. Restart to recover, then use a concurrent map and review other shared state.

## Quick recall

- Save the next node before changing a link.
- Dummy node when the head can change.
- Slow and fast for middle and cycles.
- A gap for positions from the end.
- LRU is a hash map plus a doubly linked list.
- Arrays usually beat lists for scanning.

Review these after 1, 3, 7, 21 and 60 days:

1. Write the reversal loop from memory.
2. Why does Floyd's second phase find the start?
3. What does a sentinel node save you?
4. Why does an LRU node store its key?
5. What is the cost of reading item `i` in a list?
6. How can a scan hurt an LRU cache?
7. Why can a data race create an infinite loop?

## Wrapping up and further reading

Draw three boxes and move the arrows by hand before you write code. Then test with nothing, one node and two. If you can write reversal and explain the cycle proof calmly, most linked list questions become variations on them.

Further reading:

- [Python documentation: collections.OrderedDict](https://docs.python.org/3/library/collections.html#collections.OrderedDict)
- [Go documentation: container/list](https://pkg.go.dev/container/list)
- [Java HashMap documentation](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/util/HashMap.html)
- [Paul Tyma: A beautiful race condition](https://mailinator.blogspot.com/2009/06/beautiful-race-condition.html)
