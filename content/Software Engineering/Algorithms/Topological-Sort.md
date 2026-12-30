---
title: "Topological sort: putting dependent things in order"
date: 2026-12-29
tags: algorithms, coding, graphs, topological-sort, interview
---

A build has forty steps. Some must wait for others, and some could run at the same time. In what order do you run them? And what do you say when two steps each require the other?

The short answer is a topological order: a list in which every item comes after everything it depends on. You find it by repeatedly taking an item that is waiting for nothing. If you run out of such items while some remain, there is a cycle.

## Why it matters

"Course schedule" and its relatives are frequent coding questions. The same idea orders package installs, build pipelines, database migrations, infrastructure resources and service startup.

This builds on [graphs: BFS and DFS](Graphs-BFS-and-DFS.md).

## The pieces involved

The graph must be **directed and acyclic**, often shortened to DAG. In this article an edge `a -> b` means **a must happen before b**.

```mermaid
flowchart LR
    checkout --> build
    checkout --> lint
    build --> test
    build --> image
    lint --> deploy
    test --> deploy
    image --> deploy
```

`checkout, lint, build, image, test, deploy` is one valid order. There are usually several. The order exists only if there is no cycle.

State the direction of the edges before writing code. Input such as `[a, b]` can mean "a needs b" or "a comes before b", and mixing them up reverses the answer.

## Recognising the pattern

| The problem says | What it wants |
|---|---|
| Prerequisites, dependencies, "before" | A topological order |
| "Can all be completed?" | Whether there is a cycle |
| "Minimum number of rounds or semesters" | The levels of the order |
| "Earliest finish time" with durations | The longest path in the DAG |
| Order of letters from sorted words | Build the edges first, then sort |

## The idea: Kahn's algorithm

The **indegree** of a node is the number of edges coming into it: how many things it is still waiting for.

1. Count every node's indegree.
2. Put all nodes with zero in a queue.
3. Take one, add it to the order and reduce the count of each node that was waiting for it.
4. Any count that reaches zero joins the queue.
5. If the order does not contain every node, the rest are in a cycle or blocked behind one.

For the graph above:

| Ready queue | Taken | Counts that change |
|---|---|---|
| checkout | checkout | build 0, lint 0 |
| build, lint | build | test 0, image 0 |
| lint, test, image | lint | deploy 2 |
| test, image | test | deploy 1 |
| image | image | deploy 0 |
| deploy | deploy | none |

## Templates

### Kahn's algorithm

```python
from collections import deque

def topological_order(nodes, edges):
    """edges are (before, after). Returns None if there is a cycle."""
    graph = {node: [] for node in nodes}
    waiting = {node: 0 for node in nodes}
    for before, after in edges:
        graph[before].append(after)
        waiting[after] += 1

    ready = deque(node for node, count in waiting.items() if count == 0)
    order = []
    while ready:
        node = ready.popleft()
        order.append(node)
        for following in graph[node]:
            waiting[following] -= 1
            if waiting[following] == 0:
                ready.append(following)
    return order if len(order) == len(graph) else None
```

`O(V + E)` time and space. If the question asks for the smallest order alphabetically, use a heap in place of the queue, adding a `log V` factor.

### Depth first

Visit each node's followers, then add the node. The reverse of that list is a valid order.

```python
def topological_order_dfs(graph):
    """graph[a] lists the nodes that must come after a. None on a cycle."""
    state, order = {}, []

    def visit(node):
        if state.get(node) == "done":
            return True
        if state.get(node) == "active":
            return False
        state[node] = "active"
        if not all(visit(following) for following in graph[node]):
            return False
        state[node] = "done"
        order.append(node)
        return True

    if not all(visit(node) for node in graph):
        return None
    return order[::-1]
```

Kahn's version is easier to adapt to levels and has no recursion limit.

### The standard library

Python 3.9 added `graphlib`. Note that it takes each node's **predecessors**.

```python
from graphlib import CycleError, TopologicalSorter

needs = {"deploy": {"test", "image"}, "test": {"build"}, "image": {"build"}}
print(list(TopologicalSorter(needs).static_order()))

try:
    list(TopologicalSorter({"a": {"b"}, "b": {"a"}}).static_order())
except CycleError as error:
    print("cycle:", error.args[1])
```

Say you would use it at work, and be ready to write your own.

### Go

```go
package main

import "fmt"

func order(n int, edges [][2]int) []int {
	graph := make([][]int, n)
	waiting := make([]int, n)
	for _, edge := range edges {
		graph[edge[0]] = append(graph[edge[0]], edge[1])
		waiting[edge[1]]++
	}
	var result []int
	for node := range n {
		if waiting[node] == 0 {
			result = append(result, node)
		}
	}
	for head := 0; head < len(result); head++ {
		for _, next := range graph[result[head]] {
			if waiting[next]--; waiting[next] == 0 {
				result = append(result, next)
			}
		}
	}
	if len(result) != n {
		return nil
	}
	return result
}

func main() {
	fmt.Println(order(4, [][2]int{{0, 1}, {0, 2}, {1, 3}, {2, 3}}))
}
```

