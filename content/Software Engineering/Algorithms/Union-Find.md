---
title: "Union-find: tracking which things are connected"
date: 2026-12-29
tags: algorithms, coding, union-find, graphs, interview
---

Servers are linked one cable at a time, and after each link you are asked: can A reach B now? How many separate groups are left? You could search the whole graph after every change. There is a much cheaper way.

The short answer is union-find, also called disjoint set union. Each group keeps one representative. To test whether two items are connected, compare their representatives. To connect them, point one representative at the other. With two small optimisations, both are very close to constant time.

## Why it matters

It is the neat solution to "number of components", "does this edge create a cycle" and "merge duplicate accounts". It is also part of Kruskal's algorithm for minimum spanning trees. Interviewers like it because it is short and the optimisations show understanding.

This builds on [graphs: BFS and DFS](Graphs-BFS-and-DFS.md).

## The pieces involved

Each group is a tree, stored as one array: `parent[x]` is the next node towards the root. A root is its own parent and names the group.

```mermaid
flowchart BT
    B["b"] --> A["a, root"]
    C["c"] --> A
    D["d"] --> B
    F["f"] --> E["e, root"]
```

Here there are two groups. `find(d)` walks `d`, `b`, `a`. `union(d, f)` finds the roots `a` and `e`, then points one at the other.

| Operation | Meaning |
|---|---|
| `find(x)` | Which group is `x` in? Returns the root |
| `union(a, b)` | Merge the two groups |
| `connected(a, b)` | `find(a) == find(b)` |

### Why optimise

Without care, unions can build a long chain, and `find` becomes `O(n)`.

- **Union by size** (or rank): attach the smaller tree under the larger, which keeps height at most about `log n`.
- **Path compression**: while finding, point nodes closer to the root, so later finds are shorter.

With both, the amortised cost per operation is `O(α(n))`, where `α` is the inverse Ackermann function. It is at most 4 for any input you could ever store, so people call it effectively constant.

## Recognising the pattern

| The problem says | Why union-find fits |
|---|---|
| Connections arrive one at a time | Merges are cheap; no re-search |
| How many groups remain? | Keep a counter, reduce on each real merge |
| Would this edge make a cycle? | Both ends already share a root |
| These two records are the same person | Grouping by shared keys |
| Cheapest way to connect everything | Kruskal's algorithm |
| Remove connections over time | Reverse the order and add them instead, if you may answer offline |

It does **not** handle removing edges directly, finding a path, or directed reachability.

## Template

```python
class UnionFind:
    def __init__(self, items=()):
        self.parent, self.size, self.groups = {}, {}, 0
        for item in items:
            self.add(item)

    def add(self, item):
        if item not in self.parent:
            self.parent[item] = item
            self.size[item] = 1
            self.groups += 1

    def find(self, item):
        parent = self.parent
        while parent[item] != item:
            parent[item] = parent[parent[item]]  # path halving
            item = parent[item]
        return item

    def union(self, a, b):
        """Return False if a and b were already in the same group."""
        a, b = self.find(a), self.find(b)
        if a == b:
            return False
        if self.size[a] < self.size[b]:
            a, b = b, a
        self.parent[b] = a
        self.size[a] += self.size[b]
        self.groups -= 1
        return True

    def connected(self, a, b):
        return self.find(a) == self.find(b)
```

**Path halving** makes each visited node skip to its grandparent. It is a loop, so there is no recursion limit, and it gives the same bound as full compression.

`union` returning `False` is useful: it tells you the edge was redundant.

### Go

```go
package main

import "fmt"

type UnionFind struct {
	parent, size []int
	Groups       int
}

func New(n int) *UnionFind {
	u := &UnionFind{parent: make([]int, n), size: make([]int, n), Groups: n}
	for i := range n {
		u.parent[i], u.size[i] = i, 1
	}
	return u
}

func (u *UnionFind) Find(x int) int {
	for u.parent[x] != x {
		u.parent[x] = u.parent[u.parent[x]]
		x = u.parent[x]
	}
	return x
}

func (u *UnionFind) Union(a, b int) bool {
	a, b = u.Find(a), u.Find(b)
	if a == b {
		return false
	}
	if u.size[a] < u.size[b] {
		a, b = b, a
	}
	u.parent[b] = a
	u.size[a] += u.size[b]
	u.Groups--
	return true
}

func main() {
	u := New(5)
	u.Union(0, 1)
	u.Union(3, 4)
	fmt.Println(u.Union(1, 0), u.Groups, u.Find(0) == u.Find(1))
}
```

