---
title: "Heaps and priority queues: always knowing what comes next"
date: 2026-12-29
tags: algorithms, coding, heaps, priority-queue, interview
---

You have a billion log lines and want the ten slowest requests. Sorting all of them works, but needs memory or disk for every line. A scheduler has a similar problem: jobs keep arriving, and it must always know which one is due next.

The short answer is a heap, a structure that keeps the smallest item ready at the top and does very little work to keep it there. It does not sort everything, which is exactly why it is cheap.

## Why it matters

"Top K", "K-th largest", "merge K sorted" and "running median" are standard coding questions. In operations, priority queues sit inside schedulers, timers and retry queues, so interviewers may ask you to connect the two.

This builds on [complexity analysis](Complexity-Analysis-and-the-Coding-Interview-Approach.md) and [binary trees](Trees-and-Binary-Search-Trees.md).

## The pieces involved

A **priority queue** is the behaviour: add items, and take out the most urgent first. A **binary heap** is the usual way to build it.

A binary heap follows two rules:

1. **Shape:** every level is full, except possibly the last, which fills from the left.
2. **Order:** in a min-heap, each parent is no larger than its children.

```mermaid
flowchart TD
    A["1"] --> B["3"]
    A --> C["2"]
    B --> D["7"]
    B --> E["4"]
    C --> F["9"]
    C --> G["5"]
```

Because the shape has no gaps, the tree is stored in a plain list, with no pointers:

```text
index  0  1  2  3  4  5  6
value  1  3  2  7  4  9  5
```

For the item at index `i`, the parent is at `(i - 1) // 2` and the children are at `2i + 1` and `2i + 2`.

### What the order does and does not promise

The smallest item is at index 0. The second smallest is one of its two children. Nothing else is arranged: a heap is **not** a sorted list, and finding an arbitrary value means checking every item.

### Sifting

- **Push:** put the item at the end, then swap it upward while it is smaller than its parent.
- **Pop:** remove the top, move the last item there, then swap it downward with its smaller child.

Both follow one path of the tree, whose height is about `log n`.

| Operation | Time |
|---|---|
| Look at the top | `O(1)` |
| Push | `O(log n)` |
| Pop | `O(log n)` |
| Build from n items | `O(n)` |
| Find or remove an arbitrary item | `O(n)` |
| Pop all n items | `O(n log n)` |

### Why building is linear

Building sifts items down, starting from the last parent. Half the items are leaves and do nothing, a quarter can move at most one level, an eighth two levels, and so on. The total stays proportional to `n`. Pushing one item at a time can cost `O(n log n)` instead.

## Recognising the pattern

| The problem says | Heap to use |
|---|---|
| K largest | A **min**-heap holding the best K so far |
| K smallest | A max-heap holding the best K so far |
| K-th largest in a stream | A min-heap of size K; the answer is the top |
| Merge K sorted inputs | One entry per input |
| Running median | A max-heap and a min-heap |
| Next event, deadline or job | A min-heap keyed by time |
| Shortest path with weights | A min-heap keyed by distance |
| Fewest rooms or workers for intervals | A min-heap of end times |

The first row surprises people. To keep the ten largest, you need to know which of the ten to throw away, and that is the **smallest** of them.

The signal in general: you repeatedly need the best item from a collection that keeps changing.

## Python's heapq

`heapq` turns an ordinary list into a min-heap.

```python
import heapq

items = [9, 4, 7, 1]
heapq.heapify(items)                   # in place, linear time
heapq.heappush(items, 3)
smallest = items[0]                    # look without removing
popped = heapq.heappop(items)          # remove the smallest
replaced = heapq.heapreplace(items, 8) # pop, then push
bounced = heapq.heappushpop(items, 0)  # push, then pop
```

`heappushpop` with a value smaller than the top simply hands it back. `heapreplace` requires a non-empty heap and can return something larger than the value you added.

Also useful: `heapq.nlargest`, `heapq.nsmallest` and `heapq.merge`.

For a max-heap, the portable method is to store negated numbers. Python 3.14 added functions such as `heapq.heappush_max` and `heapq.heappop_max`, but an interview environment may run an older version.

### Tuples and ties

