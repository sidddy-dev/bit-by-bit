---
title: "Trees and binary search trees: thinking recursively"
date: 2026-12-29
tags: algorithms, coding, trees, binary search tree, recursion, b-tree, python, go, interview
---

A folder holds files and more folders. An organisation chart has managers with teams under them. A database finds one row among millions in a handful of steps. All of these are trees, and most tree questions can be solved in under ten lines. So why do they feel hard?

The short answer is that you have to trust the recursion. Do not trace every call in your head. Decide what one node needs from its children, what it returns to its parent and what happens when there is no node at all.

## Why it matters

Tree problems are a staple of coding rounds. They test recursion, traversal and careful handling of empty cases. The ideas sit under file systems, document parsers, database indexes and version control.

This builds on [stacks and queues](Stacks-Queues-and-Monotonic-Stacks.md) and [binary search](Binary-Search.md).

## The pieces involved

```mermaid
flowchart TD
    A["8: root"] --> B["3"]
    A --> C["10"]
    B --> D["1: leaf"]
    B --> E["6"]
    C --> F["14: leaf"]
```

| Term | Meaning |
|---|---|
| Root | The top node |
| Child and parent | A node directly below, or above |
| Leaf | A node with no children |
| Subtree | A node and everything under it |
| Height | Nodes on the longest path from the root down |
| Binary tree | At most two children per node |
| Binary search tree | Left subtree holds smaller values, right holds larger |

Every child is itself the root of a smaller tree. That is why recursion fits so naturally.

## Recognising the pattern

| The question says | Think of |
|---|---|
| Height, size, sum, or whether something holds everywhere | Depth first, combine the children |
| Level by level, or nearest to the root | Breadth first with a queue |
| Sorted order from a search tree | In-order traversal |
| A path from the root | Pass state downwards |
| Best path anywhere | Return one thing, record another |
| Ancestors | Report upwards what each side found |

```mermaid
flowchart TD
    Q["Tree question"] --> L{"Is it about levels or the shortest distance from the root?"}
    L -->|Yes| B["Breadth first search"]
    L -->|No| D{"Does a node need information from above or below?"}
    D -->|Above| P["Pass it as an argument"]
    D -->|Below| R["Return it from the recursive call"]
```

## Reusable templates

### The node, and a builder for tests

```python
from collections import deque

class Node:
    def __init__(self, value, left=None, right=None):
        self.value, self.left, self.right = value, left, right

def build(values):
    """Build from level order. None means there is no child there."""
    if not values:
        return None
    root = Node(values[0])
    queue, i = deque([root]), 1
    while queue and i < len(values):
        node = queue.popleft()
        for side in ("left", "right"):
            if i < len(values) and values[i] is not None:
                child = Node(values[i])
                setattr(node, side, child)
                queue.append(child)
            i += 1
    return root
```

### Depth first: three moments to act

```python
def traversals(root):
    before, between, after = [], [], []

    def visit(node):
        if node:
            before.append(node.value)   # pre-order
            visit(node.left)
            between.append(node.value)  # in-order
            visit(node.right)
            after.append(node.value)    # post-order

    visit(root)
    return before, between, after

print(traversals(build([2, 1, 3])))  # ([2, 1, 3], [1, 2, 3], [1, 3, 2])
```

| Order | When the node is handled | Typical use |
|---|---|---|
| Pre-order | Before its children | Copying or saving a tree |
| In-order | Between them | Sorted values from a search tree |
| Post-order | After them | Sizes, heights, deleting |

### Without recursion

Use your own stack when the tree may be deep.

```python
def inorder_without_recursion(root):
    result, stack, node = [], [], root
    while node or stack:
        while node:
            stack.append(node)
            node = node.left
        node = stack.pop()
        result.append(node.value)
        node = node.right
    return result
```

## Binary search trees and balance

In a search tree, one comparison rules out a whole subtree.

```python
def contains(root, target):
    while root and root.value != target:
        root = root.left if target < root.value else root.right
    return root is not None

def insert(root, value):
    if root is None:
        return Node(value)
    if value < root.value:
        root.left = insert(root.left, value)
    elif value > root.value:
        root.right = insert(root.right, value)
    return root
```

This version ignores duplicates. Ask what should happen to them.

Cost is proportional to the height. A balanced tree of a million nodes has a height near 20. Insert the same values in sorted order and you get a chain a million long, no better than a list.

```mermaid
flowchart LR
    subgraph bad["Sorted inserts: a chain"]
        A["1"] --> B["2"] --> C["3"] --> D["4"]
    end
    subgraph good["Balanced"]
        E["2"] --> F["1"]
        E --> G["3"]
        G --> H["4"]
    end
```