It prints `false 3 true`.

## Worked problems

### 1. Redundant connection (medium)

A tree had one extra edge added. Return the first edge that closes a loop.

```python
def redundant_edge(edges):
    groups = UnionFind()
    for a, b in edges:
        groups.add(a)
        groups.add(b)
        if not groups.union(a, b):
            return (a, b)
    return None
```

This works for undirected graphs. For directed cycles use depth first search or topological sort.

### 2. Is the network connected, and when? (medium)

Links arrive with timestamps. Return the earliest time at which all `n` hosts are connected.

```python
def connected_at(n, links):
    """links are (time, a, b) with hosts numbered from 0."""
    groups = UnionFind(range(n))
    for time, a, b in sorted(links):
        groups.union(a, b)
        if groups.groups == 1:
            return time
    return None
```

`O(m log m)` for sorting `m` links, then nearly linear.

### 3. Merge accounts (medium)

Accounts sharing any email belong to one person. Each account is `[name, email, ...]`.

```python
def merge_accounts(accounts):
    groups, owner = UnionFind(), {}
    for name, *emails in accounts:
        for email in emails:
            groups.add(email)
            owner[email] = name
            groups.union(emails[0], email)

    merged = {}
    for email in owner:
        merged.setdefault(groups.find(email), []).append(email)
    return [[owner[root], *sorted(emails)] for root, emails in merged.items()]
```

The names alone must not be used to merge: two different people can share a name.

### 4. Cheapest way to connect everything (medium)

Kruskal: take edges from cheapest upwards, keeping those that join two groups.

```python
def cheapest_network(n, links):
    """links are (cost, a, b). Returns total cost, or None if impossible."""
    groups, total = UnionFind(range(n)), 0
    for cost, a, b in sorted(links):
        if groups.union(a, b):
            total += cost
    return total if groups.groups <= 1 else None
```

This builds a **minimum spanning tree**. It is correct because the cheapest edge crossing between two groups is always safe to take.

### 5. Islands as land appears (hard)

Cells turn to land one at a time. Report the number of islands after each.

```python
def islands_over_time(cells):
    groups, counts = UnionFind(), []
    for r, c in cells:
        if (r, c) not in groups.parent:
            groups.add((r, c))
            for near in ((r + 1, c), (r - 1, c), (r, c + 1), (r, c - 1)):
                if near in groups.parent:
                    groups.union((r, c), near)
        counts.append(groups.groups)
    return counts
```

Searching the grid again after every cell would cost far more. Repeated cells are ignored.

## Union-find or search?

| Question | Union-find | BFS or DFS |
|---|---|---|
| Edges added over time | Best | Repeats work |
| Edges removed | Poor | Search again |
| One static graph, count groups | Fine | Fine, equally fast |
| Need the actual path | No | Yes |
| Directed reachability | No | Yes |

## Common mistakes

### Comparing parents instead of roots

`parent[a] == parent[b]` is wrong. Call `find` on both.

### Linking the items, not their roots

`parent[a] = b` can break the group apart. Join roots.

### Counting every union

Reduce the group count only when two different roots merge.

### Forgetting isolated items

Add all `n` items, not only those in edges.

### Using it for directed graphs

It ignores direction.

## Hands-on lab

Goal: see what the two optimisations are worth.

You need Python 3.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > compare.py <<'EOF'
import time

def run(n, by_size, compress):
    parent, size, steps = list(range(n)), [1] * n, 0

    def find(x):
        nonlocal steps
        while parent[x] != x:
            steps += 1
            if compress:
                parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    start = time.perf_counter()
    for i in range(1, n):
        a, b = find(0), find(i)  # the awkward order: always grow from item 0
        if by_size and size[a] > size[b]:
            a, b = b, a
        parent[a] = b
        size[b] += size[a]
        find(0)
    return steps, time.perf_counter() - start

for name, by_size, compress in (("neither", False, False), ("by size only", True, False),
                                ("compression only", False, True), ("both", True, True)):
    for n in (2_000, 8_000):
        steps, seconds = run(n, by_size, compress)
        print(f"{name:<17} n={n}: {steps:>10} steps, {seconds:.3f} s")
