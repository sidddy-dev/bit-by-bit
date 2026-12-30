---
title: "Graphs: breadth first and depth first search"
date: 2026-12-29
tags: algorithms, coding, graphs, bfs, dfs, interview
---

A database goes down. Which services are affected, directly or indirectly? In what order should you start them again, and is there a loop where two of them each wait for the other? These are graph questions.

The short answer is that a graph is a set of things and the links between them, and two ways of walking it answer most questions. **Breadth first search** explores level by level and finds the fewest steps. **Depth first search** follows one path as far as it goes and is good at structure, such as groups and loops.

## Why it matters

Graph problems are very common in coding rounds, often in disguise: a grid, a word puzzle, a list of prerequisites. Infrastructure is full of graphs too: services, packages, build steps and networks.

This builds on [queues and stacks](Stacks-Queues-and-Monotonic-Stacks.md) and [trees](Trees-and-Binary-Search-Trees.md). A tree is a graph with no loops and one path between any two nodes.

## The pieces involved

A graph has **nodes** (or vertices) and **edges** between them. Edges may be **directed**, one way, or undirected, and may carry weights.

```mermaid
flowchart LR
    web --> api
    api --> auth
    api --> orders
    auth --> db
    orders --> db
    orders --> queue
```

### Storing a graph

| Form | Space | Check one edge | List neighbours |
|---|---|---|---|
| Adjacency list | `O(V + E)` | `O(degree)` | `O(degree)` |
| Adjacency matrix | `O(V²)` | `O(1)` | `O(V)` |

`V` is the number of nodes and `E` the number of edges. Use a list unless the graph is small and dense.

```python
def build_graph(edges, directed=False):
    graph = {}
    for a, b in edges:
        graph.setdefault(a, []).append(b)
        graph.setdefault(b, [])
        if not directed:
            graph[b].append(a)
    return graph
```

A node with no edges does not appear in an edge list, so add it yourself if the problem has isolated nodes.

## Recognising the pattern

| The problem says | Use |
|---|---|
| Fewest moves, steps or changes | BFS |
| Spreading from several places at once | BFS starting with all of them |
| Count groups, islands or provinces | BFS or DFS from each unvisited node |
| Prerequisites, "can it be finished" | Cycle detection with DFS |
| Split into two teams with no clashes | Two colouring |
| All paths or all combinations | DFS with backtracking, a later topic |
| Fewest **total weight** | Dijkstra, the shortest paths topic |

A grid is a graph: each cell is a node and its neighbours are the edges. So is any puzzle where one state turns into another.

Both searches take `O(V + E)` time, because each node is handled once and each edge at most twice.

## Reusable templates

### Breadth first search

A queue ensures that all nodes at distance 1 are handled before those at distance 2.

```python
from collections import deque

def bfs(graph, start):
    """Fewest edges from start to each reachable node, and the node before it."""
    distance, parent = {start: 0}, {start: None}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for neighbour in graph[node]:
            if neighbour not in distance:
                distance[neighbour] = distance[node] + 1
                parent[neighbour] = node
                queue.append(neighbour)
    return distance, parent

def shortest_path(graph, start, goal):
    _, parent = bfs(graph, start)
    if goal not in parent:
        return None
    path = []
    while goal is not None:
        path.append(goal)
        goal = parent[goal]
    return path[::-1]
```

Mark a node when you **add** it to the queue, not when you remove it. Otherwise it can be queued many times. This template assumes no node is `None`.

### Depth first search

```python
def dfs_recursive(graph, node, seen):
    seen.add(node)
    for neighbour in graph[node]:
        if neighbour not in seen:
            dfs_recursive(graph, neighbour, seen)
    return seen

def dfs_iterative(graph, start):
    seen, stack = set(), [start]
    while stack:
        node = stack.pop()
        if node in seen:
            continue
        seen.add(node)
        stack.extend(n for n in graph[node] if n not in seen)
    return seen
```

The recursive form is shorter. Python stops recursion at about 1,000 calls by default, so use the loop for large inputs.

### Connected groups

For an undirected graph:

```python
def components(graph):
    seen, groups = set(), []
    for node in graph:
        if node not in seen:
            group = dfs_iterative(graph, node)
            seen |= group
            groups.append(group)
    return groups
```

It uses `dfs_iterative` from above. For directed graphs, "connected" has a stricter meaning, so say which you mean.

### Go

```go
package main

import "fmt"

func bfs(graph map[string][]string, start string) map[string]int {
	distance := map[string]int{start: 0}
	queue := []string{start}
	for head := 0; head < len(queue); head++ {
		node := queue[head]
		for _, next := range graph[node] {
			if _, seen := distance[next]; !seen {
				distance[next] = distance[node] + 1
				queue = append(queue, next)
			}
		}
	}
	return distance
}

func main() {
	graph := map[string][]string{"a": {"b", "c"}, "b": {"d"}, "c": {"d"}}
	fmt.Println(bfs(graph, "a"))
}
```

