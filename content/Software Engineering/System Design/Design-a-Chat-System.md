---
title: "Design a chat system"
date: 2026-12-29
tags: system-design, websockets, messaging, distributed-systems, interview
---

You send "on my way", lose signal in a lift and reconnect on the train. The message must arrive once, in the right order, on your friend's phone and laptop, and your own laptop should show it too. How does a system for hundreds of millions of people manage that?

The short answer is that the server stores each message before anything else, gives it a sequence number within its conversation, pushes it to whoever is connected, and lets every device fetch whatever it missed by asking for "everything after number N".

## Why it matters

Chat is a favourite design question because it combines long-lived connections, ordering, delivery guarantees, fan-out, presence and offline users. Much of it applies to any real-time system.

This builds on [proxies and WebSockets](../../Networking/Proxies-and-API-Gateways-Timeouts-Retries-and-WebSockets.md), [scalability building blocks](Scalability-Building-Blocks.md) and [the notification system](Design-a-Notification-System.md).

## Step 1: requirements

| Question | Assumption used here |
|---|---|
| One to one and groups? | Both, groups up to 500 |
| Multiple devices? | Yes, all stay in sync |
| History? | Stored on the server and searchable later |
| Status? | Sent, delivered and read |
| Presence? | Online and last seen |
| Media? | Images and files, not calls |

Quality targets: a message reaches an online recipient within 500 ms at the 99th percentile; no accepted message is lost; order is the same for everyone in a conversation; 99.99% availability for sending.

## Step 2: estimates

Assume 50 million daily users, each sending 40 messages a day, and 10 million connected at peak.

| Quantity | Calculation | Result |
|---|---|---|
| Messages a day | 50M × 40 | 2 billion |
| Average send rate | 2B ÷ 86,400 | About 23,000 a second |
| Peak | 3 × average | About 70,000 a second |
| Storage | 2B × 200 bytes | 400 GB a day, before copies |
| Connections per gateway | 100,000, an assumption to test | About 100 gateway servers |

Deliveries exceed sends, since each group message goes to many devices. Connections and fan-out shape the design.

## Step 3: protocol and data

Use a **WebSocket**, one long-lived connection for both directions.

```text
client -> server  {"type":"send","conversation":"c1","client_id":"d7-991","body":"on my way"}
server -> client  {"type":"ack","client_id":"d7-991","seq":1042}
server -> client  {"type":"message","conversation":"c1","seq":1043,"sender":"u2","body":"ok"}
client -> server  {"type":"read","conversation":"c1","up_to":1043}
client -> server  {"type":"sync","conversation":"c1","after":1043}
```

| Data | Key | Notes |
|---|---|---|
| Messages | conversation, then sequence | Append mostly, read recent first |
| Conversations and members | conversation | Membership and settings |
| User's conversations | user, then last activity | The inbox list |
| Read position | user and conversation | One number, not a flag per message |

Messages partitioned by conversation and ordered by sequence suit a wide-column or key-value store with sorted keys.

## Step 4: high-level design

```mermaid
flowchart LR
    A["Sender"] --- G1["Gateway 1"]
    B["Recipient"] --- G2["Gateway 2"]
    G1 --> CS["Chat service"]
    CS --> M["Message store"]
    CS --> R["Session registry: who is where"]
    CS --> Q["Delivery queue"]
    Q --> G2
    Q --> P["Push notification service"]
```

- **Gateways** hold connections and little else.
- The **chat service** checks permission, assigns the sequence, stores and hands off for delivery.
- The **session registry** maps each user's devices to gateways.
- Offline devices get a push notification.

### A message's journey

```mermaid
sequenceDiagram
    participant S as Sender
    participant C as Chat service
    participant D as Store
    participant R as Recipient
    S->>C: send with client_id
    C->>D: assign seq and save
    C->>S: ack with seq
    C->>R: deliver
    R->>C: delivered
    C->>S: delivery receipt
```

The acknowledgement comes **after** storing. That is the promise: once acknowledged, it will not be lost.

## Deep dive 1: ordering

Device clocks disagree, so never order by the sender's time. Give each conversation its own increasing sequence number, assigned by whichever server owns that conversation at the moment.

- One owner per conversation, chosen by hashing, gives a simple counter.
- Or let the store assign it with a conditional write.
- When ownership moves, the new owner must continue from the stored maximum, and the old one must be fenced off.

A global order across all chats is unnecessary and would be a bottleneck.

## Deep dive 2: exactly once, as the user sees it

The network gives no such thing. Combine:

- **Client retries** until acknowledged, with the same `client_id`.
- **Server deduplication** on conversation, sender and `client_id`.
- **Client deduplication** by sequence number.
- **Gap detection:** if a device has 1042 and receives 1044, it asks for everything after 1042.

Push is then only a hint. The store and the sync request guarantee completeness.

## Deep dive 3: connections

- Heartbeats detect dead connections, since a phone can vanish without closing.
- When a gateway dies, its clients reconnect. Spread reconnects with random delays, or they all arrive at once.
- Deploy gateways slowly and drain them.
- A load balancer must allow long-lived connections and suitable idle timeouts.

## Deep dive 4: group messages

| Approach | How | Suits |
|---|---|---|
| Fan out on write | Copy or notify to each member's inbox | Small groups; fast reads |
| Fan out on read | Store once; members read the conversation | Large groups and channels |

Store the message once, in the conversation. Fan out the **notification**. For very large channels, deliver only to members who are online and viewing, and let others sync when they open it.

## Deep dive 5: presence

Presence changes constantly and is expensive to broadcast. Keep it in memory with a time to live, refreshed by heartbeats. Send updates only to people currently looking, batch them and tolerate a few seconds of staleness.

## Media, search and privacy

- Upload files directly to object storage with a short-lived link, then send a message that references it.
- Index messages for search asynchronously, restricted by membership.
- With end-to-end encryption the server cannot read content, so search, previews and moderation move to the device, and new devices need keys.
- Check membership on every send and sync.
- Apply rate limits and size limits.

## Bottlenecks and failures

| Failure | Effect | Response |
|---|---|---|
| Gateway dies | Its users disconnect | Reconnect elsewhere and sync |
| Chat service dies | Sends fail briefly | Retry; another takes over the conversation |
| Store slow | Acks delayed | Backpressure, timeouts, replicas |
| Registry stale | Delivery to the wrong gateway | Short expiry, fall back to sync and push |
| Huge group | Fan-out spike | Queue, batch and read on demand |
| Mass reconnect | Overload | Jitter, admission limits, cached sync |

## Trade-offs

| Choice | Gain | Cost |
|---|---|---|
| WebSocket | Low latency both ways | Stateful servers |
| Per conversation order | Scales | No global order |
| Store before ack | No loss | Extra latency |
| Fan out on read | Cheap writes | More work on read |

## Presenting it in 45 minutes

| Minutes | Do |
|---|---|
| 0 to 5 | Features and targets |
| 5 to 10 | Connections, messages and storage |
| 10 to 15 | Protocol and data model |
| 15 to 25 | Diagram and one message's journey |
| 25 to 40 | Ordering, delivery and groups |
| 40 to 45 | Failures, presence and monitoring |

## Common mistakes

### Ordering by client timestamp

Skewed clocks scramble conversations.

### Treating the push as delivery

Pushes get lost. Sync must work without them.

### One inbox copy per member in huge groups

One message becomes a hundred thousand writes.

### Ignoring reconnect storms

Recovery becomes the second outage.

### Claiming exactly once

Explain retries, identifiers and deduplication instead.

## Hands-on lab

Goal: simulate duplicates, a lost push and an offline device, and watch sync repair them.

You need Python 3.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > chat.py <<'EOF'
class Server:
    def __init__(self):
        self.messages = []          # index is seq - 1
        self.seen = {}              # (sender, client_id) -> seq

    def send(self, sender, client_id, body):
        key = (sender, client_id)
        if key not in self.seen:
            self.messages.append((len(self.messages) + 1, sender, body))
            self.seen[key] = len(self.messages)
        return self.seen[key]

    def after(self, seq):
        return self.messages[seq:]

class Device:
    def __init__(self, name, server):
        self.name, self.server, self.log, self.last = name, server, [], 0

    def push(self, message):
        seq = message[0]
        if seq <= self.last:
            return
        if seq > self.last + 1:
            print(f"  {self.name}: gap before {seq}, syncing after {self.last}")
            return self.sync()
        self.log.append(message)
        self.last = seq

    def sync(self):
        for message in self.server.after(self.last):
            self.log.append(message)
            self.last = message[0]

server = Server()
phone, laptop = Device("phone", server), Device("laptop", server)

first = server.send("ana", "a-1", "on my way")
retry = server.send("ana", "a-1", "on my way")   # the ack was lost
print("retry got the same seq:", first == retry, "| stored:", len(server.messages))
phone.push(server.messages[0])

server.send("ben", "b-1", "ok")                  # push to the phone is lost
server.send("ana", "a-2", "5 minutes")
phone.push(server.messages[2])
phone.push(server.messages[2])                   # delivered twice

