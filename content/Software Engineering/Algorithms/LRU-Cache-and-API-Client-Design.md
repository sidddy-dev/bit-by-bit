---
title: "Operations coding: LRU cache and API client design"
date: 2026-12-29
tags: algorithms, coding, design, python, interview
---

"Implement a cache that throws away the least recently used entry, with every operation in constant time." Then: "Now write a client for an API that pages its results and sometimes fails." Both test whether you can turn requirements into small, testable code.

The short answer: an **LRU cache** is a hash map for finding entries plus a doubly linked list for ordering them. A good **API client** hides paging, time limits and retries behind a simple method, and takes its network call as a parameter so it can be tested.

## Why it matters

These are class design questions. Interviewers watch your interface, your invariants, edge cases and how you would test it.

This builds on [linked lists](Linked-Lists.md), [retries and rate limits](Rate-Limiting-and-Retry-with-Backoff.md) and [reliable API clients](../../Programming/Patterns/Writing-Reliable-API-Clients.md).

## The pieces involved

```mermaid
flowchart LR
    M["Hash map: key to node"] --> N["Node"]
    H["Head: newest"] <--> A["node"] <--> B["node"] <--> T["Tail: oldest"]
```

| Operation | Map | List |
|---|---|---|
| Find | `O(1)` | |
| Mark as recently used | | Unlink and move to front, `O(1)` |
| Evict | Delete the key | Remove at the tail, `O(1)` |

The list is **doubly** linked so that a node can be removed without searching for the one before it.

## The LRU cache (medium)

**Invariants:** the map and the list hold the same keys, the list runs from newest to oldest and the size never exceeds the capacity.

```python
class Node:
    def __init__(self, key=None, value=None):
        self.key, self.value = key, value
        self.prev = self.next = None

class LRUCache:
    def __init__(self, capacity):
        if capacity < 1:
            raise ValueError("capacity must be positive")
        self.capacity, self.nodes = capacity, {}
        self.head, self.tail = Node(), Node()
        self.head.next, self.tail.prev = self.tail, self.head

    def _unlink(self, node):
        node.prev.next, node.next.prev = node.next, node.prev

    def _to_front(self, node):
        node.prev, node.next = self.head, self.head.next
        self.head.next.prev = node
        self.head.next = node

    def get(self, key, default=None):
        node = self.nodes.get(key)
        if node is None:
            return default
        self._unlink(node)
        self._to_front(node)
        return node.value

    def put(self, key, value):
        node = self.nodes.get(key)
        if node:
            node.value = value
            self._unlink(node)
        else:
            if len(self.nodes) == self.capacity:
                oldest = self.tail.prev
                self._unlink(oldest)
                del self.nodes[oldest.key]
            node = self.nodes[key] = Node(key, value)
        self._to_front(node)
```

The two **sentinel** nodes mean there is never a special case for an empty list. Each node stores its key so that eviction can delete it from the map.

In Python you could use `OrderedDict`. Say so, then offer to build it by hand. For threads, see [concurrency problems](Concurrency-Problems.md).

### Follow-ups

- **Expiry:** store an expiry time, check on read and clean up in the background.
- **LFU:** evict the least often used, using a list per frequency.
- **Size in bytes:** evict until the new item fits.

## The API client (medium)

Clarify first: how does paging work, what are the limits, which errors are temporary and how do you authenticate?

```python
import time

class ApiError(Exception):
    def __init__(self, status):
        super().__init__(f"API returned {status}")
        self.status = status

class Client:
    RETRY = {429, 500, 502, 503, 504}

    def __init__(self, transport, attempts=3, timeout=5, sleep=time.sleep):
        self.transport, self.attempts = transport, attempts
        self.timeout, self.sleep = timeout, sleep

    def _get(self, params):
        for attempt in range(self.attempts):
            try:
                status, body = self.transport(params, self.timeout)
            except (TimeoutError, ConnectionError):
                if attempt == self.attempts - 1:
                    raise
            else:
                if status == 200:
                    return body
                if status not in self.RETRY or attempt == self.attempts - 1:
                    raise ApiError(status)
            self.sleep(0.1 * 2 ** attempt)

    def items(self):
        cursor = None
        while True:
            page = self._get({"cursor": cursor} if cursor else {})
            yield from page["items"]
            cursor = page.get("next")
            if not cursor:
                return
```