Self-balancing trees, such as AVL and red-black trees, rotate nodes to keep the height near `log n`. You are rarely asked to write one. Know why they exist.

Deleting a node with two children takes one extra idea: replace its value with the next larger one, the smallest in its right subtree, then delete that node.

## Worked problems

### 1. Maximum depth (easy)

```python
def max_depth(node):
    if node is None:
        return 0
    return 1 + max(max_depth(node.left), max_depth(node.right))
```

Cost: `O(n)` time, and `O(h)` stack for height `h`. Edge cases: an empty tree and a single node. In Go:

```go
type TreeNode struct {
	Value       int
	Left, Right *TreeNode
}

func maxDepth(node *TreeNode) int {
	if node == nil {
		return 0
	}
	return 1 + max(maxDepth(node.Left), maxDepth(node.Right))
}
```

### 2. Level by level (medium)

```python
def level_order(root):
    levels, queue = [], deque([root] if root else [])
    while queue:
        level = []
        for _ in range(len(queue)):
            node = queue.popleft()
            level.append(node.value)
            queue.extend(child for child in (node.left, node.right) if child)
        levels.append(level)
    return levels
```

Reading `len(queue)` before the inner loop fixes how many nodes belong to this level. Cost: `O(n)` time and space.

### 3. Is it a valid search tree? (medium)

Checking each node against its own children is not enough. Every node must fit a range set by all its ancestors.

```python
def is_bst(node, low=float("-inf"), high=float("inf")):
    if node is None:
        return True
    if not low < node.value < high:
        return False
    return is_bst(node.left, low, node.value) and is_bst(node.right, node.value, high)
```

In Go, pointers express "no limit" without magic numbers:

```go
func isBST(node *TreeNode, low, high *int) bool {
	if node == nil {
		return true
	}
	if (low != nil && node.Value <= *low) || (high != nil && node.Value >= *high) {
		return false
	}
	return isBST(node.Left, low, &node.Value) && isBST(node.Right, &node.Value, high)
}
```

Cost: `O(n)`. Edge cases: duplicates, here treated as invalid, and the largest and smallest integers.

### 4. Lowest common ancestor (medium)

Find the deepest node that has both values under it, or is one of them.

```python
def lowest_common_ancestor(node, a, b):
    if node is None or node.value in (a, b):
        return node
    left = lowest_common_ancestor(node.left, a, b)
    right = lowest_common_ancestor(node.right, a, b)
    if left and right:
        return node
    return left or right
```

If each side reports one of the values, this node is where they meet. Cost: `O(n)`. It assumes values are unique and both are present. Ask. In a search tree you can do it in `O(h)` by walking down until the values fall on different sides.

### 5. Maximum path sum (hard)

A path may start and end anywhere, and values may be negative.

```python
def max_path_sum(root):
    best = float("-inf")

    def gain(node):
        nonlocal best
        if node is None:
            return 0
        left = max(gain(node.left), 0)
        right = max(gain(node.right), 0)
        best = max(best, node.value + left + right)  # path bending here
        return node.value + max(left, right)         # path continuing upward

    gain(root)
    return best

print(max_path_sum(build([-10, 9, 20, None, None, 15, 7])))  # 42
```

A path can bend at a node, using both sides, but a parent can extend only one side. That is why the function records one value and returns another. A negative branch is worth leaving out. Cost: `O(n)`. At least one node must exist.

```mermaid
flowchart TD
    N["At each node"] --> B["Record: node plus both useful sides"]
    N --> R["Return: node plus the better side"]
```

## Common mistakes

### No empty case

Wrong: reading `node.left` before checking `node`. Right: handle `None` first.

### Checking only the children in a search tree

A value deep in the left subtree can still be larger than the root.

### Confusing height conventions

Some count nodes, others count edges. State which.

### Forgetting the recursion limit

A chain of a few thousand nodes raises `RecursionError` in Python. Use a stack for deep trees.

### Sharing state between test cases

A default list or a module level `best` carries results over. Create it inside the function.

### Claiming `O(log n)` for any search tree

That holds only when it is balanced.

## Hands-on lab

Goal: catch a validation bug with random trees, see balance matter and watch a database use a tree.

You need Python 3, which includes SQLite. Nothing is installed or changed.

### Break it

This looks reasonable and passes the obvious test. Save as `bug_hunt.py`:

```python
import random

class Node:
    def __init__(self, value, left=None, right=None):
        self.value, self.left, self.right = value, left, right

def buggy(node):
    if node is None:
        return True
    if node.left and node.left.value >= node.value:
        return False
    if node.right and node.right.value <= node.value:
        return False
    return buggy(node.left) and buggy(node.right)

def inorder(node):
    return inorder(node.left) + [node.value] + inorder(node.right) if node else []

def brute(node):
    values = inorder(node)
    return all(a < b for a, b in zip(values, values[1:]))

def show(node):
    return "." if node is None else f"{node.value}({show(node.left)} {show(node.right)})"

def random_tree(size):
    if size == 0:
        return None
    left = random.randint(0, size - 1)
    return Node(random.randint(1, 9), random_tree(left), random_tree(size - 1 - left))

print("obvious test:", buggy(Node(2, Node(1), Node(3))))

random.seed(1)
for trial in range(10_000):
    tree = random_tree(random.randint(1, 4))
    if buggy(tree) != brute(tree):
        print("trial", trial, show(tree), "got", buggy(tree), "want", brute(tree))
        break
```

Run `python3 bug_hunt.py`. The output prints each node followed by its two children. Draw the failing tree, find the value that breaks the rule and fix the function.

### Balance matters

Save as `balance.py`:

```python
import random
import time

def build(values):
    tree = {}  # value -> [left, right]
    root = None
    for value in values:
        if root is None:
            root, tree[value] = value, [None, None]
            continue
        current = root
        while True:
            side = 0 if value < current else 1
            if tree[current][side] is None:
                tree[current][side], tree[value] = value, [None, None]
                break
            current = tree[current][side]
    return root, tree

def height(root, tree):
    best, stack = 0, [(root, 1)]
    while stack:
        value, depth = stack.pop()
        best = max(best, depth)
        stack += [(child, depth + 1) for child in tree[value] if child is not None]
    return best

values = list(range(5_000))
shuffled = values[:]
random.seed(1)
random.shuffle(shuffled)
for name, order in (("sorted", values), ("shuffled", shuffled)):
    start = time.perf_counter()
    root, tree = build(order)
    print(f"{name:<9} height {height(root, tree):>5}  built in {time.perf_counter() - start:.3f}s")
```

Guess both heights before running it.

### A tree in a database

Save as `index_plan.py`:

```python
import sqlite3
import time

db = sqlite3.connect(":memory:")
db.execute("CREATE TABLE events (id INTEGER PRIMARY KEY, user INTEGER)")
db.executemany("INSERT INTO events (user) VALUES (?)", ((n % 100_000,) for n in range(1_000_000)))
query = "SELECT COUNT(*) FROM events WHERE user = 4242"

def measure(label):
    plan = db.execute("EXPLAIN QUERY PLAN " + query).fetchall()[0][3]
    start = time.perf_counter()
    count = db.execute(query).fetchone()[0]
    print(f"{label:<14} {count} rows  {time.perf_counter() - start:.5f}s  {plan}")

measure("without index")
db.execute("CREATE INDEX events_user ON events (user)")
measure("with index")
```

Expected: the plan changes from scanning the table to searching an index, which SQLite stores as a B-tree, and the time falls sharply.

### Cleanup

Delete the three files.

## A real incident: PostgreSQL indexes with missing entries

The PostgreSQL project announced version 14.4 in June 2022.

What happened: two commands, `CREATE INDEX CONCURRENTLY` and `REINDEX CONCURRENTLY`, could build indexes with missing entries in PostgreSQL 14. These commands build an index while the table stays in use.

Effect: the data was still in the table, but a query that used the index could fail to find some rows. No error was raised, which is what makes it serious. B-tree is the default index type.

```mermaid
flowchart LR
    T["Table: the row exists"] --> I["Index: the entry is missing"]
    I --> Q["Query through the index finds nothing"]
```

Response: the project released 14.4 with a fix. It advised checking B-tree indexes with `pg_amcheck --heapallindexed` and rebuilding affected ones with `REINDEX CONCURRENTLY` after upgrading.

Lessons:

- A search structure is only right if its contents and ordering are right. A broken one gives wrong answers quietly.
- Check structures against the source of truth, not only against themselves.
- Online rebuilds under concurrent writes are hard. Test them, and keep up with patch releases.