Heap items are often `(priority, value)`. When priorities are equal, Python compares the values, which fails for objects that cannot be ordered. Add a counter between them:

```python
heapq.heappush(heap, (priority, next(counter), job))
```

The counter also keeps equal priorities in arrival order.

## Templates

### Keep the K largest

```python
import heapq

def k_largest(values, k):
    heap = []
    for value in values:
        if len(heap) < k:
            heapq.heappush(heap, value)
        elif heap and value > heap[0]:
            heapq.heapreplace(heap, value)
    return sorted(heap, reverse=True)
```

It takes `O(n log k)` time and `O(k)` space, and works on a stream that is too large to hold.

### A priority queue with changing priorities

A heap cannot find an item cheaply. The usual answer is **lazy deletion**: mark the old entry dead, push a new one and skip dead entries when they reach the top.

```python
import heapq
from itertools import count

class PriorityQueue:
    def __init__(self):
        self.heap = []
        self.entries = {}
        self.order = count()

    def add(self, task, priority):
        """Add a task, or change the priority of an existing one."""
        self.remove(task)
        entry = [priority, next(self.order), task, True]
        self.entries[task] = entry
        heapq.heappush(self.heap, entry)

    def remove(self, task):
        entry = self.entries.pop(task, None)
        if entry:
            entry[3] = False

    def pop(self):
        while self.heap:
            _, _, task, live = heapq.heappop(self.heap)
            if live:
                del self.entries[task]
                return task
        raise KeyError("pop from an empty priority queue")
```

Dead entries use memory. If there may be many, rebuild the heap from the live ones once they outnumber them.

### Building a heap yourself

Some interviewers ask for this.

```python
class MinHeap:
    def __init__(self, items=()):
        self.data = list(items)
        for i in reversed(range(len(self.data) // 2)):
            self._sift_down(i)

    def __len__(self):
        return len(self.data)

    def push(self, value):
        self.data.append(value)
        self._sift_up(len(self.data) - 1)

    def pop(self):
        data = self.data
        top = data[0]
        last = data.pop()
        if data:
            data[0] = last
            self._sift_down(0)
        return top

    def _sift_up(self, i):
        data = self.data
        while i > 0:
            parent = (i - 1) // 2
            if data[i] >= data[parent]:
                return
            data[i], data[parent] = data[parent], data[i]
            i = parent

    def _sift_down(self, i):
        data, n = self.data, len(self.data)
        while True:
            child = 2 * i + 1
            if child >= n:
                return
            if child + 1 < n and data[child + 1] < data[child]:
                child += 1
            if data[i] <= data[child]:
                return
            data[i], data[child] = data[child], data[i]
            i = child
```

`pop` on an empty heap raises `IndexError`.

### Go

Go's `container/heap` asks you to implement a small interface.

```go
package main

import (
	"container/heap"
	"fmt"
)

type IntHeap []int

func (h IntHeap) Len() int           { return len(h) }
func (h IntHeap) Less(i, j int) bool { return h[i] < h[j] }
func (h IntHeap) Swap(i, j int)      { h[i], h[j] = h[j], h[i] }
func (h *IntHeap) Push(x any)        { *h = append(*h, x.(int)) }
func (h *IntHeap) Pop() any {
	old := *h
	n := len(old)
	x := old[n-1]
	*h = old[:n-1]
	return x
}

func kLargest(values []int, k int) []int {
	h := &IntHeap{}
	for _, v := range values {
		if h.Len() < k {
			heap.Push(h, v)
		} else if h.Len() > 0 && v > (*h)[0] {
			(*h)[0] = v
			heap.Fix(h, 0)
		}
	}
	return *h
}

func main() {
	fmt.Println(kLargest([]int{5, 1, 9, 3, 7, 8}, 3))
}
```

It prints `[7 8 9]`. That is heap order, which is not guaranteed to be sorted in general. Call `heap.Push` and `heap.Pop`, not the methods on your type, which only add and remove at the end. `heap.Fix` restores order after an item changes.

## Worked problems

State your approach and its cost before writing code.

### 1. K-th largest element (medium)