It prints `map[a:0 b:1 c:1 d:2]`. Moving an index along the slice avoids shifting elements.

## Worked problems

Before coding, say what the nodes are, what the edges are and whether they are directed.

### 1. Number of islands (medium)

Land is `"1"`. Cells touching side by side form an island.

```python
def count_islands(grid):
    rows = len(grid)
    columns = len(grid[0]) if grid else 0
    seen, islands = set(), 0
    for r in range(rows):
        for c in range(columns):
            if grid[r][c] != "1" or (r, c) in seen:
                continue
            islands += 1
            seen.add((r, c))
            stack = [(r, c)]
            while stack:
                row, column = stack.pop()
                for next_r, next_c in ((row + 1, column), (row - 1, column),
                                       (row, column + 1), (row, column - 1)):
                    if (0 <= next_r < rows and 0 <= next_c < columns
                            and grid[next_r][next_c] == "1"
                            and (next_r, next_c) not in seen):
                        seen.add((next_r, next_c))
                        stack.append((next_r, next_c))
    return islands
```

`O(rows × columns)` time and space. You can save space by changing the grid, but ask first.

### 2. Rotting oranges (medium)

Each minute, a rotten orange (2) spoils fresh ones (1) beside it. How long until none are fresh?

```python
from collections import deque

def minutes_to_rot(grid):
    queue, fresh = deque(), set()
    for r, row in enumerate(grid):
        for c, value in enumerate(row):
            if value == 2:
                queue.append((r, c, 0))
            elif value == 1:
                fresh.add((r, c))
    minutes = 0
    while queue:
        r, c, minutes = queue.popleft()
        for cell in ((r + 1, c), (r - 1, c), (r, c + 1), (r, c - 1)):
            if cell in fresh:
                fresh.remove(cell)
                queue.append((*cell, minutes + 1))
    return -1 if fresh else minutes
```

All rotten oranges start in the queue together. This **multi-source BFS** is the same as searching from one imaginary node linked to all of them.

### 3. Is there a cycle? (medium)

Each node is unseen, active (on the current path) or done. An edge to an active node closes a loop. An edge to a done node does not.

```python
def find_cycle(graph):
    """Return one cycle in a directed graph as a list of nodes, or None."""
    UNSEEN, ACTIVE, DONE = 0, 1, 2
    state = dict.fromkeys(graph, UNSEEN)
    path = []

    def visit(node):
        state[node] = ACTIVE
        path.append(node)
        for neighbour in graph[node]:
            if state[neighbour] == ACTIVE:
                return path[path.index(neighbour):] + [neighbour]
            if state[neighbour] == UNSEEN:
                cycle = visit(neighbour)
                if cycle:
                    return cycle
        path.pop()
        state[node] = DONE
        return None

    for node in graph:
        if state[node] == UNSEEN:
            cycle = visit(node)
            if cycle:
                return cycle
    return None
```

Every node must be a key of the graph. Returning the cycle itself is far more useful than `True`. Putting courses or tasks into a valid order is **topological sort**, the next coding topic.

### 4. Can the hosts be split in two? (medium)

Replica pairs must not be patched together. Can every host go in one of two groups with no pair in the same group? Colour neighbours oppositely.

```python
def is_bipartite(graph):
    colour = {}
    for start in graph:
        if start in colour:
            continue
        colour[start] = 0
        stack = [start]
        while stack:
            node = stack.pop()
            for neighbour in graph[node]:
                if neighbour not in colour:
                    colour[neighbour] = 1 - colour[node]
                    stack.append(neighbour)
                elif colour[neighbour] == colour[node]:
                    return False
    return True
```

It works on an undirected graph, and fails exactly when there is a loop of odd length.

### 5. Word ladder (hard)

Change one letter at a time, using listed words, to get from `begin` to `end`. Return the number of words in the shortest chain, or 0.

```python
from collections import deque

def ladder_length(begin, end, words):
    patterns = {}
    for word in words:
        for i in range(len(word)):
            patterns.setdefault(word[:i] + "*" + word[i + 1:], []).append(word)

    queue, seen = deque([(begin, 1)]), {begin}
    while queue:
        word, length = queue.popleft()
        if word == end:
            return length
        for i in range(len(word)):
            for neighbour in patterns.get(word[:i] + "*" + word[i + 1:], []):
                if neighbour not in seen:
                    seen.add(neighbour)
                    queue.append((neighbour, length + 1))
    return 0
```

