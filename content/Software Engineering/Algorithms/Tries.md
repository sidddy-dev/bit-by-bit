---
title: "Tries: searching by prefix"
date: 2026-12-29
tags: algorithms, coding, trie, prefix, interview
---

You type `kub` and a shell offers every command that starts with it. A router holds hundreds of thousands of routes and must find the most specific one for each packet. Comparing against every entry would be far too slow. How is it done?

The short answer is a trie, a tree that stores strings one character at a time, so that words with the same beginning share the same path. The cost of a lookup then depends on the length of what you search for, not on how many words are stored.

## Why it matters

Tries appear in coding rounds as "implement autocomplete", "search with wildcards" or "find many words in a grid". For infrastructure roles, the same idea sits behind IP routing and URL routers, which makes a good link to mention.

This builds on [trees](Trees-and-Binary-Search-Trees.md), [hashing](Arrays-Strings-and-Hashing.md) and [heaps](Heaps-and-Priority-Queues.md).

## The pieces involved

Here the trie stores `car`, `cart`, `cat` and `dog`. A double circle marks the end of a word.

```mermaid
flowchart TD
    R["root"] --> C["c"]
    R --> D["d"]
    C --> CA["a"]
    CA --> CAR((("r")))
    CA --> CAT((("t")))
    CAR --> CART((("t")))
    D --> DO["o"]
    DO --> DOG((("g")))
```

- Each edge is one character, and the path from the root spells a prefix.
- A node needs a flag saying whether a word **ends** there. `car` is a word inside the path to `cart`.
- `ca` is a prefix but not a word.

For a word of length `L`:

| Operation | Time |
|---|---|
| Insert | `O(L)` |
| Exact search | `O(L)` |
| Is any word starting with this prefix? | `O(L)` |
| List all words with a prefix | `O(L)` plus the size of that subtree |
| Space | Up to the total number of characters stored |

The weakness is memory: every node is a separate object with its own table of children.

## Recognising the pattern

| The problem says | Think of |
|---|---|
| Starts with, prefix, autocomplete | A trie, or a sorted list with binary search |
| Match with `.` or `?` wildcards | A trie with depth first search |
| Find many words in a grid or stream | A trie, to search for all of them at once |
| Most specific matching prefix | A trie, keeping the last match on the way down |
| Largest XOR of two numbers | A trie over bits |
| Only exact lookups | A hash set, not a trie |

## Reusable templates

### A trie with insert, search, count and delete

Each node counts the words passing through it, which answers prefix counts at once and tells deletion what to prune.

```python
class Node:
    def __init__(self):
        self.children = {}
        self.is_word = False
        self.passing = 0  # words whose path goes through here

class Trie:
    def __init__(self):
        self.root = Node()

    def insert(self, word):
        if self.search(word):
            return
        node = self.root
        node.passing += 1
        for character in word:
            node = node.children.setdefault(character, Node())
            node.passing += 1
        node.is_word = True

    def _walk(self, prefix):
        node = self.root
        for character in prefix:
            node = node.children.get(character)
            if node is None:
                return None
        return node

    def search(self, word):
        node = self._walk(word)
        return node is not None and node.is_word

    def count_prefix(self, prefix):
        node = self._walk(prefix)
        return node.passing if node else 0

    def starts_with(self, prefix):
        return self.count_prefix(prefix) > 0

    def delete(self, word):
        if not self.search(word):
            return False
        node = self.root
        node.passing -= 1
        for character in word:
            child = node.children[character]
            child.passing -= 1
            if child.passing == 0:
                del node.children[character]
                return True
            node = child
        node.is_word = False
        return True
```

### The short form

In an interview, nested dictionaries are quicker to write. The key `None` marks the end of a word, and cannot clash with a character.

```python
def build(words):
    root = {}
    for word in words:
        node = root
        for character in word:
            node = node.setdefault(character, {})
        node[None] = word
    return root
```

Storing the whole word at the end saves rebuilding it during a search. The problems below use this form.

### Go