It prints `[0 1 2 3]`. The result slice doubles as the queue.

## Worked problems

### 1. Course order (medium)

`prerequisites` holds `[course, needed]`. Return an order to take all courses, or an empty list.

```python
def course_order(count, prerequisites):
    edges = [(needed, course) for course, needed in prerequisites]
    return topological_order(range(count), edges) or []
```

The whole difficulty is turning the pairs the right way round. With `count` 0 the answer is also empty, so say how you tell the cases apart if it matters.

### 2. Fewest rounds (medium)

Tasks take one round each, and any number can run together. How many rounds?

```python
def rounds(nodes, edges):
    graph = {node: [] for node in nodes}
    waiting = {node: 0 for node in nodes}
    for before, after in edges:
        graph[before].append(after)
        waiting[after] += 1

    current = [node for node, count in waiting.items() if count == 0]
    levels = []
    while current:
        levels.append(current)
        following = []
        for node in current:
            for after in graph[node]:
                waiting[after] -= 1
                if waiting[after] == 0:
                    following.append(after)
        current = following
    done = sum(len(level) for level in levels)
    return levels if done == len(graph) else None
```

The number of levels is the length of the longest chain, and each level can run in parallel.

### 3. Earliest finish time (medium)

Each task has a duration, and there are enough workers. A task starts when the last of its predecessors finishes.

```python
def finish_time(durations, edges):
    order = topological_order(durations, edges)
    if order is None:
        return None
    graph = {node: [] for node in durations}
    for before, after in edges:
        graph[before].append(after)

    start = dict.fromkeys(durations, 0)
    for node in order:
        end = start[node] + durations[node]
        for after in graph[node]:
            start[after] = max(start[after], end)
    return max((start[n] + durations[n] for n in durations), default=0)
```

The longest chain by time is the **critical path**. Speeding up anything outside it does not finish the whole job sooner. This is the question to ask about a slow build pipeline.

### 4. Alien dictionary (hard)

Words are sorted by an unknown alphabet. Return an order of the letters, or an empty string if the input is inconsistent.

```python
def alien_order(words):
    letters = sorted(set("".join(words)))
    edges = set()
    for first, second in zip(words, words[1:]):
        for a, b in zip(first, second):
            if a != b:
                edges.add((a, b))
                break
        else:
            if len(first) > len(second):
                return ""
    order = topological_order(letters, edges)
    return "".join(order) if order else ""
```

Only **adjacent** words need comparing, and only their first differing letter gives information. A longer word before its own prefix, such as `abc` then `ab`, is impossible.

### 5. Which nodes can never start? (medium)

Report everything blocked by a cycle, not only the fact that one exists.

```python
def blocked(nodes, edges):
    graph = {node: [] for node in nodes}
    waiting = {node: 0 for node in nodes}
    for before, after in edges:
        graph[before].append(after)
        waiting[after] += 1
    ready = [node for node, count in waiting.items() if count == 0]
    while ready:
        for after in graph[ready.pop()]:
            waiting[after] -= 1
            if waiting[after] == 0:
                ready.append(after)
    return {node for node, count in waiting.items() if count > 0}
```

The result contains the nodes on cycles and everything downstream of them. To show the cycle itself, use the depth first search from the graph article.

## Common mistakes

### Edges the wrong way round

The order comes out reversed. Test with two items.

### Forgetting isolated nodes

A task with no dependencies must still appear.

### Not checking for a cycle

A partial order is returned as if it were complete.

### Counting duplicate edges inconsistently

Add to the list and the count together, or remove duplicates from both.

### Assuming one answer

Tests should check that the order is valid, not that it equals one particular list.

## Hands-on lab

Goal: run a small pipeline in dependency order, in parallel, and see a cycle reported.

You need Python 3.9 or later.

```bash
LAB=$(mktemp -d)
cd "$LAB"
```

### Step 1: a parallel runner

```bash
cat > pipeline.py <<'EOF'
import sys
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from graphlib import CycleError, TopologicalSorter

SECONDS = {"checkout": 0.2, "lint": 0.3, "build": 0.6, "test": 1.0, "image": 0.4, "deploy": 0.2}
NEEDS = {"checkout": set(), "lint": {"checkout"}, "build": {"checkout"},
         "test": {"build"}, "image": {"build"}, "deploy": {"lint", "test", "image"}}

def run(name):
    time.sleep(SECONDS[name])
    return name

def main(workers):
    sorter = TopologicalSorter(NEEDS)
    try:
        sorter.prepare()
    except CycleError as error:
        print("cycle:", " -> ".join(error.args[1]))
        return
    start = time.perf_counter()
    with ThreadPoolExecutor(workers) as pool:
        running = set()
        while sorter.is_active():
            running |= {pool.submit(run, name) for name in sorter.get_ready()}
            finished, running = wait(running, return_when=FIRST_COMPLETED)
            for future in finished:
                name = future.result()
                print(f"{time.perf_counter() - start:4.1f} s  finished {name}")
                sorter.done(name)
    print(f"total with {workers} workers: {time.perf_counter() - start:.1f} s")

if "--cycle" in sys.argv:
    NEEDS["checkout"] = {"deploy"}
    main(4)
else:
    main(1)
    main(4)
EOF
python3 pipeline.py
python3 pipeline.py --cycle
```