The graph is never built. Words sharing a pattern such as `h*t` are neighbours, which avoids comparing every pair.

## Common mistakes

### No visited set

A loop makes the search run forever.

### Marking too late in BFS

Nodes are queued many times.

### Using DFS for the fewest steps

The first path it finds need not be the shortest.

### `list.pop(0)` as a queue

It shifts every element. Use `deque`.

### One start only

A graph may have several parts. Loop over all nodes.

### The same cycle test for both kinds

In an undirected graph, the edge back to where you came from is not a cycle.

## Hands-on lab

Goal: answer operations questions about a service graph, and see two Python limits.

You need Python 3.

```bash
LAB=$(mktemp -d)
cd "$LAB"
```

### Step 1: a dependency graph

```bash
cat > deps.py <<'EOF'
from collections import deque

depends_on = {
    "web": ["api"],
    "api": ["auth", "orders"],
    "auth": ["users-db", "cache"],
    "orders": ["orders-db", "queue"],
    "worker": ["queue", "orders-db"],
    "users-db": ["storage"],
    "orders-db": ["storage"],
    "cache": [], "queue": [], "storage": [],
}

used_by = {service: [] for service in depends_on}
for service, needs in depends_on.items():
    for dependency in needs:
        used_by[dependency].append(service)

def parents_from(graph, start):
    parent, queue = {start: None}, deque([start])
    while queue:
        node = queue.popleft()
        for neighbour in graph[node]:
            if neighbour not in parent:
                parent[neighbour] = node
                queue.append(neighbour)
    return parent

def path(start, goal):
    parent = parents_from(depends_on, start)
    steps = []
    while goal is not None:
        steps.append(goal)
        goal = parent[goal]
    return " -> ".join(reversed(steps))

def start_order():
    done, order = set(), []
    def visit(node):
        if node not in done:
            done.add(node)
            for dependency in depends_on[node]:
                visit(dependency)
            order.append(node)
    for service in depends_on:
        visit(service)
    return order

for broken in ("queue", "storage"):
    affected = sorted(set(parents_from(used_by, broken)) - {broken})
    print(f"if {broken} fails:", ", ".join(affected))
print("why web needs storage:", path("web", "storage"))
print("start order:", ", ".join(start_order()))
EOF
python3 deps.py
```

It prints:

```text
if queue fails: api, orders, web, worker
if storage fails: api, auth, orders, orders-db, users-db, web, worker
why web needs storage: web -> api -> auth -> users-db -> storage
start order: storage, users-db, cache, auth, orders-db, queue, orders, api, web, worker
```

The "affected" list searches the **reversed** edges. The start order lists every service after the things it needs. It is only valid because this graph has no cycle.

### Step 2: two limits

```bash
cat > limits.py <<'EOF'
import time
from collections import deque

for size in (20_000, 200_000):
    for name, items, take in (
        ("list.pop(0)", list(range(size)), lambda q: q.pop(0)),
        ("popleft", deque(range(size)), lambda q: q.popleft()),
    ):
        start = time.perf_counter()
        while items:
            take(items)
        print(f"{name:<12} {size:>7} items: {time.perf_counter() - start:.3f} s")

chain = {i: [i + 1] for i in range(100_000)}
chain[100_000] = []

def depth(node):
    return 1 + max((depth(n) for n in chain[node]), default=0)

try:
    depth(0)
except RecursionError:
    print("recursive search: RecursionError")

seen, stack = set(), [0]
while stack:
    node = stack.pop()
    seen.add(node)
    stack.extend(chain[node])
print("loop with a stack visited", len(seen), "nodes")
EOF
python3 limits.py
```

One run printed:

```text
list.pop(0)    20000 items: 0.029 s
popleft        20000 items: 0.001 s
list.pop(0)   200000 items: 2.410 s
popleft       200000 items: 0.006 s
recursive search: RecursionError
loop with a stack visited 100001 nodes
```

Ten times more items made `list.pop(0)` about 80 times slower, while `popleft` grew roughly in proportion. The recursive search fails and the loop does not.

### Break it

- Make `storage` depend on `auth`. What does `start_order` print, and is it right? Add `find_cycle` from problem 3.
- Change BFS to mark nodes when they leave the queue, and count how many times nodes are queued.
- Add a shortcut from `web` to `storage` and see which path is reported.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Where graphs show up in real systems