- `transport` does the network call, so tests use a fake.
- `items` is a generator: the caller sees items, not pages, and memory stays at one page.
- Every call has a timeout.
- These are reads. Retrying writes needs an idempotency key.
- Add jitter and honour `Retry-After` in a real client.

Cursor paging copes with changing data better than page numbers, which can skip or repeat items.

## Common mistakes

### Forgetting to delete from the map

The cache grows without limit.

### Updating a key counts as new

It must not evict another entry.

### Using `None` to mean missing

A stored `None` then looks absent; offer a default or raise.

### Retrying everything

A `400` will fail again.

### No timeout

One hung connection can block for ever.

## Hands-on lab

Goal: test an LRU cache against a simple model, which finds bugs that examples miss.

You need Python 3.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > model.py <<'EOF'
import random
from collections import OrderedDict

class Cache:
    def __init__(self, capacity, refresh_on_read):
        self.capacity, self.refresh, self.data = capacity, refresh_on_read, OrderedDict()

    def get(self, key):
        if key not in self.data:
            return None
        if self.refresh:
            self.data.move_to_end(key)
        return self.data[key]

    def put(self, key, value):
        self.data[key] = value
        self.data.move_to_end(key)
        if len(self.data) > self.capacity:
            self.data.popitem(last=False)

def first_difference(candidate_refreshes):
    random.seed(1)
    model, candidate = Cache(2, True), Cache(2, candidate_refreshes)
    history = []
    for step in range(1, 10_001):
        key = random.choice("abc")
        if random.random() < 0.5:
            model.put(key, step)
            candidate.put(key, step)
            history.append(f"put {key}")
        else:
            history.append(f"get {key}")
            if model.get(key) != candidate.get(key):
                return f"differs at step {step}: {history[-5:]}"
    return "no difference in 10000 steps"

print("correct cache:", first_difference(True))
print("buggy cache:  ", first_difference(False))
EOF
python3 model.py
```

Expected: the correct version matches the model for every step. The version that forgets to refresh on reads, which is really first in, first out, is caught within a few steps, with the sequence that shows it.

### Break it

- Swap in your own linked list implementation as the candidate.
- Raise the key space to 100 and see how much later the bug appears.
- Add a delete operation to both.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Where it shows up

- Database and operating system caches use approximations of LRU.
- Python's `functools.lru_cache` memoises with this policy.
- Cloud SDKs offer paginators like the generator above.

## Practice list and interview questions

### Practice problems

1. LRU Cache (medium)
2. LFU Cache (hard)
3. Time Based Key-Value Store (medium)
4. Insert Delete GetRandom O(1) (medium)
5. Add token refresh on `401`, once per request.

### Interview questions

#### Basic

1. Which structures give constant time LRU?
2. Why paginate?

#### Intermediate

3. Why sentinel nodes?
4. Cursor or offset paging?

#### Senior and staff

5. How would you make the cache concurrent and fast?
6. How would you design a client library used by many teams?

#### Live problem

7. "Add expiry to your cache."

## Answer outlines

### 1. Structures

A hash map and a doubly linked list.

### 2. Paginate

To bound response size, memory and time.

### 3. Sentinels

They remove edge cases at both ends.

### 4. Paging

Cursors stay stable as data changes; offsets get slower and can skip.

### 5. Concurrency

Shard by key with a lock each, or use approximate policies that update less on reads.

### 6. Library

Safe defaults, configurable limits, typed errors, metrics and logging hooks, versioning and no hidden retries of writes.

### 7. Expiry

Store deadlines, check on read with an injected clock, and use a heap or periodic sweep to reclaim space.

## Quick recall

- Map plus doubly linked list.
- Reads change the order.
- Generator for pages.
- Inject the transport.
- Compare with a model.

Review these after 1, 3, 7, 21 and 60 days:

1. Write `_unlink`.
2. Why does a node store its key?
3. Which statuses are retried?
4. What breaks offset paging?
5. How do you test time without sleeping?

## Wrapping up and further reading

State the invariants before writing methods. Then each method only has to keep them true.

Further reading:

- [Python: collections.OrderedDict](https://docs.python.org/3/library/collections.html#collections.OrderedDict)
- [Python: functools.lru_cache](https://docs.python.org/3/library/functools.html#functools.lru_cache)
- [Google API design: pagination](https://google.aip.dev/158)
