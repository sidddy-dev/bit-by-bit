---
title: "Shortest paths: Dijkstra and friends"
date: 2026-12-29
tags: algorithms, coding, graphs, dijkstra, interview
---

Data can travel between two regions through several routes, each with its own latency. The route with the fewest hops is not the fastest. How do you find the one with the smallest total?

The short answer is that when edges have different costs, you expand places in order of their distance from the start. With no negative costs, that is Dijkstra's algorithm, using a priority queue. Negative costs, limits on hops or all pairs need other tools.

## Why it matters

Shortest path questions appear as network delay, cheapest flights, or routing through a grid with effort. The ideas are also behind link state routing protocols such as OSPF.

This builds on [graphs: BFS and DFS](Graphs-BFS-and-DFS.md) and [heaps](Heaps-and-Priority-Queues.md).

## The pieces involved

```mermaid
flowchart LR
    A -->|4| B
    A -->|1| C
    C -->|2| B
    B -->|5| D
    C -->|8| D
```

From `A`, the direct edge to `B` costs 4, but going through `C` costs 3. The cheapest way to `D` is `A, C, B, D`, at 8.

The key step is **relaxation**: if reaching `u` and then taking the edge to `v` is cheaper than the best known distance to `v`, record the new distance.

## Choosing the algorithm

| Situation | Algorithm | Time |
|---|---|---|
| All edges cost the same | BFS | `O(V + E)` |
| Costs are only 0 or 1 | 0-1 BFS with a deque | `O(V + E)` |
| Non-negative costs | Dijkstra | `O((V + E) log V)` |
| Negative costs, or a limit on edges | Bellman-Ford | `O(V × E)` |
| Every pair, small graph | Floyd-Warshall | `O(V³)` |
| One target and a good estimate of remaining distance | `A*` | Depends on the estimate |
| Directed acyclic graph | Relax in topological order | `O(V + E)` |

## Dijkstra

Keep the best known distance to each node. Repeatedly take the closest unfinished node, and relax its edges.

```mermaid
sequenceDiagram
    participant H as Heap
    participant T as Distances
    H->>T: take A at 0, set B 4, C 1
    H->>T: take C at 1, improve B to 3, set D 9
    H->>T: take B at 3, improve D to 8
    H->>T: skip old B at 4
    H->>T: take D at 8
```

```python
import heapq

def dijkstra(graph, start):
    """graph[u] is a list of (v, cost) with cost >= 0."""
    distance, previous = {start: 0}, {start: None}
    heap = [(0, start)]
    while heap:
        cost, node = heapq.heappop(heap)
        if cost > distance[node]:
            continue  # an older, worse entry
        for neighbour, weight in graph.get(node, ()):
            total = cost + weight
            if total < distance.get(neighbour, float("inf")):
                distance[neighbour] = total
                previous[neighbour] = node
                heapq.heappush(heap, (total, neighbour))
    return distance, previous

def path_to(previous, goal):
    if goal not in previous:
        return None
    path = []
    while goal is not None:
        path.append(goal)
        goal = previous[goal]
    return path[::-1]
```

`heapq` cannot change a priority, so a better distance adds a new entry and old ones are skipped. That is the lazy deletion from the heap article. If nodes cannot be compared, add a counter to the tuple.

### Why it needs non-negative costs

When a node is taken from the heap, no other route can be cheaper, because every other route already costs at least as much and can only grow. A negative edge breaks that promise.

### Go

```go
package main

import (
	"container/heap"
	"fmt"
)

type edge struct{ to, cost int }
type item struct{ cost, node int }
type queue []item

func (q queue) Len() int           { return len(q) }
func (q queue) Less(i, j int) bool { return q[i].cost < q[j].cost }
func (q queue) Swap(i, j int)      { q[i], q[j] = q[j], q[i] }
func (q *queue) Push(x any)        { *q = append(*q, x.(item)) }
func (q *queue) Pop() any {
	old := *q
	last := old[len(old)-1]
	*q = old[:len(old)-1]
	return last
}

func dijkstra(graph [][]edge, start int) []int {
	distance := make([]int, len(graph))
	for i := range distance {
		distance[i] = -1
	}
	distance[start] = 0
	pending := &queue{{0, start}}
	for pending.Len() > 0 {
		current := heap.Pop(pending).(item)
		if current.cost > distance[current.node] {
			continue
		}
		for _, e := range graph[current.node] {
			total := current.cost + e.cost
			if distance[e.to] == -1 || total < distance[e.to] {
				distance[e.to] = total
				heap.Push(pending, item{total, e.to})
			}
		}
	}
	return distance
}

func main() {
	graph := [][]edge{{{1, 4}, {2, 1}}, {{3, 5}}, {{1, 2}, {3, 8}}, {}}
	fmt.Println(dijkstra(graph, 0))
}
```

