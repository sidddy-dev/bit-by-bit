---
title: "Consensus, Raft and etcd"
date: 2026-12-29
tags: distributed-systems, consensus, raft, etcd, interview
---

A three node etcd cluster loses one node and carries on. It loses a second and refuses even to save a small change, although one healthy node has all the data. Why is refusing the right thing?

The short answer: **consensus** lets a group agree on a sequence of values despite failures. **Raft** does it by electing a **leader** that copies a log to the others, and an entry counts only when a **majority** stores it. Without a majority, progress would risk two different truths.

## Why it matters

Kubernetes, service discovery and locks rest on it. Interviewers ask about quorums, leader election and cluster sizing.

This builds on [consistency models](Consistency-Models-CAP-and-PACELC.md) and [the Kubernetes control plane](../../Kubernetes/Fundamentals/Kubernetes-Architecture-and-Control-Loops.md).

## The pieces involved

```mermaid
stateDiagram-v2
    Follower --> Candidate: no heartbeat
    Candidate --> Leader: majority of votes
    Candidate --> Follower: sees a leader or newer term
    Leader --> Follower: sees newer term
```

| Term | Meaning |
|---|---|
| Term | A numbered period with at most one leader |
| Log | Ordered list of changes |
| Committed | Stored by a majority, will not be lost |
| Quorum | More than half the members |

### Election

A follower that hears nothing starts an election after a randomised timeout, which reduces split votes. A node votes once per term, and only for a candidate whose log is at least as up to date.

### Replication

The leader appends an entry and sends it to followers. Once a majority has it, the entry is committed and applied. An old leader is recognised by its lower term and steps down.

### Sizes

| Members | Quorum | Failures tolerated |
|---|---|---|
| 3 | 2 | 1 |
| 4 | 3 | 1 |
| 5 | 3 | 2 |

Even sizes add cost without tolerance. More members slow writes. Spread them across three failure domains.

Consensus is for small amounts of critical data, not bulk storage. **Paxos** solves the same problem.

## Hands-on lab

Goal: watch a leader change, then lose quorum.

You need Docker.

```bash
docker network create lab-etcd >/dev/null
image=quay.io/coreos/etcd:v3.5.21
cluster="e1=http://e1:2380,e2=http://e2:2380,e3=http://e3:2380"
for n in e1 e2 e3; do
  docker run -d --name $n --network lab-etcd $image etcd --name $n \
    --listen-client-urls http://0.0.0.0:2379 --advertise-client-urls http://$n:2379 \
    --listen-peer-urls http://0.0.0.0:2380 --initial-advertise-peer-urls http://$n:2380 \
    --initial-cluster "$cluster" >/dev/null
done

ctl() { node=$1; shift; docker exec $node etcdctl --command-timeout=3s "$@"; }
until ctl e1 endpoint health >/dev/null 2>&1; do sleep 1; done

leader() {
  for n in e1 e2 e3; do
    ctl $n endpoint status -w fields 2>/dev/null |
      awk -v n=$n '/"MemberID"/ {id=$3} /"Leader"/ {l=$3} /"RaftTerm"/ {t=$3} END {if (id && id==l) print n, "term", t}'
  done
}
first=$(leader | cut -d' ' -f1)
echo "leader: $(leader)"
ctl $first put colour blue

echo "--- kill the leader"
docker kill $first >/dev/null
sleep 3
echo "leader: $(leader)"
others=$(echo e1 e2 e3 | tr ' ' '\n' | grep -v $first)
a=$(echo "$others" | head -1); b=$(echo "$others" | tail -1)
ctl $a put colour green
ctl $a get colour

echo "--- kill a second node"
docker kill $b >/dev/null
sleep 2
ctl $a put colour red 2>&1 | grep -o 'context deadline exceeded' | head -1
echo "read needing quorum:"; ctl $a get colour 2>&1 | grep -o 'context deadline exceeded' | head -1
echo "local, possibly stale read:"; ctl $a get colour --consistency=s

echo "--- bring one back"
docker start $b >/dev/null
sleep 3
ctl $a put colour red
ctl $a get colour
```

Expected: one node leads. After it is killed, another leads in a higher term and writes continue. With one node left, writes and normal reads time out, while a serializable read still returns the last value. Restoring one node restores service.

### Break it

- Run five members and find how many can fail.
- Pause a leader with `docker pause` and resume it, then check who leads.
- Check what a client sees when it only knows the dead node's address.

### Clean up

```bash
docker rm -f -v e1 e2 e3
docker network rm lab-etcd
```

## Troubleshooting

| Symptom | Likely cause | Check |
|---|---|---|
| Frequent leader changes | Slow disk, loaded node, bad network | Disk sync latency, logs |
| Writes time out | No quorum | Member status |
| Database full | No compaction or defragmentation | Space quota alarms |
| New member will not join | Stale data or wrong cluster settings | Member list |

## Production notes

- Use fast disks and low latency links.
- Back up snapshots and rehearse restore.
- Change one member at a time.
- Monitor leader changes and fsync time.

## Interview questions

### Basic

1. What is consensus?
2. What is a quorum?

### Intermediate

3. How does Raft elect a leader?
4. Why an odd number of members?

### Senior and staff

5. When would you not use consensus?
6. How do you stretch a cluster across regions?

### Scenario

7. Two of three etcd members are lost for good. What do you do?

## Answer outlines

### 1. Consensus

Agreement on values among nodes that may fail.

### 2. Quorum

A majority, so any two overlap.

### 3. Election

Timeout, new term, request votes, majority wins.

### 4. Odd

An extra even member raises the quorum without adding tolerance.

### 5. Not

High volume data or where availability and latency matter more than agreement.

### 6. Regions

Three regions, latency affects every write, place the leader near writers and consider separate clusters.

### 7. Lost

Restore a new cluster from a snapshot, or force a new cluster from the survivor, accepting possible loss, and make sure the old members cannot return.

## Quick recall

- Majority commits.
- Terms rise with elections.
- Three tolerates one.
- No quorum, no writes.
- Back up snapshots.

Review these after 1, 3, 7, 21 and 60 days:

1. Quorum of five?
2. Why randomised timeouts?
3. When is an entry committed?
4. What can still be read without quorum?
5. Why does disk speed matter?

## Wrapping up and further reading

Consensus gives up progress rather than correctness. Size and place the cluster with that in mind.

Further reading:

- [The Raft consensus algorithm](https://raft.github.io)
- [etcd: FAQ](https://etcd.io/docs/v3.5/faq/)
- [etcd: disaster recovery](https://etcd.io/docs/v3.5/op-guide/recovery/)