```go
package main

import "fmt"

type Node struct {
	children map[rune]*Node
	isWord   bool
}

func NewNode() *Node {
	return &Node{children: map[rune]*Node{}}
}

func (n *Node) Insert(word string) {
	for _, character := range word {
		next := n.children[character]
		if next == nil {
			next = NewNode()
			n.children[character] = next
		}
		n = next
	}
	n.isWord = true
}

func (n *Node) walk(prefix string) *Node {
	for _, character := range prefix {
		if n = n.children[character]; n == nil {
			return nil
		}
	}
	return n
}

func (n *Node) Search(word string) bool {
	node := n.walk(word)
	return node != nil && node.isWord
}

func (n *Node) StartsWith(prefix string) bool {
	node := n.walk(prefix)
	return node != nil && (node.isWord || len(node.children) > 0)
}

func main() {
	root := NewNode()
	for _, word := range []string{"car", "cart", "cat", "dog"} {
		root.Insert(word)
	}
	fmt.Println(root.Search("car"), root.Search("ca"), root.StartsWith("ca"))
}
```

It prints `true false true`. For lowercase letters only, a fixed array of 26 children is faster than a map and uses more memory in sparse nodes.

## Worked problems

### 1. Implement a trie (medium)

This is the template above: insert, search and `starts_with`. Say the cost of each, and ask which characters are allowed.

### 2. Search with wildcards (medium)

`.` matches any one character.

```python
def search_pattern(root, pattern):
    def visit(node, i):
        if i == len(pattern):
            return None in node
        character = pattern[i]
        if character != ".":
            return character in node and visit(node[character], i + 1)
        return any(
            visit(child, i + 1) for key, child in node.items() if key is not None
        )

    return visit(root, 0)
```

With no wildcards it is `O(L)`. With many, it can visit every node at depth `L`.

### 3. Longest prefix match (medium)

Given routes, return the next hop of the most specific one containing an address. Walk the address bit by bit and remember the last route passed.

```python
import ipaddress

class RouteTable:
    def __init__(self):
        self.root = {}

    def add(self, cidr, next_hop):
        network = ipaddress.ip_network(cidr)
        bits = format(int(network.network_address), "032b")
        node = self.root
        for bit in bits[: network.prefixlen]:
            node = node.setdefault(bit, {})
        node["hop"] = next_hop

    def lookup(self, address):
        node, best = self.root, None
        for bit in format(int(ipaddress.IPv4Address(address)), "032b"):
            best = node.get("hop", best)
            node = node.get(bit)
            if node is None:
                return best
        return node.get("hop", best)
```

At most 32 steps for IPv4, however many routes there are. A `/0` route is stored at the root and acts as the default. See [routing and longest prefix match](../../Networking/IP-Addressing-Subnets-NAT-and-Routing.md).

### 4. Top K suggestions (medium)

Return the `k` most frequent words with a prefix, ties in alphabetical order. `counts` maps each word to its frequency.

```python
import heapq

def suggest(root, counts, prefix, k):
    node = root
    for character in prefix:
        node = node.get(character)
        if node is None:
            return []
    found, stack = [], [node]
    while stack:
        for key, value in stack.pop().items():
            if key is None:
                found.append(value)
            else:
                stack.append(value)
    return heapq.nsmallest(k, found, key=lambda word: (-counts[word], word))
```

A short prefix can have a huge subtree. A real autocomplete stores the best few suggestions at each node, so a query is `O(L)`, at the cost of memory and of work when frequencies change.

### 5. Find many words in a grid (hard)

Words are made of adjacent cells, using each cell once per word. Searching once per word repeats work. Put all words in a trie and walk the grid once, abandoning a path as soon as no word starts that way.

```python
def find_words(board, words):
    root = build(words)
    rows = len(board)
    columns = len(board[0]) if board else 0
    found = []

    def visit(row, column, parent):
        character = board[row][column]
        node = parent.get(character)
        if node is None:
            return
        word = node.pop(None, None)  # report each word once
        if word is not None:
            found.append(word)
        board[row][column] = "#"
        for r, c in ((row + 1, column), (row - 1, column),
                     (row, column + 1), (row, column - 1)):
            if 0 <= r < rows and 0 <= c < columns:
                visit(r, c, node)
        board[row][column] = character
        if not node:
            del parent[character]  # nothing left to find down here

    for row in range(rows):
        for column in range(columns):
            visit(row, column, root)
    return found
```

It assumes non-empty words and that `#` appears in none of them. The pruning at the end removes finished branches, so later cells do less work. The board is changed during the search and restored afterwards.

## Trie or something else?

| Structure | Good | Bad |
|---|---|---|
| Hash set | Fast exact lookup, simple | No prefix queries |
| Sorted list and binary search | Prefix queries, little memory | Slow inserts |
| Trie | Prefix walks, wildcards, frequent updates | Memory heavy |
| Radix tree | Merges single-child chains, so fewer nodes | More complex to change |

