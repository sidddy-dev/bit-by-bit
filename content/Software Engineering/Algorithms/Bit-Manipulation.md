---
title: "Bit manipulation"
date: 2026-12-29
tags: algorithms, coding, bits, interview
---

Every number in a list appears twice except one. Find it using constant extra memory. A dictionary of counts works but is not constant. There is a one-line answer, if you think about the bits.

The short answer: integers are rows of bits, and a few operations on them answer questions about all the positions at once. XOR cancels pairs, AND tests and clears, OR sets and shifts move.

## Why it matters

Bit questions are short and test whether you understand how numbers are stored. The same operations appear in permissions, network masks, feature flags and compact data structures.

This builds on [arrays and hashing](Arrays-Strings-and-Hashing.md).

## The pieces involved

```text
a & b     1 where both are 1       test, clear
a | b     1 where either is 1      set
a ^ b     1 where they differ      toggle, cancel
~a        flip all bits            build a clearing mask
a << k    shift left               multiply by 2 to the power k
a >> k    shift right              divide, rounding down
```

### The moves to remember

```text
Is bit i set?                x >> i & 1
Set bit i                    x | (1 << i)
Clear bit i                  x & ~(1 << i)
Toggle bit i                 x ^ (1 << i)
Remove the lowest set bit    x & (x - 1)
Keep only the lowest set bit x & -x
```

Subtracting one turns the lowest 1 into 0 and the zeros below it into ones. ANDing with the original therefore clears exactly that 1.

```mermaid
flowchart LR
    A["x = 101100"] --> B["x - 1 = 101011"]
    B --> C["x & (x - 1) = 101000"]
```

## Negative numbers

Most machines use **two's complement**: `-x` is `~x + 1`, and the top bit means negative. A 32-bit signed integer runs from -2,147,483,648 to 2,147,483,647.

Python integers have no fixed width, and negative numbers behave as if they had endless leading ones. To imitate 32 bits, mask with `0xFFFFFFFF` and convert back:

```python
def to_signed32(x):
    x &= 0xFFFFFFFF
    return x - (1 << 32) if x >> 31 else x
```

## Worked problems

### 1. The single number (easy)

Every value appears twice except one.

```python
def single(values):
    result = 0
    for value in values:
        result ^= value
    return result
```

`a ^ a = 0` and `a ^ 0 = a`, and order does not matter. `O(n)` time, `O(1)` memory.

### 2. Count the set bits (easy)

For a non-negative number:

```python
def count_ones(x):
    count = 0
    while x:
        x &= x - 1
        count += 1
    return count
```

The loop runs once per set bit, not once per bit.

### 3. Power of two (easy)

```python
def is_power_of_two(x):
    return x > 0 and x & (x - 1) == 0
```

### 4. Counting bits for every number up to n (easy)

```python
def bits_up_to(n):
    counts = [0] * (n + 1)
    for i in range(1, n + 1):
        counts[i] = counts[i >> 1] + (i & 1)
    return counts
```

Dropping the last bit gives a smaller number already solved: [dynamic programming](Dynamic-Programming-One-Dimensional.md) on bits.

### 5. Two single numbers (medium)

Every value appears twice except two different ones.

```python
def two_singles(values):
    both = 0
    for value in values:
        both ^= value
    marker = both & -both
    first = 0
    for value in values:
        if value & marker:
            first ^= value
    return first, both ^ first
```

XOR of the two answers is not zero. Any set bit in it separates them into different groups, and pairs stay together.

### 6. All subsets with a mask (medium)

```python
def subsets(items):
    return [
        [item for i, item in enumerate(items) if mask >> i & 1]
        for mask in range(1 << len(items))
    ]
```

Each number from 0 to `2**n - 1` is one subset. This suits small `n`, up to about 20.

### 7. Add without plus (medium)

```python
def add32(a, b):
    mask = 0xFFFFFFFF
    a, b = a & mask, b & mask
    while b:
        a, b = a ^ b, ((a & b) << 1) & mask
    return to_signed32(a)
```

XOR adds without carrying; AND shifted left is the carry. The mask stops Python growing the number forever with negative inputs.

## Common mistakes

### Precedence

Shifts bind looser than `+` and `-`, so `1 << n - 1` is `1 << (n - 1)`, not `(1 << n) - 1`.

Comparisons differ between languages. In C and JavaScript, `x & 1 == 0` means `x & (1 == 0)`. In Python it means `(x & 1) == 0`. Use parentheses and you never have to remember.

