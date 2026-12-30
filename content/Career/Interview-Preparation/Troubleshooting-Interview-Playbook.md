---
title: "Troubleshooting interview playbook"
date: 2026-12-29
tags: interview, troubleshooting, linux, sre, preparation
---

"A server's disk is full, but adding up the files gives only a fraction of it. Go." The clock is running and you have several ideas at once. How do you proceed so the interviewer can follow?

The short answer: **clarify** the symptom and impact, **scope** it, state **hypotheses**, run the cheapest check that separates them, **mitigate**, verify and say how you would prevent it. Speak the whole time.

## Why it matters

In this round the path counts as much as the answer. A calm method earns marks even when you do not reach the cause.

This builds on the [Linux](../../Linux/Linux-Troubleshooting-Playbook.md), [network](../../Networking/Network-Debugging-ping-mtr-ss-tcpdump-and-curl-Timing.md) and [Kubernetes](../../Kubernetes/Troubleshooting/Troubleshooting-Playbook.md) playbooks.

## The method

```mermaid
flowchart TD
    A["Clarify: what, who, since when, what changed"] --> B["Scope: one or many, where"]
    B --> C["Hypotheses"]
    C --> D["Cheapest check that splits them"]
    D -->|ruled out| C
    D -->|found| E["Mitigate"]
    E --> F["Verify and prevent"]
```

### Say it like this

- "Before touching anything, I want to know the impact and what changed."
- "I have two theories. This command tells them apart."
- "I expect to see X. If I see Y, I was wrong."
- "The risk of this fix is..."

### Split the problem

By layer (client, network, load balancer, application, dependency), by resource (CPU, memory, disk, network: utilisation, saturation, errors) or by time (what changed just before).

## Practice scenarios

Answer aloud before reading the outline.

| Scenario | First checks | Likely direction |
|---|---|---|
| Disk full, files add up to little | `df`, `du`, deleted open files, inodes | A process holds a deleted file |
| High load, low CPU use | Processes in uninterruptible state, I/O | Slow disk or network storage |
| Some users cannot reach the site | Which users, DNS, region, address family | DNS, routing or a certificate |
| Latency rises every hour | Cron jobs, garbage collection, batch load | A scheduled task |
| New instances fail health checks | Boot logs, port, dependency, permissions | Configuration or access |

## Hands-on lab

Goal: diagnose the classic full disk yourself.

You need Docker. The first block builds the problem. Try to solve it before running the second.

```bash
docker run -d --name lab-broken --tmpfs /data:size=20m ubuntu:24.04 sh -c '
dd if=/dev/zero of=/data/app.log bs=1M count=18 2>/dev/null
tail -f /data/app.log >/dev/null 2>&1 &
sleep 1; rm /data/app.log; sleep 3600' >/dev/null
sleep 3
inside() { docker exec lab-broken sh -c "$1"; }
inside 'df -h /data | tail -1'
inside 'du -sh /data'
```

Diagnosis and fix:

```bash
inside 'ls -l /proc/[0-9]*/fd 2>/dev/null | grep deleted'
pid=$(inside 'for p in /proc/[0-9]*; do ls -l $p/fd 2>/dev/null | grep -q "/data/.*deleted" && basename $p; done' | head -1)
inside "tr '\0' ' ' < /proc/$pid/cmdline; echo"
inside "kill $pid"
sleep 1
inside 'df -h /data | tail -1'
```

Expected: `df` shows the file system about 90% used while `du` finds almost nothing. A descriptor still points to the deleted log. After the process that holds it stops, the space returns.

In production, restarting or signalling the service to reopen its log is safer than killing it blindly.

### Break it

- Fill the file system with thousands of empty files and compare `df -h` with `df -i`.
- Recover the deleted file's content through `/proc` before killing the process.
- Explain how log rotation should prevent this.

### Clean up

```bash
docker rm -f -v lab-broken
```

## Common mistakes

### Guessing and changing

Restarting first destroys evidence and teaches nothing.

### Silence

Thinking quietly looks like being stuck.

### No impact question

Severity decides what you do first.

### Stopping at the fix

Say how to detect and prevent it.

## When you do not know

Say what you do know, how you would find out and what you would check next. Inventing a command or a fact is worse than admitting a gap.

## Interview questions

1. A website returns errors for some requests. Walk through it.
2. SSH to a server hangs. What do you check?
3. A process uses all memory and is killed repeatedly. Investigate.
4. A deployment succeeded but nothing changed for users. Why?

## Answer outlines

### 1. Partial errors

Find what failing requests share, check balancer and instance logs, compare versions and zones, check dependencies and roll back if it follows a release.

### 2. SSH

Name resolution, network path and port, firewall, service state, resources such as a full disk, authentication logs and another way in such as a console.

### 3. Memory

Kernel log for the kill, memory trend, limits, recent changes, heap or profile data and a temporary limit or restart while fixing the leak.

### 4. No change

Which version is running, rollout status, caching and CDN, routing to old instances, feature flags and whether the artifact was rebuilt.

## Quick recall

- Impact and changes first.
- State hypotheses.
- Cheapest splitting check.
- Mitigate, then explain.
- Prevent.

Review these after 1, 3, 7, 21 and 60 days:

1. The steps of the method?
2. Why can `df` and `du` disagree?
3. What does high load with idle CPU suggest?
4. How do you check inodes?
5. What do you say when stuck?

## Wrapping up and further reading

Practise with a partner who answers only what your commands would show. That is very close to the real round.

Further reading:

- [Google SRE book: effective troubleshooting](https://sre.google/sre-book/effective-troubleshooting/)
- [Brendan Gregg: the USE method](https://www.brendangregg.com/usemethod.html)
- [SadServers: troubleshooting practice](https://sadservers.com)