Mentioning the sorted list is a strong move. For a fixed dictionary it is often the better choice, as the lab shows.

## Common mistakes

### No end of word marker

Then `ca` looks like a word because `car` exists.

### Deleting too much

Removing `car` must not remove `cart`.

### Using a character as the end marker

A marker such as `"$"` breaks if the input can contain it.

### Building a trie for exact matches

A set does the job with less memory and code.

### Forgetting to restore the grid

In grid searches, undo your mark on the way back.

## Hands-on lab

Goal: compare a trie with two simpler choices. You need Python 3.

```bash
LAB=$(mktemp -d)
cd "$LAB"
```

### Step 1: memory and speed

```bash
cat > compare.py <<'EOF'
import bisect
import random
import string
import time
import tracemalloc

rng = random.Random(1)
raw = sorted({
    "".join(rng.choices(string.ascii_lowercase, k=rng.randint(3, 10)))
    for _ in range(100_000)
})
prefixes = [rng.choice(raw)[:3] for _ in range(200)]

def build_list():
    return [word.encode().decode() for word in raw]  # fresh copies

def build_trie():
    root = {}
    for word in raw:
        node = root
        for character in word:
            node = node.setdefault(character, {})
            node[0] = node.get(0, 0) + 1  # words below
    return root

def measure(build):
    tracemalloc.start()
    built = build()
    size = tracemalloc.get_traced_memory()[0]
    tracemalloc.stop()
    return built, size / 1e6

words, list_size = measure(build_list)
trie, trie_size = measure(build_trie)
print(f"words {len(words)}: sorted list {list_size:.1f} MB, trie {trie_size:.1f} MB")

def scan(prefix):
    return sum(word.startswith(prefix) for word in words)

def binary(prefix):
    low = bisect.bisect_left(words, prefix)
    return bisect.bisect_left(words, prefix + "\U0010ffff", low) - low

def walk(prefix):
    node = trie
    for character in prefix:
        node = node.get(character)
        if node is None:
            return 0
    return node[0]

expected = [scan(p) for p in prefixes]
for name, count in (("scan", scan), ("binary search", binary), ("trie", walk)):
    start = time.perf_counter()
    result = [count(p) for p in prefixes]
    elapsed = (time.perf_counter() - start) / len(prefixes)
    assert result == expected
    print(f"{name:<13} {elapsed * 1e6:10.2f} microseconds per prefix count")
EOF
python3 compare.py
```

One run printed:

```text
words 96324: sorted list 5.4 MB, trie 82.4 MB
scan             1973.27 microseconds per prefix count
binary search       0.56 microseconds per prefix count
trie                1.18 microseconds per prefix count
```

Both structures beat scanning by more than a thousand times. The trie used about 15 times the memory of the sorted list, and was slower. A compact trie in C or Go would do much better than Python dictionaries, but the lesson holds: measure before choosing a trie.

### Step 2: routes

```bash
cat > routes.py <<'EOF'
import ipaddress

routes = {"0.0.0.0/0": "internet", "10.0.0.0/8": "corp",
          "10.1.0.0/16": "region-a", "10.1.2.0/24": "rack-7"}

def lookup(address):
    ip = ipaddress.ip_address(address)
    matches = [ipaddress.ip_network(c) for c in routes if ip in ipaddress.ip_network(c)]
    best = max(matches, key=lambda network: network.prefixlen)
    return f"{routes[str(best)]} via {best}, out of {len(matches)} matches"

for address in ("10.1.2.3", "10.1.9.9", "10.9.9.9", "8.8.8.8"):
    print(f"{address:<10} {lookup(address)}")
EOF
python3 routes.py
```

This scans every route, which is fine for four. It gives `rack-7`, `region-a`, `corp` and `internet`. Now replace `lookup` with the `RouteTable` class from problem 3 and check that you get the same next hops.

### Break it

- In step 1, use prefixes of length 1 and of length 8. Which timings change, and why?
- Remove `node[0]` and count words by walking the whole subtree. How slow is a one letter prefix?
- In step 2, delete the `0.0.0.0/0` route. What should a lookup of `8.8.8.8` return?

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Where tries run in real systems

