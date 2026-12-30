---
title: "Design an object storage system"
date: 2026-12-29
tags: system-design, storage, distributed-systems, interview
---

Store trillions of files, from a few bytes to many gigabytes, and lose practically none, while disks and whole servers fail every day. Keeping three copies of everything works, but triples the hardware bill. Is there a better way?

The short answer: separate **metadata** (names and locations) from **data** (the bytes), spread each object across many failure domains using **replication** or **erasure coding**, and keep checking and repairing it in the background.

## Why it matters

It exercises durability, partitioning, consistency and cost in one question.

This builds on [AWS storage](../../AWS/Storage/S3-EBS-EFS-and-Lifecycle.md) and [the distributed cache design](Design-a-Distributed-Cache.md).

## Requirements

- `PUT`, `GET`, `DELETE` and list by prefix.
- Objects are immutable; a new write replaces the object.
- Very high durability; high availability.
- Read after write consistency.
- Large objects uploaded in parts.

### Estimate

100 billion objects of 1 MB average is 100 PB of data. Three copies need 300 PB. Erasure coding with 8 data and 4 parity pieces needs 150 PB. Metadata at 1 KB per object is 100 TB, too much for one machine.

## The high-level design

```mermaid
flowchart LR
    C["Client"] --> API["API gateway: auth, routing"]
    API --> M[("Metadata service, sharded")]
    API --> P["Placement service"]
    API --> D1[("Storage node, zone A")]
    API --> D2[("Storage node, zone B")]
    API --> D3[("Storage node, zone C")]
    R["Repair and scrub"] --> D1
    R --> M
```

### The write path

1. Authenticate and choose where to put the data.
2. Write the pieces to different zones, with checksums.
3. After enough are durably stored, **commit the metadata**.
4. Acknowledge the client.

The object becomes visible at the metadata commit, which gives an all or nothing result. Data written without a commit is garbage collected.

## The deep parts

### Replication or erasure coding

| | Three copies | Erasure coding (8 + 4) |
|---|---|---|
| Storage used | 3 x | 1.5 x |
| Survives | 2 losses | 4 losses |
| Read | From any one copy | Usually data pieces; rebuild if missing |
| Repair | Copy one | Read several pieces and compute |

Common choice: replicate small or hot objects, erasure code large or cold ones. Very small objects are packed together into larger files.

### Metadata

Partition by bucket and key. Partitioning by key range supports ordered listing; hashing spreads load but makes listing harder. Keep it strongly consistent within a partition, using consensus.

### Durability in practice

Disks corrupt data silently. Verify **checksums** on read and by **scrubbing**, repair quickly after a failure and place pieces so that one rack or zone cannot take too many.

### Deletes and versions

Mark first, reclaim later, so that mistakes can be recovered and concurrent readers are not broken.

## Hands-on lab

Goal: lose a piece and rebuild it from parity.

You need Python 3. XOR parity survives one loss. Real systems use Reed-Solomon codes to survive several.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > parity.py <<'EOF'
import hashlib
from functools import reduce

data = b"objects are split into pieces and spread across failure domains!"
k = 4
size = -(-len(data) // k)
pieces = [data[i * size:(i + 1) * size].ljust(size, b"\0") for i in range(k)]

def xor(blocks):
    return bytes(reduce(lambda a, b: a ^ b, column) for column in zip(*blocks))

stored = pieces + [xor(pieces)]
checksums = [hashlib.sha256(p).hexdigest() for p in stored]
print(f"{len(data)} bytes stored as {len(stored)} pieces of {size}: {len(stored) * size / len(data):.2f}x")

def read(shards):
    good = [s if s is not None and hashlib.sha256(s).hexdigest() == c else None
            for s, c in zip(shards, checksums)]
    missing = [i for i, s in enumerate(good) if s is None]
    if len(missing) > 1:
        return f"unrecoverable, missing {missing}"
    if missing:
        good[missing[0]] = xor([s for s in good if s is not None])
    return "ok" if b"".join(good[:k])[:len(data)] == data else "wrong data"

lost = stored.copy(); lost[2] = None
print("one piece lost:     ", read(lost))
corrupt = stored.copy(); corrupt[1] = b"X" + corrupt[1][1:]
print("one piece corrupted:", read(corrupt))
two = lost.copy(); two[0] = None
print("two pieces lost:    ", read(two))
EOF
python3 parity.py
```

Expected: five pieces use 1.25 times the space of the data. Losing or corrupting one is recovered, because the checksum turns corruption into a known loss. Losing two is not recoverable with a single parity piece.

### Break it

- Remove the checksum test and read the corrupted case.
- Calculate the space and tolerance of 6 + 3.
- Place two pieces on one node and see what a node failure does.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Failure handling

| Failure | Effect | Answer |
|---|---|---|
| Disk or node | Pieces missing | Rebuild elsewhere, prioritise most at risk |
| Silent corruption | Bad bytes | Checksums and scrubbing |
| Zone outage | Fewer pieces | Placement across zones |
| Failed upload | Orphan data | Garbage collection |
| Hot object | Node overload | Cache, extra copies |

## Interview questions

### Basic

1. Object or block storage?
2. Why separate metadata from data?

### Intermediate

3. Replication or erasure coding?
4. How does a large upload work?

### Senior and staff

5. How do you give read after write consistency?
6. How do you estimate and improve durability?

### Scenario

7. A whole rack fails. What happens?

## Answer outlines

### 1. Difference

Whole objects through an API against blocks for a file system.

### 2. Separation

They have different sizes, access patterns and consistency needs.

### 3. Choice

Speed and simple repair against space efficiency.

### 4. Upload

Split into parts, upload in parallel, retry parts and commit a list at the end.

### 5. Consistency

Make the metadata commit the point of visibility in a strongly consistent store, and invalidate caches correctly.

### 6. Durability

Model failure and repair rates, and watch for correlated failures; repair faster, spread wider and verify continuously.

### 7. Rack

With correct placement only a few pieces per object are lost, reads continue and repair restores redundancy.

## Quick recall

- Metadata commit makes it visible.
- Spread across failure domains.
- Erasure coding saves space.
- Checksums and scrubbing.
- Repair speed matters.

Review these after 1, 3, 7, 21 and 60 days:

1. Storage for 100 PB with 8 + 4?
2. What happens to uncommitted data?
3. Why scrub?
4. Range or hash partitioning for listing?
5. What makes failures correlated?

## Wrapping up and further reading

Follow one `PUT` and one disk failure through your design. Those two walks cover most follow up questions.

Further reading:

- [Ceph: erasure code](https://docs.ceph.com/en/latest/rados/operations/erasure-code/)
- [Amazon Science: lightweight formal methods in S3](https://www.amazon.science/publications/using-lightweight-formal-methods-to-validate-a-key-value-storage-node-in-amazon-s3)
- [Facebook's f4 warm blob storage (OSDI 2014)](https://www.usenix.org/conference/osdi14/technical-sessions/presentation/muralidhar)