```python
import heapq

def kth_largest(values, k):
    if not 1 <= k <= len(values):
        raise ValueError("k is out of range")
    heap = values[:k]
    heapq.heapify(heap)
    for value in values[k:]:
        if value > heap[0]:
            heapq.heapreplace(heap, value)
    return heap[0]
```

`O(n log k)` time, `O(k)` space. Duplicates count separately. Mention quickselect: `O(n)` on average, `O(n²)` in the worst case, and it needs all the data in memory.

### 2. K most frequent words (medium)

More frequent first, then alphabetical.

```python
import heapq
from collections import Counter

def top_k_words(words, k):
    counts = Counter(words)
    return heapq.nsmallest(k, counts, key=lambda word: (-counts[word], word))
```

Negating the count lets one ascending key express both rules. With `n` words and `m` distinct ones, counting is `O(n)` and selection `O(m log k)`.

### 3. Merge K sorted lists (hard)

The next item of the result is always at the front of one of the lists, so keep one front item per list.

```python
import heapq

def merge_sorted(lists):
    heap = [(items[0], i, 0) for i, items in enumerate(lists) if items]
    heapq.heapify(heap)
    merged = []
    while heap:
        value, i, j = heapq.heappop(heap)
        merged.append(value)
        if j + 1 < len(lists[i]):
            heapq.heappush(heap, (lists[i][j + 1], i, j + 1))
    return merged
```

For `N` items across `k` lists, `O(N log k)` time and `O(k)` extra space. This is also how large files are sorted: sort pieces that fit in memory, then merge them.

### 4. Fewest meeting rooms (medium)

A meeting that starts when another ends can reuse the room.

```python
import heapq

def rooms_needed(meetings):
    ends = []
    for start, end in sorted(meetings):
        if ends and ends[0] <= start:
            heapq.heapreplace(ends, end)
        else:
            heapq.heappush(ends, end)
    return len(ends)
```

Sort by start time. The heap holds when each room becomes free, and only the earliest one needs checking. `O(n log n)` time. The same code answers "how many workers do these jobs need?"

### 5. Median of a stream (hard)

Keep the smaller half in a max-heap and the larger half in a min-heap. The median is at the tops.

```python
import heapq

class RunningMedian:
    def __init__(self):
        self.low = []   # smaller half, stored negated
        self.high = []  # larger half

    def add(self, value):
        heapq.heappush(self.low, -value)
        heapq.heappush(self.high, -heapq.heappop(self.low))
        if len(self.high) > len(self.low):
            heapq.heappush(self.low, -heapq.heappop(self.high))

    def median(self):
        if not self.low:
            raise ValueError("no values")
        if len(self.low) > len(self.high):
            return -self.low[0]
        return (self.high[0] - self.low[0]) / 2
```

Two invariants: nothing in `low` exceeds anything in `high`, and `low` holds the same number of items or one more. Passing each new value through both heaps keeps them. Adding is `O(log n)` and reading is `O(1)`, but memory grows with the stream.

## Choosing an alternative

| Need | Better choice |
|---|---|
| Everything in order, once | Sort |
| One K-th value, all in memory | Quickselect |
| Only the single minimum, once | `min` |
| Small integer priorities | An array of queues, one per priority |
| Find, delete and iterate in order | A balanced search tree or sorted structure |
| First in, first out | A deque |

## Common mistakes

### Using a max-heap of everything

It is correct but stores all n items. A min-heap of size K is enough for the K largest.

### Treating the list as sorted

`heap[1]` is not necessarily the second smallest; `heap[2]` may be smaller.

### Forgetting to negate back

In a max-heap built by negation, negate on the way in and on the way out.

### Changing an item inside the heap

The order is not rechecked. Use lazy deletion, or `heap.Fix` in Go.

### Calling list methods on a heap

`append`, `remove` or `pop(0)` can break the order.

### Merging per-shard top K by count

The top K of the totals cannot always be built from each shard's top K, as the lab shows.

## Hands-on lab

Goal: see the memory saving, the build cost and a distributed trap. You need Python 3.

```bash
LAB=$(mktemp -d)
cd "$LAB"
```

### Step 1: ten slowest requests

