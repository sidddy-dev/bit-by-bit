---
title: "Back-of-the-envelope estimation for system design"
date: 2026-12-29
tags: system design, estimation, capacity planning, interview
---

An interviewer asks, "How much storage will this need in five years?" You do not know, and neither does anyone else. Yet a good engineer can say "a few petabytes, so this changes the design" within two minutes. How?

The short answer is to start from a few stated assumptions, round boldly and multiply in clear steps. You are not after the exact figure. You want to know whether the answer is closer to one server or a thousand, because those lead to different designs.

## Why it matters

Estimates justify design choices in interviews: whether to shard, whether to cache, whether a content delivery network is needed. At work they drive capacity plans, budgets and launch readiness. A confident number with visible assumptions is far more useful than "it depends".

This builds on the five-step routine in [how to approach a system design interview](How-to-Approach-a-System-Design-Interview.md).

## The estimation flow

```mermaid
flowchart TD
    A["Assumptions: users, actions, sizes, peak"] --> T["Traffic: requests per second"]
    T --> S["Storage: per day, then years, then copies"]
    T --> B["Bandwidth: requests times size"]
    T --> C["Compute: servers and requests in flight"]
    S --> M["Memory: cache the popular part"]
    B --> D["Decide: what does this change?"]
    C --> D
    M --> D
    S --> D
```

Start at the top with assumptions, and say them aloud so the interviewer can correct them. Traffic comes first, because everything else follows from it. End with a decision. A number that changes nothing was not worth calculating.

Three habits keep you out of trouble:

- Round to one or two digits. A day of 86,400 seconds can be treated as about 100,000 for a first pass, which understates the rate by about 14 percent.
- Write the units at every step.
- Sanity check the result against something you know.

## Numbers to remember

### Powers of ten and two

| Power | Roughly | Name |
|---|---|---|
| `2^10` | a thousand | kilo |
| `2^20` | a million | mega |
| `2^30` | a billion | giga |
| `2^40` | a trillion | tera |

`2^10` is 1,024, not 1,000. The difference rarely matters in an estimate. This article uses 1 KB = 1,000 bytes.

### Time

| Period | Seconds |
|---|---|
| A day | 86,400 |
| A month of 30 days | about 2.6 million |
| A year | about 31.5 million |

So 1 million requests a day is about 12 a second, and 1 billion a day about 12,000 a second.

### Speed, as orders of magnitude

| Operation | Roughly |
|---|---|
| Read from main memory | 100 nanoseconds |
| Random read from an SSD | 100 microseconds |
| Round trip within a data center | under 1 millisecond |
| Seek on a spinning disk | about 10 milliseconds |
| Round trip between continents | 100 to 200 milliseconds |

These are rough and depend on hardware. What matters is the ratios: memory is about a thousand times faster than an SSD read, and a long-distance round trip is hundreds of times slower than a local one.

### Sizes

A short text record is about a kilobyte, a compressed photo a few hundred kilobytes to a few megabytes, and a minute of compressed video tens of megabytes. Treat these as starting assumptions and adjust to the problem.

### Bits and bytes

Networks are measured in bits per second, storage in bytes. Divide by 8. A 1 Gbit/s link carries at most 125 MB/s, so moving 1 TB over it takes more than two hours.

## The core formulas

| Quantity | Formula |
|---|---|
| Average rate | actions per day divided by 86,400 |
| Peak rate | average times a peak factor |
| Storage | new items × size × retention × copies |
| Bandwidth | requests per second × bytes per response |
| Servers | peak rate divided by (rate per server × target utilization) |
| Requests in flight | arrival rate × time each takes |
| Cache memory | size of the popular data, times copies |

The peak factor is an assumption about how uneven traffic is. Two to five is common for a first guess, and much higher for launches and big events. Ask.

Target utilization leaves headroom. Planning to run servers at 100% means queues grow without limit at the first bump.