It prints `[0 3 1 8]`. Unreachable nodes stay at -1.

## Worked problems

### 1. Network delay time (medium)

A signal starts at node `k` among nodes `1` to `n`. `times` holds `(from, to, delay)`. When have all nodes received it? Return -1 if some never do.

```python
def network_delay(times, n, k):
    graph = {}
    for source, target, delay in times:
        graph.setdefault(source, []).append((target, delay))
    distance, _ = dijkstra(graph, k)
    return max(distance.values()) if len(distance) == n else -1
```

The answer is the **largest** shortest distance, because every node must be reached.

### 2. Cheapest flight with at most k stops (medium)

`k` stops means at most `k + 1` flights. Plain Dijkstra fails, since a cheaper route may use too many flights. Bellman-Ford limited to `k + 1` rounds fits.

```python
def cheapest_with_stops(n, flights, source, target, k):
    cost = [float("inf")] * n
    cost[source] = 0
    for _ in range(k + 1):
        updated = cost[:]
        for start, end, price in flights:
            if cost[start] + price < updated[end]:
                updated[end] = cost[start] + price
        cost = updated
    return cost[target] if cost[target] != float("inf") else -1
```

Reading from `cost` and writing to `updated` ensures each round adds at most one flight. `O(k × E)`.

### 3. Path with minimum effort (medium)

In a grid of heights, the effort of a path is its **largest** single step. Minimise it.

```python
import heapq

def minimum_effort(heights):
    rows, columns = len(heights), len(heights[0])
    best = {(0, 0): 0}
    heap = [(0, 0, 0)]
    while heap:
        effort, r, c = heapq.heappop(heap)
        if (r, c) == (rows - 1, columns - 1):
            return effort
        if effort > best[(r, c)]:
            continue
        for nr, nc in ((r + 1, c), (r - 1, c), (r, c + 1), (r, c - 1)):
            if 0 <= nr < rows and 0 <= nc < columns:
                step = max(effort, abs(heights[nr][nc] - heights[r][c]))
                if step < best.get((nr, nc), float("inf")):
                    best[(nr, nc)] = step
                    heapq.heappush(heap, (step, nr, nc))
```

Dijkstra works for any path cost that never decreases as the path grows. Here `max` replaces the sum.

### 4. Negative cycles (medium)

A cycle with negative total means there is no shortest path: going round again is always cheaper.

```python
def bellman_ford(n, edges, source):
    """Return distances, or None if a negative cycle is reachable."""
    distance = [float("inf")] * n
    distance[source] = 0
    for _ in range(n - 1):
        for u, v, w in edges:
            if distance[u] + w < distance[v]:
                distance[v] = distance[u] + w
    for u, v, w in edges:
        if distance[u] + w < distance[v]:
            return None
    return distance
```

A shortest path without cycles has at most `n - 1` edges. If anything still improves after that many rounds, there is a negative cycle.

### 5. All pairs (medium)

```python
def floyd_warshall(n, edges):
    d = [[float("inf")] * n for _ in range(n)]
    for i in range(n):
        d[i][i] = 0
    for u, v, w in edges:
        d[u][v] = min(d[u][v], w)
    for k in range(n):
        for i in range(n):
            for j in range(n):
                if d[i][k] + d[k][j] < d[i][j]:
                    d[i][j] = d[i][k] + d[k][j]
    return d
```

The outer loop is over the **middle** node. After round `k`, paths may pass through nodes 0 to `k`.

## Common mistakes

### Dijkstra with negative edges

It can return wrong answers without any error.

### Marking visited when pushed

A node is final only when popped.

### Not skipping old entries

Correct, but wasteful.

### BFS on weighted edges

It minimises the number of edges, not the cost.

### Wrong loop order in Floyd-Warshall

The middle node must be outermost.

### Ignoring unreachable nodes

Say what you return for them.

## Hands-on lab

Goal: see Dijkstra give a wrong answer with a negative edge, and compare hops with cost.

You need Python 3.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > routes.py <<'EOF'
import heapq
from collections import deque

def dijkstra_visited(graph, start):
    """Textbook form: a node is finished the first time it is popped."""
    distance, done, heap = {start: 0}, set(), [(0, start)]
    while heap:
        cost, node = heapq.heappop(heap)
        if node in done:
            continue
        done.add(node)
        for neighbour, weight in graph[node]:
            if neighbour not in done and cost + weight < distance.get(neighbour, 10**9):
                distance[neighbour] = cost + weight
                heapq.heappush(heap, (cost + weight, neighbour))
    return distance