```bash
cat > topk.py <<'EOF'
import heapq
import random
import tracemalloc

def latencies(n):
    rng = random.Random(1)
    for i in range(n):
        yield int(rng.expovariate(1 / 50)) + 1, f"req-{i}"

def with_sort(n):
    return sorted(latencies(n), reverse=True)[:10]

def with_heap(n):
    return heapq.nlargest(10, latencies(n))

for n in (100_000, 1_000_000):
    assert with_sort(n) == with_heap(n)
    for name, function in (("sort", with_sort), ("heap", with_heap)):
        tracemalloc.start()
        result = function(n)
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        print(f"{name} n={n}: peak {peak / 1e6:.3f} MB, slowest {result[0][0]} ms")
EOF
python3 topk.py
```

Expected: the same answer both ways. Sorting memory grows about tenfold with the input, while the heap's stays nearly flat.

### Step 2: building against pushing

```bash
cat > build.py <<'EOF'
import heapq

class Counted:
    compares = 0

    def __init__(self, value):
        self.value = value

    def __lt__(self, other):
        Counted.compares += 1
        return self.value < other.value

for n in (10_000, 100_000):
    values = range(n, 0, -1)

    items = [Counted(v) for v in values]
    Counted.compares = 0
    heapq.heapify(items)
    built = Counted.compares

    heap = []
    Counted.compares = 0
    for v in values:
        heapq.heappush(heap, Counted(v))

    print(f"n={n}: heapify {built}, pushes {Counted.compares}")
EOF
python3 build.py
```

The values arrive in descending order, the worst case for pushing. One run printed:

```text
n=10000: heapify 14990, pushes 113631
n=100000: heapify 149988, pushes 1468946
```

`heapify` needs about 1.5 comparisons per item at both sizes. Pushing needs about 11, then 15.

### Step 3: the distributed trap

```bash
cat > shards.py <<'EOF'
import heapq
from collections import Counter

shards = [
    Counter({"a": 100, "b": 90, "x": 80}),
    Counter({"c": 100, "d": 90, "x": 80}),
    Counter({"e": 100, "f": 90, "x": 80}),
]

def top(counts, k):
    return heapq.nlargest(k, counts.items(), key=lambda item: item[1])

true_totals = sum(shards, Counter())
from_local_tops = Counter()
for shard in shards:
    from_local_tops.update(dict(top(shard, 2)))

print("true top:", top(true_totals, 1))
print("from each shard's top 2:", top(from_local_tops, 1))
EOF
python3 shards.py
```

Expected: the true leader is `x` with 240, but `x` is in no shard's top two, so the merged answer is wrong.

### Break it

- In step 1, change the latencies to increase steadily. Which method does more work now?
- In step 3, raise the local K until the answer is right. Can you choose a K that is always safe without seeing the data?
- Add a third version to `topk.py` that heapifies every item and pops ten. Compare its memory.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Where heaps run in real systems

- Python's `asyncio` event loop keeps scheduled timers in a `heapq` heap. Cancelled timers are removed lazily and cleaned up when there are many.
- The Go runtime stores timers in heaps where each node has four children rather than two, which makes the tree shallower.
- Kubernetes' client-go delaying work queue uses `container/heap` to order items by when they are ready, which matters for retries with backoff.

Not every scheduler uses one. The Linux fair scheduler uses a balanced tree instead, as described in [CPU scheduling](../../Linux/Scheduling.md).

## Troubleshooting

| Symptom | Likely cause | What to do |
|---|---|---|
| `TypeError` comparing two objects | Equal priorities | Add a counter to the tuple |
| Smallest returned instead of largest | Min-heap by default | Negate, or keep a min-heap of size K |
| Wrong order after an update | Item changed in place | Lazy deletion |
| Memory keeps growing | Dead entries or an unbounded heap | Rebuild, cap the size or expire |
| `IndexError` | Popping or peeking when empty | Check first |
| Too slow with a large K | Heap nearly as big as the data | Sort instead |

## At scale