EOF
python3 compare.py
```

One run printed (shortened):

```text
neither           n=2000:    3996001 steps, 0.080 s
neither           n=8000:   63984001 steps, 1.244 s
by size only      n=8000:      15997 steps, 0.001 s
compression only  n=8000:      15997 steps, 0.001 s
both              n=8000:      15997 steps, 0.001 s
```

With neither, four times more items takes about sixteen times more steps, which is quadratic. Either optimisation brings it to roughly linear.

### Break it

- Change the union order to join items in pairs, then pairs of pairs. Which variant still struggles?
- Add a `members(x)` method. What must you store to make it cheap?
- Try to add `disconnect(a, b)` and explain why it is hard.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Where it shows up

- Finding connected components in large graphs and images.
- Grouping records that share identifiers, such as merging duplicate users or correlating alerts that share a host or deployment.
- Kruskal's algorithm in network design.
- Type checkers use it to unify types.

On many machines, connected components are usually computed with iterative label propagation or similar methods, because a single shared parent array becomes a bottleneck.

A caution for grouping: merging is transitive. If `a` shares something with `b`, and `b` with `c`, all three merge. A shared value such as a default email or a gateway address can join almost everything into one group, so filter such keys first.

## Troubleshooting

| Symptom | Likely cause | What to do |
|---|---|---|
| Wrong group count | Counting failed unions | Use the return value |
| `KeyError` in find | Item never added | Add before union |
| Very slow | No optimisation | Add size and compression |
| `RecursionError` | Recursive find on a long chain | Use the loop |
| Everything in one group | A very common shared key | Exclude it |

## Practice list and interview questions

### Practice problems

1. Number of Provinces (medium)
2. Redundant Connection (medium)
3. Accounts Merge (medium)
4. Min Cost to Connect All Points (medium)
5. Satisfiability of Equality Equations (medium)
6. Swim in Rising Water (hard)

### Interview questions

#### Basic

1. What does union-find store?
2. What do `find` and `union` do?
3. How do you know an edge creates a cycle?

#### Intermediate

4. What are union by size and path compression?
5. What is the time complexity?
6. When would you use search instead?

#### Senior and staff

7. How would you group a billion records by shared identifiers?
8. How would you support removing connections?

#### Live problem

9. "Alerts arrive with hosts and services. Group related ones as they come."

## Answer outlines

### 1. Storage

A parent for each item, plus a size or rank for roots.

### 2. Operations

`find` follows parents to the root. `union` links one root under the other.

### 3. Cycle

Both ends already have the same root before joining.

### 4. Optimisations

Attach small under large; shorten paths while finding.

### 5. Complexity

Amortised inverse Ackermann with both, effectively constant. `O(n)` memory.

### 6. Search

Paths, direction, removals or a single static graph.

### 7. A billion records

Partition by identifier to create edges, run a distributed connected components algorithm, filter very common keys and make reruns incremental where possible.

### 8. Removal

Union-find does not support it cheaply. Options: process offline in reverse, rebuild periodically, keep a rollback stack without path compression or use a dynamic connectivity structure.

### 9. Alerts

Keep union-find over alert and identifier nodes, union on arrival, expire old groups by rebuilding per time window and ignore identifiers shared by most alerts.

## Quick recall

- Parent array, root names the group.
- Union roots, not items.
- By size plus compression.
- Effectively constant.
- `union` returning false means a cycle.
- No deletions, no direction.

Review these after 1, 3, 7, 21 and 60 days:

1. Write `find` and `union` from memory.
2. Why does union by size limit height?
3. How do you count groups?
4. Why sort edges in Kruskal?
5. What can go wrong when grouping by a shared key?

## Wrapping up and further reading

If a question is about things joining together and never coming apart, union-find is probably the shortest answer. Memorise the dozen lines and use the return value of `union`.

Further reading:

- [Princeton Algorithms: union-find case study](https://algs4.cs.princeton.edu/15uf/)
- [cp-algorithms: disjoint set union](https://cp-algorithms.com/data_structures/disjoint_set_union.html)
- [Princeton Algorithms: minimum spanning trees](https://algs4.cs.princeton.edu/43mst/)