With one worker the total is the sum of all durations, about 2.7 seconds. With four it is about the critical path, `checkout`, `build`, `test`, `deploy`, or 2.0 seconds. The last command names a cycle.

### Break it

- Make `lint` take 3 seconds. What is the critical path now?
- Make one step raise an exception. Which steps should still run? Add that behaviour.
- Use two workers. Can you find durations where the choice of which ready step to start first changes the total?

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Where it shows up in real systems

- [Terraform](https://developer.hashicorp.com/terraform/internals/graph) builds a dependency graph of resources and walks it, doing independent ones in parallel.
- [systemd](https://man7.org/linux/man-pages/man5/systemd.unit.5.html) orders units using `Before=` and `After=`, which are separate from whether one unit requires another. See [systemd and services](../../Linux/Systemd-Services-Restarts-Timers-and-Resource-Limits.md).
- Build tools such as [Make](https://www.gnu.org/software/make/manual/make.html#How-Make-Works) rebuild a target after its prerequisites.
- CI pipelines that let a job declare what it needs form a DAG.

In a distributed version, a scheduler keeps the waiting counts in durable storage, and workers report completion. Completion messages can arrive twice, so reducing a count must be safe to repeat: record which predecessors have finished, rather than only subtracting one.

## Troubleshooting

| Symptom | Likely cause | What to do |
|---|---|---|
| Order is backwards | Edge direction | Reverse when building the graph |
| Some items missing | Cycle, or unlisted nodes | Compare lengths and report blocked nodes |
| Nothing is ever ready | Every node is on or behind a cycle | Print one cycle |
| Different order each run | Iteration over a set | Sort or use a heap for a stable order |
| Pipeline slower than expected | A long critical path or too few workers | Measure both |
| `KeyError` building the graph | An edge names an unknown node | Validate the input |

## Practice list and interview questions

### Practice problems

Solve each in 25 minutes, saying your reasoning aloud.

1. Course Schedule (medium)
2. Course Schedule II (medium)
3. Find Eventual Safe States (medium)
4. Minimum Height Trees (medium), a related peeling idea
5. Parallel Courses III (hard)
6. Alien Dictionary (hard)

### Interview questions

#### Basic

1. What is a topological order?
2. When does none exist?
3. What is indegree?

#### Intermediate

4. Describe Kahn's algorithm and its cost.
5. How would you find which tasks can run in parallel?
6. How do you make the order deterministic?

#### Senior and staff

7. How would you find why a build pipeline is slow?
8. Design a system that runs millions of dependent jobs.

#### Live problem

9. "Given services and their dependencies, produce a startup plan in waves."

## Answer outlines

### 1. Order

A sequence where every node follows all its predecessors.

### 2. None

When the graph has a cycle.

### 3. Indegree

The number of incoming edges, here the number of unmet prerequisites.

### 4. Kahn

Count, queue the zeros, take and reduce, check all were taken. `O(V + E)`.

### 5. Parallel

Process level by level, or start each task as soon as its count reaches zero.

### 6. Determinism

A heap or sorted input in place of set iteration.

### 7. Slow pipeline

Collect durations, find the critical path, shorten or split steps on it, add parallelism where independent, cache outputs and check whether workers were the limit.

### 8. Job system

Store the graph and the finished predecessors durably, emit ready jobs to a queue, make workers idempotent, handle retries and failures by stopping dependents, detect cycles at submission, partition by workflow and expose state.

### 9. Waves

Confirm edge direction, run the level version, print each wave, report blocked services if there is a cycle and mention health checks before starting the next wave.

## Quick recall

- Fix the edge direction first.
- Zero indegree means ready.
- Shorter output means a cycle.
- Levels give parallel waves.
- Longest timed path is the critical path.
- `graphlib` takes predecessors.

Review these after 1, 3, 7, 21 and 60 days:

1. Write Kahn's algorithm from memory.
2. How do you detect a cycle with it?
3. What does the number of levels mean?
4. Why compare only adjacent words in the alien dictionary?
5. What is the critical path?

## Wrapping up and further reading

Whenever something must wait for something else, draw the arrows, count what each item is waiting for and take the free ones. Write Kahn's algorithm until it is automatic, then add levels and durations.

Further reading:

- [Python: graphlib](https://docs.python.org/3/library/graphlib.html)
- [Terraform: dependency graph](https://developer.hashicorp.com/terraform/internals/graph)
- [GNU Make: how make works](https://www.gnu.org/software/make/manual/make.html#How-Make-Works)
- [systemd.unit manual page](https://man7.org/linux/man-pages/man5/systemd.unit.5.html)