- **Distributed top K by value:** if each record lives on one shard and you rank records, taking each shard's top K and merging is correct.
- **Distributed top K by total:** if a key's count is spread across shards, send all counts for a key to the same place first, or use an approximate method such as a count-min sketch with a heap of candidates.
- **Percentiles:** an exact running median keeps every value. Monitoring systems usually use histograms or sketches that need bounded memory.
- **Sorting huge files:** sort chunks, then merge them with a heap.
- **Durable job queues:** an in-memory heap is lost on restart, so persist the jobs and rebuild it.
- **Fairness:** a pure priority queue can starve low priority work. Raise priority with age, or reserve capacity.

## Practice list and interview questions

### Practice problems

Solve each in 25 minutes, saying your reasoning aloud.

1. Kth Largest Element in a Stream (easy)
2. Last Stone Weight (easy)
3. K Closest Points to Origin (medium)
4. Top K Frequent Elements (medium)
5. Task Scheduler (medium)
6. Kth Smallest Element in a Sorted Matrix (medium)
7. Find Median from Data Stream (hard)
8. Smallest Range Covering Elements from K Lists (hard)

### Interview questions

#### Basic

1. How is a binary heap stored in an array?
2. Is a heap sorted?
3. Why use a min-heap to find the K largest?

#### Intermediate

4. Why is building a heap `O(n)`?
5. How would you change the priority of an item?
6. Heap or sort: when does each win?

#### Senior and staff

7. How would you find the top 10 URLs across 100 servers?
8. How would you run a million delayed jobs?

#### Live problem

9. "Design a queue that returns the highest priority job, oldest first, and allows cancel."

## Answer outlines

### 1. Array layout

The shape has no gaps, so positions give the links: parent `(i - 1) // 2`, children `2i + 1` and `2i + 2`.

### 2. Sorted

No. Only parent and child are ordered. Getting sorted output means popping everything.

### 3. K largest

The top is the weakest of the current best K, so one comparison decides whether a new value belongs.

### 4. Linear build

Most nodes are near the bottom and can only sift a short way. The sum converges to a multiple of `n`.

### 5. Changing priority

Lazy deletion with a map to the live entry, or a heap that tracks each item's index and repairs from there.

### 6. Heap or sort

Sorting is simple when all data fits and you need it all ordered. A heap wins for small K, streams and data that keeps changing.

### 7. Top URLs

Ask whether exact answers and fresh results are needed. Partition counts by URL so each total lives in one place, find each partition's top 10 and merge those. If approximate is fine, use sketches.

### 8. Delayed jobs

Persist jobs with their run time, index by time, keep only the near future in an in-memory heap, lease jobs to workers, make handlers idempotent and partition for throughput. Mention timer wheels as an alternative for very many short timers.

### 9. Job queue

A min-heap of `(-priority, sequence, job)`, a map from job to its entry and lazy deletion for cancel. State the costs: push and pop `O(log n)` amortised, cancel `O(1)`. Then discuss thread safety.

## Quick recall

- A heap keeps the top ready, not everything sorted.
- Parent `(i - 1) // 2`, children `2i + 1`, `2i + 2`.
- Push and pop `O(log n)`; build `O(n)`.
- K largest needs a min-heap of size K.
- Break ties with a counter.
- Update by lazy deletion.
- Median needs two heaps.

Review these after 1, 3, 7, 21 and 60 days:

1. Write `_sift_down` from memory.
2. What does `heapreplace` do that `heappushpop` does not?
3. Which heap finds the K smallest?
4. State the two invariants of the running median.
5. Why can merging local top K counts be wrong?
6. What is the cost of merging K sorted lists?

## Wrapping up and further reading

When a problem keeps asking for the next best item, think of a heap, then ask how large it needs to be. Write the two heap median and the K largest template from memory, and run step 3 of the lab so that you remember the distributed trap.

Further reading:

- [Python heapq documentation](https://docs.python.org/3/library/heapq.html)
- [Go container/heap documentation](https://pkg.go.dev/container/heap)
- [Go runtime timer source](https://github.com/golang/go/blob/master/src/runtime/time.go)
- [Kubernetes client-go delaying queue source](https://github.com/kubernetes/client-go/blob/master/util/workqueue/delaying_queue.go)
- [CPython asyncio event loop source](https://github.com/python/cpython/blob/main/Lib/asyncio/base_events.py)