### Forgetting negative numbers

`count_ones(-1)` never ends in Python. Mask first.

### Signed shifts

In some languages `>>` copies the sign bit; Java also has `>>>`, which does not.

### Cleverness without need

In real code, clear names beat bit tricks.

## Hands-on lab

Goal: use bits for permissions, network masks and flags.

You need Python 3.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > bits.py <<'EOF'
import ipaddress

mode = 0o754
for who, shift in (("owner", 6), ("group", 3), ("others", 0)):
    part = mode >> shift & 0b111
    print(f"{who:6} {part:03b} read={bool(part & 4)} write={bool(part & 2)} execute={bool(part & 1)}")

address = int(ipaddress.ip_address("192.168.37.200"))
mask = (0xFFFFFFFF << (32 - 20)) & 0xFFFFFFFF
print("mask     ", ipaddress.ip_address(mask))
print("network  ", ipaddress.ip_address(address & mask))
print("broadcast", ipaddress.ip_address((address & mask) | (~mask & 0xFFFFFFFF)))

READ, WRITE, ADMIN = 1, 2, 4
flags = READ | WRITE
print("flags", f"{flags:03b}", "admin?", bool(flags & ADMIN))
flags &= ~WRITE
print("after removing write", f"{flags:03b}")

n = 4
print("1 << n - 1 ->", 1 << n - 1, "| (1 << n) - 1 ->", (1 << n) - 1)
print("-1 as 32 bits:", f"{-1 & 0xFFFFFFFF:032b}")
EOF
python3 bits.py
```

Expected: mode `754` breaks into `rwx`, `r-x`, `r--`. The /20 network of the address is `192.168.32.0` with broadcast `192.168.47.255`. The precedence line prints 8 and 15: the same characters grouped differently.

### Break it

- Check the network result with `ipaddress.ip_network` and `strict=False`.
- Add the setuid bit, `0o4000`, and print whether it is set.
- Call `count_ones(-1)` with a print inside the loop, and stop it with Ctrl+C.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Where it shows up

- [Linux permissions](../../Linux/Permissions-Users-Sudo-and-Capabilities.md) are bit fields.
- [Subnet masks](../../Networking/IP-Addressing-Subnets-NAT-and-Routing.md) are AND operations.
- CPU affinity and signal masks are sets stored as bits.
- Bloom filters and bitmap indexes pack many yes or no answers into words.

## Practice list and interview questions

### Practice problems

1. Single Number I, II, III (easy to medium)
2. Number of 1 Bits (easy)
3. Missing Number (easy)
4. Reverse Bits (easy)
5. Sum of Two Integers (medium)
6. Maximum XOR of Two Numbers in an Array (medium)

### Interview questions

#### Basic

1. What does XOR do?
2. How do you test a bit?

#### Intermediate

3. Explain `x & (x - 1)`.
4. How are negative numbers stored?

#### Senior and staff

5. How would you store which of a billion IDs have been seen?

#### Live problem

6. "Each value appears three times except one. Find it in constant memory."

## Answer outlines

### 1. XOR

Gives 1 where the bits differ; a value XORed with itself is zero.

### 2. Test

Shift and AND with 1.

### 3. Lowest bit

It clears the lowest set bit.

### 4. Negative

Two's complement: invert and add one.

### 5. Billion IDs

A bitmap needs a billion bits, about 125 MB, if IDs are dense. Sparse IDs call for compressed bitmaps, or a Bloom filter if false positives are acceptable.

### 6. Three times

For each of the 32 bit positions, sum that bit over all values and take it modulo 3; rebuild the number and convert to signed.

## Quick recall

- XOR cancels pairs.
- `x & (x - 1)` removes a 1.
- `x & -x` isolates it.
- Parenthesise shifts and comparisons.
- Mask to 32 bits in Python.

Review these after 1, 3, 7, 21 and 60 days:

1. Set, clear and toggle a bit.
2. Test for a power of two.
3. Why does XOR find the single value?
4. Separate two single values.
5. Memory for a billion-bit set?

## Wrapping up and further reading

Write the numbers in binary and work one small example by hand. The pattern usually becomes visible.

Further reading:

- [Python: bitwise operations on integers](https://docs.python.org/3/library/stdtypes.html#bitwise-operations-on-integer-types)
- [Python: operator precedence](https://docs.python.org/3/reference/expressions.html#operator-precedence)
- [cp-algorithms: bit manipulation](https://cp-algorithms.com/algebra/bit-manipulation.html)