def fewest_hops(graph, start):
    path, queue = {start: [start]}, deque([start])
    while queue:
        node = queue.popleft()
        for neighbour, _ in graph[node]:
            if neighbour not in path:
                path[neighbour] = path[node] + [neighbour]
                queue.append(neighbour)
    return path

latency = {"london": [("new-york", 140), ("frankfurt", 12)],
           "frankfurt": [("new-york", 85), ("london", 12)],
           "new-york": []}
print("fewest hops:", fewest_hops(latency, "london")["new-york"])
print("lowest latency (ms):", dijkstra_visited(latency, "london")["new-york"])

negative = {"a": [("b", 2), ("c", 5)], "c": [("b", -4)], "b": [("d", 1)], "d": []}
print("dijkstra to d:", dijkstra_visited(negative, "a")["d"], "(true answer is 2)")
EOF
python3 routes.py
```

The latencies are made up. Expected: the fewest hops goes directly, at 140 ms, while the cheapest route is 97 ms through Frankfurt. With the negative edge, this Dijkstra reports 3 for `d` although `a, c, b, d` costs 2.

### Break it

- Replace the function with the `dijkstra` from the article. What does it report for the negative graph, and why is it still not safe to rely on?
- Add an edge from `b` to `c` that makes a negative cycle, and run `bellman_ford`.
- Change the flights solution to update `cost` in place and find an input it gets wrong.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Where it shows up

- [OSPF](https://www.rfc-editor.org/rfc/rfc2328) routers each build a map of the network and run Dijkstra to compute their routes.
- Distance vector protocols such as RIP are related to Bellman-Ford, with each router sharing its distances with neighbours.
- Service meshes and global load balancers choose by measured latency, usually without computing full paths.
- Map routing uses `A*` and heavy precomputation.

## Practice list and interview questions

### Practice problems

1. Network Delay Time (medium)
2. Cheapest Flights Within K Stops (medium)
3. Path With Minimum Effort (medium)
4. Path with Maximum Probability (medium)
5. Find the City With the Smallest Number of Neighbors at a Threshold Distance (medium)
6. Swim in Rising Water (hard)
7. Minimum Cost to Make at Least One Valid Path in a Grid (hard)

### Interview questions

#### Basic

1. When is BFS enough?
2. How does Dijkstra work?
3. Why use a heap?

#### Intermediate

4. Why do negative edges break Dijkstra?
5. How do you recover the path?
6. When would you choose Bellman-Ford?

#### Senior and staff

7. How does `A*` improve on Dijkstra?
8. How would you compute routes on a very large road or service network?

#### Live problem

9. "Find the route between two services with the lowest total latency and at most three hops."

## Answer outlines

### 1. BFS

When every edge has the same cost.

### 2. Dijkstra

Take the closest unfinished node, relax its edges, repeat.

### 3. Heap

To get the closest node in `O(log n)`.

### 4. Negative edges

A node taken as final could later be reached more cheaply.

### 5. Path

Store each node's predecessor when its distance improves, then walk back.

### 6. Bellman-Ford

Negative edges, cycle detection or a limit on edges.

### 7. `A*`

Orders by cost so far plus an estimate of the rest. With an estimate that never exceeds the true cost, it finds the shortest path while exploring fewer nodes.

### 8. Very large networks

Precompute shortcuts or landmarks, partition the graph, search from both ends, cache popular pairs and accept approximate answers where allowed.

### 9. Limited hops

Bellman-Ford for three rounds, or Dijkstra over states of node and hops used. State how you handle no route.

## Quick recall

- BFS for equal costs.
- Dijkstra for non-negative costs.
- Skip stale heap entries.
- Bellman-Ford for negative costs and hop limits.
- Floyd-Warshall: middle node outside.
- Negative cycle: no answer.

Review these after 1, 3, 7, 21 and 60 days:

1. Write Dijkstra from memory.
2. What is relaxation?
3. Why `n - 1` rounds in Bellman-Ford?
4. How do you do minimum effort instead of total cost?
5. What does 0-1 BFS use in place of a heap?

## Wrapping up and further reading

Ask two things: are all costs equal, and can any be negative? The answers pick the algorithm. Practise Dijkstra until the stale entry check is automatic.

Further reading:

- [Princeton Algorithms: shortest paths](https://algs4.cs.princeton.edu/44sp/)
- [cp-algorithms: Dijkstra](https://cp-algorithms.com/graph/dijkstra.html)
- [RFC 2328: OSPF version 2](https://www.rfc-editor.org/rfc/rfc2328)
- [Python heapq documentation](https://docs.python.org/3/library/heapq.html)