- The Linux kernel's IPv4 route lookup is based on an **LPC-trie**, a compressed trie that skips single paths and widens busy nodes.
- The Go web router `httprouter` uses a radix tree, where paths with a common prefix share nodes.
- Go's standard `net/http` router matches requests with a tree that branches on host, then method, then path segment. It is a trie whose steps are whole segments, not characters.

Compression matters in real systems: a plain trie over bits or characters wastes many nodes that have only one child.

## Troubleshooting

| Symptom | Likely cause | What to do |
|---|---|---|
| Prefix reported as a word | Missing end flag | Set and check it |
| Deleting one word loses others | Pruning a shared node | Prune only when no word passes through |
| Memory very high | One object per character | Use a sorted list or a compressed trie |
| `RecursionError` | Very long words | Use a loop or an explicit stack |
| Grid search too slow | No pruning | Remove found words and empty branches |
| Wrong route chosen | Returning the first match | Keep going and keep the last |

## At scale

- Keep the best few suggestions at each node, and rebuild them offline from search logs.
- Split the dictionary by prefix across servers, watching for popular letters that make hot shards.
- Cache answers for short prefixes, which are asked most and cost most.
- Publish a new read-only trie and switch to it, instead of locking a shared one for updates.
- Do not suggest private or harmful queries: filter before building.

## Practice list and interview questions

### Practice problems

Solve each in 25 minutes, saying your reasoning aloud.

1. Implement Trie (medium)
2. Design Add and Search Words Data Structure (medium)
3. Replace Words (medium)
4. Longest Common Prefix (easy), with and without a trie
5. Search Suggestions System (medium)
6. Maximum XOR of Two Numbers in an Array (medium)
7. Word Search II (hard)

### Interview questions

#### Basic

1. What does a trie store that a hash set does not?
2. Why is an end of word flag needed?
3. What is the cost of a search?

#### Intermediate

4. How would you delete a word?
5. Trie or sorted array for autocomplete?
6. How does longest prefix match work in a trie?

#### Senior and staff

7. Design autocomplete for a search box with millions of users.
8. How would you reduce a trie's memory?

#### Live problem

9. "Given a list of blocked URL path prefixes, decide quickly whether a request is blocked."

## Answer outlines

### 1. Over a hash set

The shared structure of prefixes, so prefix, wildcard and ordered walks are possible.

### 2. End flag

Words can be prefixes of other words.

### 3. Cost

`O(L)` for length `L`, independent of the number of words, assuming constant time child lookup.

### 4. Delete

Confirm it exists, unmark the end and remove nodes that no other word uses, tracked with a count or on the way back up.

### 5. Autocomplete

A sorted array for a fixed dictionary and low memory. A trie for frequent updates or cached suggestions per node.

### 6. Longest prefix

Walk bit by bit, remember the last node with a route and return it when the path ends.

### 7. Search box

Ask about size, latency, freshness and languages. Separate offline ranking from online serving, precompute top suggestions per prefix, shard and replicate, cache short prefixes, debounce on the client and filter unsafe entries.

### 8. Memory

Merge single-child chains into a radix tree, use arrays or compact maps as fits the density, share common endings in a DAWG for fixed sets or use a sorted array.

### 9. Blocked paths

Ask whether `/admin` should block `/administrator`. Split the path into segments, store prefixes in a trie of segments and block when the walk reaches a marked node. Normalise the path first, so `//`, `..` and encoding cannot bypass it.

## Quick recall

- Shared prefixes share nodes.
- Cost depends on word length.
- Mark where words end.
- Count words through a node to count prefixes and delete safely.
- Longest match: keep the last one seen.
- A sorted list often beats a trie on memory.

Review these after 1, 3, 7, 21 and 60 days:

1. Write `insert` and `search` from memory.
2. How do you search with a wildcard?
3. Why is `None` a safe end marker?
4. What makes the grid search fast?
5. When is a trie the wrong choice?
6. What is a radix tree?

## Wrapping up and further reading

Reach for a trie when the question is about beginnings: prefixes, the most specific match or many words at once. Then say what it costs in memory and name the simpler option. Write the short form and problem 3 from memory.

Further reading:

- [Linux kernel: IPv4 LPC-trie source](https://github.com/torvalds/linux/blob/master/net/ipv4/fib_trie.c)
- [httprouter: how the radix tree works](https://github.com/julienschmidt/httprouter#how-does-it-work)
- [Go net/http routing tree source](https://github.com/golang/go/blob/master/src/net/http/routing_tree.go)
- [Python bisect documentation](https://docs.python.org/3/library/bisect.html)