The in-flight formula is Little's law. It tells you how big connection pools and thread pools need to be.

Copies matter. Three full replicas triple the storage. Erasure coding, which splits data into pieces with parity, gives similar durability with about 1.5 times the storage, at the cost of more work to read and repair.

## Worked example: photo sharing

Assumptions: 10 million daily users. Each uploads 0.2 photos and views 50 a day. An original is 2 MB, plus 0.2 MB of smaller versions. A view downloads 200 KB. Peak is 5 times the average.

### Traffic

```text
uploads per day = 10 million × 0.2          = 2 million
uploads per sec = 2 million / 86,400        = 23        peak 116
views per day   = 10 million × 50           = 500 million
views per sec   = 500 million / 86,400      = 5,800     peak 29,000
```

Reads outnumber writes 250 to 1, so design for reads.

### Storage

```text
per day    = 2 million × 2.2 MB      = 4.4 TB
per year   = 4.4 TB × 365            = 1.6 PB
3 replicas = 4.8 PB a year
erasure    = 2.4 PB a year
```

This is object storage, not a database. The metadata, at 1 KB per photo, is about 730 GB a year, which a database can hold, with partitioning in view.

### Bandwidth

```text
per day = 500 million × 200 KB   = 100 TB
average = 100 TB / 86,400        = 1.2 GB/s
peak    = 5.8 GB/s, about 46 Gbit/s
```

That is a strong case for a content delivery network, which serves most views from near the user.

### Servers and cache

Assume, for illustration, that one API server handles 500 requests a second and you plan for 60% utilization, so 300 usable. In a real design you would measure this.

```text
servers = 29,000 / 300                      = 97
survive losing one of three zones: × 1.5    = 146
in flight at 50 ms each = 29,000 × 0.05     = 1,450
```

Assume 20 million different photos are viewed in a day and the most popular 20% take most of the traffic:

```text
viewed set = 20 million × 200 KB = 4 TB
hot part   = 800 GB
at 64 GB usable per node = 13 nodes, before replication
```

In practice the content delivery network would hold much of this, so the servers behind it see far fewer views. Say that, and state the hit ratio you assume.

## Worked example: log pipeline

Assumptions: 2,000 servers, each writing 500 log lines a second of 300 bytes. Logs compress about 10 times. Keep 30 days, with 3 copies.

```text
lines per second = 2,000 × 500            = 1 million
bytes per second = 1 million × 300        = 300 MB/s
per day          = 300 MB × 86,400        = 26 TB raw
compressed                                = 2.6 TB a day
30 days                                   = 78 TB
3 copies                                  = 233 TB
```

For the ingest queue, assume one partition safely handles 10 MB/s. Then 300 MB/s needs 30 partitions, or 60 with room to double. The real figure depends on the system, hardware and replication settings.

Decisions that follow: compress early to save network and disk, keep recent logs on fast storage and older ones in object storage, and sample or drop noisy debug lines, because storage cost rises directly with volume. A sustained 300 MB/s is about 2.4 Gbit/s of traffic before compression, so consider where it flows and what that costs.

## Worked example: chat

Assumptions: 20 million daily users, 40 messages each, 200 bytes per message. At the busiest time 10% of users are connected. Peak is 5 times the average.

```text
messages per day = 20 million × 40      = 800 million
per second       = 800 million / 86,400 = 9,300     peak 46,000
storage per day  = 800 million × 200 B  = 160 GB
per year         = 58 TB, or 175 TB with 3 copies
connections      = 20 million × 10%     = 2 million
```

Assume a gateway server holds 100,000 open connections. That gives 20 servers, or 30 with headroom. At 20 KB of memory per connection, the connections need 40 GB in total.

The interesting number is delivery, not writing. If each message goes to 5 recipients on average, the peak is about 230,000 deliveries a second. Group size decides this, so ask about it. A few very large groups change the design more than the number of users does.