Source: [PostgreSQL 14.4 release announcement](https://www.postgresql.org/about/news/postgresql-144-released-2470/).

## Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| `NoneType` has no attribute | Missing empty case | First line of the function |
| `RecursionError` | Very deep tree or no base case | Height, explicit stack |
| Valid test fails for search tree | Only children compared | Pass low and high limits |
| Levels mixed together | Queue length read inside the loop | Fix the count before looping |
| Path sum too high | Both sides returned upward | Return only one side |
| Search suddenly slow | Unbalanced tree | Height against `log n` |

## At scale

### Trees that live on disk

A binary tree needs many separate reads, one per level. Databases use B-trees, where each node is a whole page holding many keys, so even huge tables need only a few reads.

### Write-heavy storage

Log-structured merge trees buffer writes in memory and merge sorted files later. Writes become cheap, and reads may have to look in several places.

| Structure | Good at | Weak at |
|---|---|---|
| Hash table | Exact lookup | Ranges and order |
| Balanced binary tree | Ordered data in memory | Many small memory reads |
| B-tree | Reads and ranges on disk | Updating pages in place |
| LSM tree | Heavy writes | Reads and background merging |

### Trees of hashes

A Merkle tree labels each node with a hash of its children. Two copies compare the root, then follow only the branches that differ. Git uses related ideas, and so do systems that check replicas.

## Practice list and interview questions

### Practice problems

| Problem | Level | Idea |
|---|---|---|
| Maximum Depth of Binary Tree | Easy | Combine children |
| Invert Binary Tree | Easy | Swap, then recurse |
| Same Tree | Easy | Compare in step |
| Binary Tree Level Order Traversal | Medium | Queue |
| Validate Binary Search Tree | Medium | Ranges |
| Kth Smallest Element in a BST | Medium | In-order, stop early |
| Lowest Common Ancestor | Medium | Report upwards |
| Binary Tree Right Side View | Medium | Last on each level |
| Construct Tree from Preorder and Inorder | Medium | Split at the root |
| Serialize and Deserialize Binary Tree | Hard | Pre-order with empty markers |
| Binary Tree Maximum Path Sum | Hard | Record one, return another |

### Interview questions

#### Basic

1. Name the three depth first orders and one use for each.
2. Find the height of a binary tree.
   - Follow-up: without recursion.

#### Intermediate

3. Check whether a tree is a valid search tree.
   - Follow-up: why is checking the children insufficient?
4. Find the kth smallest value in a search tree.
   - Follow-up: what if you ask often and the tree changes?
5. Save a tree to text and load it back.

#### Senior and staff

6. Why do databases use B-trees?
7. Two replicas hold a billion records. How do you find the differences cheaply?
8. When would you choose a hash table over a tree?

#### Live problem

9. "Compute the total size of every directory in a very large file system." Describe the approach.

## Answer outlines

### 1. Orders

Pre-order for copying, in-order for sorted output, post-order for totals that need the children first.

### 2. Height

One plus the larger child height, zero for empty. Without recursion, use a stack of node and depth, or count levels with a queue.

### 3. Valid search tree

Pass the allowed range down, or check that in-order values strictly increase. A grandchild can satisfy its parent and break an ancestor's rule.

### 4. Kth smallest

In-order with a counter, `O(h + k)`. For frequent queries, store the size of each subtree and walk down in `O(h)`.

### 5. Serialise

Pre-order with a marker for missing children, then rebuild by reading in the same order.

### 6. B-trees

Each disk read brings a page, so wide nodes make a shallow tree and few reads.

### 7. Replica differences

Build hash trees over key ranges, compare from the root and descend only where hashes differ, keeping in mind data that is still changing.

### 8. Hash or tree

A hash table for exact lookup. A tree when you need order, ranges or nearest values.

### 9. Directory sizes

Post-order: a directory's size is its files plus its children's totals. Use an explicit stack, avoid following symbolic link loops, count hard linked files once, handle permission errors and parallelise across top level directories.

## Quick recall

- Base case first.
- Decide what goes down and what comes up.
- In-order of a search tree is sorted.
- Validate with ranges.
- Queue for levels.
- Cost follows height, and balance controls height.

Review these after 1, 3, 7, 21 and 60 days:

1. Which order handles a node after its children?
2. What is the height of a chain of `n` nodes?
3. Why is the range check needed?
4. How do you separate levels in breadth first search?
5. What does the maximum path function return, and what does it record?
6. Why are B-tree nodes wide?
7. Why was the PostgreSQL bug dangerous?

## Wrapping up and further reading

Write the empty case, then ask what you want from each child, and assume you get it. When the tree is a search tree, use the ordering. When it lives on disk, think in pages rather than nodes.

Further reading:

- [Python documentation: recursion limit](https://docs.python.org/3/library/sys.html#sys.setrecursionlimit)
- [SQLite: query planning](https://www.sqlite.org/queryplanner.html)
- [PostgreSQL: B-tree indexes](https://www.postgresql.org/docs/current/btree.html)
- [PostgreSQL 14.4 release announcement](https://www.postgresql.org/about/news/postgresql-144-released-2470/)