- Terraform builds a [dependency graph](https://developer.hashicorp.com/terraform/internals/graph) of resources and uses it to plan and apply changes.
- Garbage collectors, including [Go's](https://go.dev/doc/gc-guide), mark what is reachable from roots and reclaim the rest.
- Git keeps what is reachable from branches and tags, as in [Git internals](../../DevOps/Git/Git-Internals-Objects-Refs-Index-and-Recovery.md).

### A dependency lesson: Meta, October 2021

Meta [explained](https://engineering.fb.com/2021/10/05/networking-traffic/outage-details/) that a maintenance command unintentionally disconnected its backbone network. Its DNS servers, unable to reach the data centres, withdrew their routes, and became unreachable. The loss of DNS then broke many of the internal tools needed to investigate and repair the outage, and engineers had to be sent to the data centres.

This was not a coding bug in a graph search. It shows why the graph matters: draw what your **recovery** tools depend on, and look for paths that lead back to the thing they are meant to repair.

## Troubleshooting

| Symptom | Likely cause | What to do |
|---|---|---|
| Never finishes | Missing visited check | Mark nodes as they are found |
| `KeyError` on a node | A node with no outgoing edges is missing | Add every node as a key |
| Path is longer than expected | DFS used | Use BFS |
| `RecursionError` | Deep graph | Use an explicit stack |
| Wrong group count | Directed edges stored one way | Add both directions, or use directed methods |
| Memory is large | The graph is built in full | Generate neighbours when needed |

## At scale

- A graph larger than one machine must be split, and edges that cross parts cost network calls.
- Very popular nodes, with millions of edges, create hot spots.
- Searching from both ends meets in the middle and can visit far fewer nodes.
- Bound the depth and the number of visited nodes for user-facing queries.
- Store the edges both ways if you need "what depends on this" quickly, and keep the two consistent.
- A dependency graph drawn by hand goes stale. Build it from traces, configuration or package metadata.

## Practice list and interview questions

### Practice problems

Solve each in 25 minutes, saying your reasoning aloud.

1. Number of Islands (medium)
2. Clone Graph (medium)
3. Rotting Oranges (medium)
4. Number of Provinces (medium)
5. Course Schedule (medium)
6. Pacific Atlantic Water Flow (medium)
7. Is Graph Bipartite? (medium)
8. Word Ladder (hard)

### Interview questions

#### Basic

1. Adjacency list or matrix?
2. When do you use BFS rather than DFS?
3. Why keep a visited set?

#### Intermediate

4. How do you detect a cycle in a directed graph?
5. How do you return the path, not only its length?
6. What is multi-source BFS?

#### Senior and staff

7. How would you find everything affected by a failing service in a large company?
8. A graph does not fit on one machine. What changes?

#### Live problem

9. "Given service dependencies, print a safe start order, or explain why none exists."

## Answer outlines

### 1. List or matrix

A list for sparse graphs, which most are. A matrix for small dense graphs or constant time edge checks.

### 2. BFS or DFS

BFS for the fewest edges. DFS for cycles, ordering and exploring all paths. Either for reachability.

### 3. Visited

To finish when there are loops, and to handle each node once.

### 4. Directed cycle

Three states. An edge to an active node means a cycle. Return the nodes on the path.

### 5. Path

Record each node's parent when found, then walk back from the goal and reverse.

### 6. Multi-source

Put all sources in the queue at distance zero. Each node gets its distance to the nearest source.

### 7. Affected services

Ask what "depends" means: hard or optional. Collect edges from traces and configuration, store them reversed as well, search with a visited set, rank by importance and show how current the data is.

### 8. Too large

Partition to keep neighbours together, process level by level in batches, keep the visited set distributed, limit depth and consider precomputing frequent answers.

### 9. Start order

Confirm the direction of the edges. Depth first search, adding each service after its dependencies, with three states to detect a cycle. Print the cycle if there is one. Mention that services with no relation can start in parallel.

## Quick recall

- Name the nodes, edges and direction first.
- BFS with a queue gives the fewest steps.
- DFS with a stack shows structure.
- Mark when found.
- `O(V + E)`.
- Reverse the edges to ask who depends on something.
- Three states find directed cycles.

Review these after 1, 3, 7, 21 and 60 days:

1. Write BFS with distances from memory.
2. Why mark on adding to the queue?
3. How does a grid become a graph?
4. When is a graph bipartite?
5. Why is `list.pop(0)` a poor queue?
6. What made Meta's recovery slow?

## Wrapping up and further reading

Most graph questions are one of two walks plus a little bookkeeping. The harder step is noticing that there is a graph at all. Write both templates from memory, then solve rotting oranges without looking.

Further reading:

- [Python: collections.deque](https://docs.python.org/3/library/collections.html#collections.deque)
- [Terraform: dependency graph](https://developer.hashicorp.com/terraform/internals/graph)
- [A guide to the Go garbage collector](https://go.dev/doc/gc-guide)
- [Meta: more details about the October 4 outage](https://engineering.fb.com/2021/10/05/networking-traffic/outage-details/)