laptop.sync()                                    # was offline the whole time
print("phone: ", [m[2] for m in phone.log])
print("laptop:", [m[2] for m in laptop.log])
EOF
python3 chat.py
```

It prints:

```text
retry got the same seq: True | stored: 1
  phone: gap before 3, syncing after 1
phone:  ['on my way', 'ok', '5 minutes']
laptop: ['on my way', 'ok', '5 minutes']
```

### Break it

- What if the lost push is the **last** message? How would the phone ever learn of it? Add a fix.
- Run two server objects that both assign numbers for one conversation and see what breaks.
- Deduplicate on the body instead of `client_id` and find the bug.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## A real incident: Slack, 4 January 2021

Slack [described](https://slack.engineering/slacks-outage-on-january-4th-2021/) an outage on the first working day of the year:

- After the holidays, clients had cold caches and pulled more data than usual when they connected.
- A cloud network component between their networks, an AWS Transit Gateway, became overloaded and dropped packets.
- Web servers waited on slow backends. Their CPU use fell, so autoscaling removed instances just when capacity was needed.
- Autoscaling then tried to add many servers at once, and the service that provisions them hit its own limits, including open files and a cloud quota.

Lessons for a chat design: plan for everyone arriving at once, choose scaling signals that do not fall when the system is stuck, test the machinery that adds capacity and make recovery paths independent of the overloaded ones.

## Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| Messages out of order | Ordered by client time, or two sequencers | How sequence is assigned |
| Duplicates | Retry without a stable ID | Deduplication keys |
| Missing on one device | Lost push and no sync | Gap detection and sync on reconnect |
| Delivery delay | Queue backlog or a large group | Queue age |
| Frequent disconnects | Idle timeouts or unstable gateways | Heartbeat and proxy settings |
| Presence wrong | Expired or stale entries | Heartbeat interval |

## What senior and staff answers add

- Say how ownership of a conversation moves safely when a server fails.
- Measure end to end delivery latency from real clients, and the age of undelivered messages.
- Plan multi-region: a home region per conversation keeps ordering simple, at the price of latency for distant members.
- Cost the storage and set retention.
- Design graceful degradation: drop typing indicators and presence before messages.

## Likely follow-up questions

### Core

1. Why WebSockets?
2. How do you keep messages in order?
3. How do offline users get messages?

### Deeper

4. How do you avoid duplicates?
5. A gateway with 100,000 connections crashes. What happens?
6. How do you handle a group with 100,000 members?

### Senior and staff

7. How would you run it in several regions?
8. How does end-to-end encryption change the design?

### Live

9. "Users say messages arrive minutes late in one large workspace."

## Answer outlines

### 1. WebSockets

Server push with low overhead. Mention long polling as a fallback.

### 2. Order

A per conversation sequence from one owner or a conditional write.

### 3. Offline

Stored messages, sync after the last sequence, and a push notification.

### 4. Duplicates

Client ID on send, server deduplication, client ignores old sequences.

### 5. Crash

Clients reconnect with jitter, the registry expires entries and devices sync. Capacity must absorb them.

### 6. Huge group

Store once, deliver to active viewers, others pull, batch updates and limit presence and receipts.

### 7. Regions

Home region per conversation, local gateways, cross-region delivery and a failover plan for the sequencer.

### 8. Encryption

Server routes ciphertext; keys per device; search and previews on the client; multi-device key handling.

### 9. Late messages

Scope it, then follow the timestamps: accept, store, queue, deliver. Look for a backlog on the partition that owns a busy conversation, fan-out size, slow consumers and recent changes. Mitigate by splitting the hot partition or delivering on read.

## Quick recall

- Store, then acknowledge.
- Sequence per conversation.
- Sync after N repairs everything.
- Stable client ID for retries.
- Gateways hold connections only.
- Large groups: read on demand.
- Jitter reconnects.

Review these after 1, 3, 7, 21 and 60 days:

1. Draw a message's journey.
2. How is a gap detected?
3. Why one sequencer per conversation?
4. How is read status stored cheaply?
5. What made Slack's autoscaling act the wrong way?

## Wrapping up and further reading

Anchor the design on one promise, "acknowledged means stored and ordered", and let everything else be best effort repaired by sync. Present it aloud, then run the lab's first "Break it" question.

Further reading:

- [RFC 6455: the WebSocket protocol](https://www.rfc-editor.org/rfc/rfc6455)
- [Slack: the outage on January 4th, 2021](https://slack.engineering/slacks-outage-on-january-4th-2021/)
- [Discord: how Discord stores trillions of messages](https://discord.com/blog/how-discord-stores-trillions-of-messages)