Storage here is modest compared with photos. The hard parts are the open connections, fan-out and ordering.

## Common mistakes

### Mixing bits and bytes

Wrong: "5 GB/s fits in a 10 Gbit/s link." Right: 5 GB/s is 40 Gbit/s.

### Planning for the average

Wrong: sizing for 5,800 views a second. Right: size for the peak of 29,000, and say what the peak factor is.

### Forgetting copies, indexes and overhead

Raw data is not the disk you buy. Replicas, indexes, logs and free space can multiply it several times.

### False precision

Wrong: "We need 96.45 servers." Right: "About 100, or 150 to survive a zone failure."

### Hidden assumptions

Wrong: quoting a server's capacity as fact. Right: "Assume 500 requests a second per server. I would load test to confirm it."

### Calculating everything

In an interview, estimate what affects the design. Two or three figures with a conclusion beat ten without one.

## Hands-on practice

Goal: get quick and reliable at estimating, and learn to spot wrong numbers.

### Part 1: by hand

Give yourself 5 minutes each, on paper, then check your work with a calculator:

- A URL shortener that creates 100 million links a month and serves 100 redirects per link created.
- A metrics system collecting 1,000 values from each of 5,000 servers every 10 seconds.

For each, state assumptions, give traffic and one year of storage, and name one design decision the numbers lead to.

### Part 2: a small calculator

A script makes your assumptions explicit and easy to change. You need only Python 3. Save it as `estimate.py`:

```python
import math

def estimate(actions_per_day, bytes_per_action, peak=5, years=1, copies=3,
             per_server=500, utilization=0.6):
    average = actions_per_day / 86_400
    highest = average * peak
    return {
        "average_per_second": round(average),
        "peak_per_second": round(highest),
        "storage_tb": round(actions_per_day * bytes_per_action * 365 * years * copies / 1e12, 1),
        "servers": math.ceil(highest / (per_server * utilization)),
    }

print(estimate(actions_per_day=2_000_000, bytes_per_action=2_200_000))
```

Run `python3 estimate.py`. It prints this, for the uploads in the photo example:

```text
{'average_per_second': 23, 'peak_per_second': 116, 'storage_tb': 4818.0, 'servers': 1}
```

The figures should match the worked example: 23 uploads a second, a peak of 116 and about 4.8 PB a year with three copies. Check the views too, with `actions_per_day=500_000_000`; you should get 97 servers. Then change one assumption at a time and watch which result moves most. That tells you which assumption to question hardest. Delete the file when you are done.

### Break it

A colleague's estimate for a video service has several errors. Find them all and give corrected figures:

```text
uploads per day = 5 million
uploads per sec = 5,000,000 / 3,600 = 1,389
size            = 100 MB each
per day         = 500 TB
per year        = 500 TB × 12 = 6 PB, which is the disk we need
egress          = 10 GB/s, so one 10 Gbit/s link is enough
servers         = size for the average rate at 100% utilization
```

Say which error would hurt most in production and why.

## A real incident: Pokémon GO's launch

This comes from a Google Cloud post written about Niantic's game in September 2016. It is a story of an estimate being badly wrong, rather than of a single outage.

What happened: the teams targeted a level of player traffic and estimated a worst case of about 5 times that target. Traffic quickly reached 50 times the target, ten times the worst case. Within 15 minutes of the launch in Australia and New Zealand, it was well past expectations.

```mermaid
flowchart LR
    T["Target: 1x"] --> W["Worst case planned: about 5x"]
    W --> A["Actual: 50x"]
```

Response: Google added capacity for Niantic. The post says problems with the game's stability did appear and were solved one after another. During the period the team upgraded the container platform, so that the cluster could take over a thousand more nodes, and replaced the load balancer. The later launch in Japan went without incident, although new sign-ups there were triple those of the US launch.

Lessons:

- A launch can exceed even a generous worst case. Decide in advance what you will do if it does.
- Know your next limit after the one you planned for: node counts, quotas, database throughput and load balancers.
- Keep ways to shed load or turn off features, because adding capacity takes time and has limits.
- Roll out in stages when you can, and use the first region to correct your numbers.

Source: [Google Cloud: Bringing Pokémon GO to life](https://cloud.google.com/blog/products/containers-kubernetes/bringing-pokemon-go-to-life-on-google-cloud).

## Troubleshooting your estimate

| Symptom | Likely cause | What to check |
|---|---|---|
| Off by a factor of 8 | Bits and bytes | The units on every line |
| Off by about 1,000 | KB, MB, GB slip | Write the zeros or powers of ten |
| Rate seems absurdly high | Divided by the wrong period | 86,400 seconds in a day |
| Storage seems tiny | Forgot retention or copies | Years and replicas |
| Server count seems too low | Used the average | Peak and utilization |
| Interviewer disagrees | Different assumption | Change it and recalculate |
| You are stuck | No starting number | Assume users and actions, then say so |
| Running out of time | Too much precision | Round and move to the decision |

## At scale

### From estimate to capacity plan

A production plan replaces guesses with measurements:

- Load test one instance to find where latency starts to climb, and use that as its capacity.
- Use real traffic history for growth, daily and weekly shape and peaks.
- Check the limits you do not see in a diagram: cloud quotas, connection limits, IP addresses and partition counts.
- Add headroom for a failed zone or instance, and for deployments that take some capacity out of service.
- Review the plan against reality on a schedule.

### Autoscaling is not a plan by itself

New instances take time to start, caches start cold, and databases often cannot grow as fast as stateless servers. For a sharp spike you need capacity already running, or a way to refuse some work gracefully.

### Cost

The same numbers estimate the bill: stored terabytes, data leaving the network, and server hours. Say which part dominates. For a photo service it is often storage and data transfer rather than compute, but check current prices for your provider.

| Approach to a spike | You gain | You pay |
|---|---|---|
| Over-provision | Simple and ready | Idle cost |
| Autoscale | Cost follows use | Delay, cold caches, limits |
| Queue the work | Absorbs bursts | Waiting time for users |
| Shed load or degrade | Core stays up | Some features or requests fail |

## Interview questions

Answer each out loud, with numbers, before reading the outlines.

### Basic

1. How many requests a second is 500 million a day?
   - Follow-up: what peak would you plan for, and why?
2. How long does it take to copy 10 TB over a 10 Gbit/s link?
   - Follow-up: why might it take much longer?

### Intermediate

3. Estimate one year of storage for a service receiving 1,000 writes a second of 2 KB each.
   - Follow-up: what does your figure leave out?
4. How would you decide how many cache nodes you need?
   - Follow-up: what if the hit ratio is lower than you assumed?
5. A service gets 2,000 requests a second and each takes 200 ms. How many are in flight?
   - Follow-up: what does that mean for a database pool of 100 connections?

### Senior and staff

6. Your estimate says 40 servers. What would make you order 80?
   - Follow-up: how would you justify the cost?
7. How do you plan capacity for a launch with no history?
   - Follow-up: traffic is 10 times your worst case. What now?
8. Which assumption in a capacity plan is usually weakest, and how do you test it?

### Live problem

9. "We want to keep every API request log for a year for audit. What will it take?" Estimate it and propose a design.

## Answer outlines

### 1. 500 million a day

About 5,800 a second. Plan for perhaps 3 to 5 times that, adjusted for time zones, events and how concentrated users are.

### 2. Copying 10 TB

10 Gbit/s is 1.25 GB/s, so 8,000 seconds, a bit over 2 hours. Protocol overhead, disk speed, many small files, shared links and long round trips slow it down.

### 3. One year of storage

1,000 × 2 KB is 2 MB/s, about 173 GB a day and 63 TB a year, or about 190 TB with three copies. It leaves out indexes, logs, backups, free space, growth and compression.

### 4. Cache nodes

Size of the popular data divided by usable memory per node, plus replicas, then check request rate and network per node. A lower hit ratio raises load on the database sharply: going from 99% to 98% doubles the misses.

### 5. In flight

2,000 × 0.2 = 400. If each holds a database connection for the whole time, a pool of 100 will queue. Shorten the time held, or enlarge the pool only if the database can take it.

### 6. Ordering 80

Surviving a zone loss, deployment headroom, growth before the next purchase, uncertain per-server capacity and the cost of being wrong. Compare the price of idle servers with the price of an outage.

### 7. A launch with no history

Start from comparable products and marketing plans, give a range, load test to the high end, set quotas, launch gradually, prepare feature switches and load shedding, and agree who decides. At 10 times: protect the core, turn off the expensive extras, queue or refuse new work, then add capacity where the bottleneck is.

### 8. Weakest assumption

Often per-server capacity or the peak factor. Measure the first with realistic load tests, including dependencies, and the second from history or comparable launches.

### 9. Audit logs for a year

State the request rate and record size. For example, 10,000 a second at 1 KB is 10 MB/s, about 860 GB a day and 315 TB a year before compression and copies. Propose compressed batches in object storage with lifecycle tiers, partitioned by date, access control, protection against deletion or change, and a query path for audits. Ask what must be recorded and what must not, such as secrets and personal data.

### Practice: the two estimates by hand

Your assumptions may differ. Check the method and the size of each result.

- URL shortener: about 40 writes and 3,900 redirects a second on average. At 500 bytes a link, a year is 600 GB before copies. Reads dominate, so cache popular links.
- Metrics: 500,000 samples a second. At 16 bytes a sample, a year is about 250 TB, or about 32 TB if compression reaches 2 bytes. Compression, and keeping old data at lower resolution, are design decisions rather than extras.

### Practice: break it

- Uploads are divided by the seconds in an hour. The right rate is 58 a second, not 1,389.
- A year is 365 days, not 12. That is about 182 PB, not 6 PB.
- Copies are missing. With three it is about 550 PB.
- 10 GB/s is 80 Gbit/s, so it needs at least eight 10 Gbit/s links, plus headroom.
- Servers must be sized for the peak, with utilization below 100%.

The storage error would probably hurt most: with copies the estimate is about 90 times too small, and that much capacity cannot be bought quickly.

## Quick recall

- Assumptions, traffic, storage, bandwidth, compute, memory, decision.
- A day is 86,400 seconds, and 1 million a day is about 12 a second.
- Bytes are 8 bits.
- Plan for peak and leave headroom.
- In flight equals rate times time.
- Count the copies.
- End each number with "so".

Review these after 1, 3, 7, 21 and 60 days:

1. About how many seconds are in a year?
2. How many MB/s can a 1 Gbit/s link carry?
3. What is the formula for server count?
4. State Little's law.
5. Why does erasure coding use less space than three replicas?
6. What happens to database load if the cache hit ratio drops from 99% to 98%?
7. Why is autoscaling not enough for a sharp spike?
8. How far off was the worst-case estimate for Pokémon GO?

## Wrapping up and further reading

Estimation is a conversation with visible working: assume, calculate, round and decide. Practise a few each week until the common conversions come without effort, and keep asking the question that turns a number into engineering: so what does this change?

Further reading:

- [Google SRE book: table of contents](https://sre.google/sre-book/table-of-contents/), including the chapters on overload and cascading failures
- [Peter Norvig: Teach yourself programming in ten years](https://norvig.com/21-days.html), which ends with a table of rough operation timings (an old one, with no SSD figures)
- [Google Cloud: Bringing Pokémon GO to life](https://cloud.google.com/blog/products/containers-kubernetes/bringing-pokemon-go-to-life-on-google-cloud)
