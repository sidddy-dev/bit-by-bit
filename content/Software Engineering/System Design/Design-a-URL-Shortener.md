---
title: "Design a URL shortener"
date: 2026-12-29
tags: system-design, caching, databases, interview
---

"Design a service that turns long links into short ones." It sounds like a table with two columns. Then the questions start. How do you make codes that never clash? What happens when one link goes viral? Can a stranger guess your private links?

The short answer is a small, read-heavy service: store each code with its long URL, serve redirects from a cache, keep the redirect path separate from everything else and treat every short link as a promise you may have to keep for years.

## Why it matters

This is one of the most common first system design questions, because it is small enough to finish and has real depth. It tests estimation, key generation, caching, storage and abuse handling.

Use the steps in [how to approach a system design interview](How-to-Approach-a-System-Design-Interview.md). This article also builds on [estimation](Back-of-the-Envelope-Estimation.md), [scalability building blocks](Scalability-Building-Blocks.md) and [API design](API-Design-REST-gRPC-Pagination-and-Idempotency.md).

## Step 1: requirements

Ask before drawing.

| Question | Assumption used here |
|---|---|
| How many new links? | 100 million a month |
| How often is each used? | 100 redirects for each link created, on average |
| Custom aliases? | Yes, optional |
| Expiry? | Optional; links are kept by default |
| Click statistics? | Yes, a few minutes late is fine |
| Can a link be changed or disabled? | Disabled, yes; the destination does not change |
| Should the same URL give the same code? | No |

### Functional requirements

- Create a short link for a URL.
- Redirect a short link to its destination.
- Disable a link, and show its click counts to the owner.

### Quality requirements

- Redirects: 99.99% available, with a server side p99 under 50 ms.
- Creation: 99.9% available. It matters less than redirecting.
- A stored link is never lost or silently changed.
- A new link works as soon as its creator receives it.
- Codes are hard to guess.

Out of scope: user sign-up, billing and page previews. Say what you leave out.

## Step 2: capacity estimates

| Quantity | Calculation | Result |
|---|---|---|
| Writes | 100M ÷ 2.6M seconds | About 40 per second |
| Redirects | 40 × 100 | About 3,900 per second |
| Peak redirects | 3 × average, an assumption | About 12,000 per second |
| Links in 5 years | 100M × 60 | 6 billion |
| Storage | 6B × 500 bytes | 3 TB, or 9 TB with three copies |
| Redirect bandwidth | 3,900 × 500 bytes | About 2 MB per second |

What the numbers say: writes are tiny, bandwidth is tiny, storage is modest but long lived, and reads dominate. The design problem is low latency reads and high availability, not throughput.

## Step 3: API and data model

### API

```text
POST /v1/links
  Idempotency-Key: 6f1c...
  { "url": "https://example.com/long/path", "alias": null, "expires_at": null }
  -> 201 { "code": "q7Xb29K", "short_url": "https://sho.rt/q7Xb29K" }

GET /{code}
  -> 302 Location: https://example.com/long/path
  -> 404 unknown, 410 expired or disabled

DELETE /v1/links/{code}        owner only, disables the link
GET /v1/links/{code}/stats     owner only
```

The idempotency key stops a retried create from making two links.

### Data model

| Column | Notes |
|---|---|
| code | Primary key, case sensitive |
| long_url | The destination, with a length limit |
| owner_id | For permissions and limits |
| created_at | For listing and analysis |
| expires_at | Empty means no expiry |
| status | Active or disabled |

Almost every read is "give me the row for this code". That suits a key-value store, or a relational database partitioned by code. Listing a user's links needs a second index on owner and creation time.

Check that code comparison is case sensitive. Some databases compare text without case by default, which would make `abc` and `ABC` collide.

## Step 4: high-level design

```mermaid
flowchart LR
    U["User"] --> LB["Load balancer"]
    LB --> RS["Redirect service"]
    LB --> API["Link API"]
    RS --> C["Cache"]
    C -.->|"miss"| RR["Database replicas"]
    API --> DB["Database primary"]
    DB --> RR
    API --> C
    RS --> Q["Event queue"]
    Q --> W["Analytics workers"]
    W --> A["Analytics store"]
```

The redirect path and the management path are separate services. They have different traffic, different availability targets and should fail independently.

### Creating a link

1. Check the user's rate limit and validate the URL.
2. Generate a code.
3. Insert it, letting the database reject a duplicate.
4. Put it in the cache and return it.

### Following a link

1. Look up the code in the cache.
2. On a miss, read the database and fill the cache.
3. Check status and expiry.
4. Reply with the redirect.
5. Send a click event without waiting for it.

## Deep dive 1: generating codes

Letters and digits give 62 characters.

| Length | Possible codes | Share used by 6 billion links |
|---|---|---|
| 6 | 56.8 billion | 10.6% |
| 7 | 3.5 trillion | 0.17% |
| 8 | 218 trillion | 0.003% |

| Method | Good | Bad |
|---|---|---|
| Hash of the URL, cut short | Same URL gives same code | Collisions, and one code shared between owners |
| Counter in base62 | No collisions, short | Guessable, and needs a shared counter |
| Counter ranges leased to servers | No collisions, little coordination | Still guessable; unused ranges are wasted |
| Random code with a unique constraint | Simple, hard to guess | Occasional retry |
| Time based 63 bit ID | No coordination per ID | Up to 11 characters, too long |

**Choose random 7 character codes** from a cryptographically secure generator, and let the unique key catch duplicates. At 0.17% full, about 1 insert in 590 needs a second try.

Never "check, then insert": two servers can both pass the check. Insert with a uniqueness condition and retry on conflict.

### Guessing

Random is not the same as secret. With 6 billion live links among 3.5 trillion codes, about **1 guess in 590 finds a real link**. An attacker making 1,000 requests a second would find more than one a second.

So rate limit lookups, watch for many "not found" results from one source and offer longer codes, or real authentication, for anything private.

### Custom aliases

Store them in the same table, so the unique key covers both. Reserve words such as `api` and `admin`, restrict the characters and reply 409 if the alias is taken.

## Deep dive 2: which redirect

| Status | Meaning | Browser caches it by default | Keeps the method |
|---|---|---|---|
| 301 | Moved permanently | It may | Not guaranteed |
| 302 | Found, temporary | No | Not guaranteed |
| 307 | Temporary redirect | No | Yes |
| 308 | Permanent redirect | It may | Yes |

A cached 301 saves you traffic. It also means you stop seeing those clicks and cannot disable the link for that browser. Since this design needs statistics and disabling, use **302** and set `Cache-Control` deliberately.

## Deep dive 3: caching

Use cache-aside: read the cache, then the database, then fill the cache.

Traffic is usually very uneven, so a small cache serves most requests. As an assumption to measure, 20 million popular links at about 500 bytes each is 10 GB, which fits on a few nodes.

| Concern | Answer |
|---|---|
| A new link is missing from a lagging replica | Write it to the cache on creation, or read the primary on a miss |
| A disabled link is still cached | Delete the entry on change, with a TTL as a backstop |
| Random guesses hit the database | Cache "not found" briefly, and rate limit |
| A viral link overloads one cache node | Keep a small cache inside each redirect server, or replicate hot keys |
| Many misses for one key at once | Let one request load it while the others wait |
| The whole cache restarts | Cap database load, shed excess and warm gradually |

If you cache "not found", remove that entry when a custom alias with the same name is created.

Size the database for a failed cache. At a 95% hit rate it sees about 200 reads a second. With no cache it sees 3,900, or 12,000 at peak.

## Deep dive 4: storing and partitioning

3 TB fits on one large machine today, but backups, restores and growth argue for partitioning eventually.

- Partition by a hash of the code. Random codes spread evenly.
- Use consistent hashing or many logical partitions, so adding machines moves little data.
- Keep three copies across failure zones.
- Keep backups and test restoring them. Replicas copy mistakes too.

Expiry: check `expires_at` on every read, and delete old rows later with a background job. Do not give an old code to a new link. Old emails still point at it.

## Deep dive 5: click statistics

Never make the user wait for analytics. The redirect service puts an event on a queue, and workers add them up by link and time window.

- If the queue is unavailable, buffer briefly and then drop events. Redirects continue.
- Events may arrive twice, so give each an ID, or accept small errors and say so.
- Store counts, not one counter column updated on every click, which creates a hot row.
- IP addresses are personal data. Collect the least you need and set a retention period.

## Deep dive 6: abuse and safety

Shorteners hide destinations, which attackers like.

- Allow only `http` and `https`, and reject control characters, so no header can be injected.
- Refuse links to your own short domain, to avoid loops.
- Check destinations against reputation lists, at creation and again later.
- Offer reporting, and disable quickly.
- Limit creation per account and address.
- If you ever fetch the destination for a preview, guard against requests to internal addresses.

## Bottlenecks and failures

| Failure | Effect | Response |
|---|---|---|
| A redirect server dies | Little | Stateless, so the load balancer removes it |
| A cache node dies | More database reads | Replicas, and spare database capacity |
| Database primary dies | No new links | Fail over; redirects continue from cache and replicas |
| A partition is lost | Some links fail | Replicas in other zones, tested restores |
| Queue is down | Statistics delayed or lost | Buffer, then drop |
| A region is down | Depends on the design | Serve redirects from another region |

### More than one region

Redirects are easy to spread: copy links to every region and cache near users. Writes are harder, because two regions must not create the same code. Either one home region accepts writes, or each region owns a separate part of the key space, while custom aliases still go to one place.

## Trade-offs and alternatives

| Choice | Gain | Cost |
|---|---|---|
| 302 over 301 | Statistics and control | More traffic |
| Random over counter | Harder to guess | Collision handling |
| Key-value store over relational | Easy horizontal scale | Weaker queries and constraints across keys |
| Cache in front | Latency and database relief | Stale entries |
| Asynchronous statistics | Fast, resilient redirects | Delayed, approximate counts |
| Redirects at the edge or CDN | Very low latency | Harder to disable and count |

A simpler design is right at smaller scale: one service, one relational database with a replica and a cache. Say so.

## Presenting it in 45 minutes

| Minutes | Do |
|---|---|
| 0 to 5 | Requirements and what is out of scope |
| 5 to 10 | Estimates, and what they imply |
| 10 to 15 | API and data model |
| 15 to 25 | High-level design, walking through create and redirect |
| 25 to 40 | Two deep dives the interviewer cares about, often codes and caching |
| 40 to 45 | Failures, trade-offs and what you would do next |

## Common mistakes

### Designing for huge write traffic

40 writes a second is small. Spend your time on reads and availability.

### "Hash the URL and take seven characters"

Without saying what happens on a collision, this is not a design.

### A single counter everyone waits on

It becomes a bottleneck and a point of failure.

### Choosing 301 without thinking

It gives away control of the link.

### Forgetting the link must last

Deleting or reusing codes breaks documents you will never see.

### Ignoring abuse

A shortener without reporting and blocking will be used for phishing.

## Hands-on lab

Goal: build a small shortener, watch a stale cache and measure two claims from this design.

You need Python 3 and curl.

```bash
LAB=$(mktemp -d)
cd "$LAB"
```

### Step 1: the service

```bash
cat > shortener.py <<'EOF'
import secrets
import sqlite3
import string
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

ALPHABET = string.ascii_letters + string.digits
db = sqlite3.connect("links.db", check_same_thread=False)
db.execute("CREATE TABLE IF NOT EXISTS links (code TEXT PRIMARY KEY, url TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1)")
lock = threading.Lock()
cache = {}

def valid(url):
    if not url.isascii() or any(c <= " " or c == "\x7f" for c in url):
        return False
    parts = urlsplit(url)
    return parts.scheme in ("http", "https") and bool(parts.netloc) and len(url) <= 2048

def create(url):
    for _ in range(5):
        code = "".join(secrets.choice(ALPHABET) for _ in range(7))
        try:
            with lock, db:
                db.execute("INSERT INTO links (code, url) VALUES (?, ?)", (code, url))
            return code
        except sqlite3.IntegrityError:
            pass
    raise RuntimeError("could not find a free code")

def resolve(code):
    if code in cache:
        return cache[code], "hit"
    with lock:
        row = db.execute("SELECT url FROM links WHERE code = ? AND active = 1", (code,)).fetchone()
    if row is None:
        return None, "miss"
    cache[code] = row[0]
    return row[0], "miss"

class Handler(BaseHTTPRequestHandler):
    def reply(self, status, body="", headers=()):
        data = body.encode()
        self.send_response(status)
        for name, value in headers:
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        action, _, code = self.path[1:].partition("/")
        if action == "links":
            url = self.rfile.read(int(self.headers.get("Content-Length", 0))).decode(errors="replace")
            if not valid(url):
                return self.reply(400, "invalid url\n")
            return self.reply(201, create(url))
        if action == "disable":
            with lock, db:
                db.execute("UPDATE links SET active = 0 WHERE code = ?", (code,))
            return self.reply(200, "disabled in the database\n")
        if action == "purge":
            cache.pop(code, None)
            return self.reply(200, "purged from the cache\n")
        self.reply(404)

    def do_GET(self):
        url, source = resolve(self.path[1:])
        if url is None:
            return self.reply(404, "not found\n", [("X-Cache", source)])
        self.reply(302, headers=[("Location", url), ("X-Cache", source), ("Cache-Control", "no-store")])

    def log_message(self, *args):
        pass

ThreadingHTTPServer(("127.0.0.1", 8931), Handler).serve_forever()
EOF
python3 shortener.py &
SERVER=$!
sleep 1
```

This is a teaching program, with no authentication. It listens only on your own machine.

### Step 2: create and follow

```bash
BASE=http://127.0.0.1:8931
CODE=$(curl -s -d 'https://example.com/a/long/path' $BASE/links)
echo "$CODE"
curl -si $BASE/$CODE | grep -E '^(HTTP|Location|X-Cache)'
curl -si $BASE/$CODE | grep -E '^(HTTP|X-Cache)'
curl -s -d 'javascript:alert(1)' $BASE/links
```

Expected: a 7 character code, a 302 that is a miss and then a hit, and the last URL rejected.

### Step 3: the stale cache

```bash
curl -s -X POST $BASE/disable/$CODE
curl -si $BASE/$CODE | grep -E '^(HTTP|X-Cache)'
curl -s -X POST $BASE/purge/$CODE
curl -si $BASE/$CODE | grep -E '^(HTTP|X-Cache)'
kill $SERVER
```

Expected: after disabling, the link **still redirects**, because the cache was not told. After the purge it returns 404. In a real system, one purge must reach every cache that may hold the entry.

### Step 4: how full can the code space get?

```bash
cat > collisions.py <<'EOF'
import random

space = 62 ** 2
rng = random.Random(1)
for fill in (0.1, 0.5, 0.9, 0.99):
    used = set(rng.sample(range(space), int(fill * space)))
    attempts = 0
    for _ in range(10_000):
        attempts += 1
        while rng.randrange(space) in used:
            attempts += 1
    print(f"{fill:.0%} full: {attempts / 10_000:.2f} attempts per insert")
EOF
python3 collisions.py
```

The expected number of attempts is `1 / (1 - fill)`: about 1.1, 2, 10 and 100.

### Step 5: how much cache do you need?

```bash
cat > cache.py <<'EOF'
import random
from collections import OrderedDict

LINKS, REQUESTS = 100_000, 300_000
rng = random.Random(1)

def hit_rate(requests, capacity):
    cache, hits = OrderedDict(), 0
    for key in requests:
        if key in cache:
            hits += 1
            cache.move_to_end(key)
        else:
            cache[key] = True
            if len(cache) > capacity:
                cache.popitem(last=False)
    return hits / len(requests)

for skew in (0.8, 1.0, 1.2):
    weights = [1 / rank ** skew for rank in range(1, LINKS + 1)]
    requests = rng.choices(range(LINKS), weights, k=REQUESTS)
    results = "  ".join(
        f"cache {share:.0%} -> hits {hit_rate(requests, int(LINKS * share)):.0%}"
        for share in (0.01, 0.1, 0.2)
    )
    print(f"skew {skew}: {results}")
EOF
python3 cache.py
```

A higher skew means traffic is more concentrated on a few links. One run printed:

```text
skew 0.8: cache 1% -> hits 21%  cache 10% -> hits 46%  cache 20% -> hits 58%
skew 1.0: cache 1% -> hits 50%  cache 10% -> hits 73%  cache 20% -> hits 79%
skew 1.2: cache 1% -> hits 79%  cache 10% -> hits 91%  cache 20% -> hits 92%
```

The same 10% cache serves anywhere from 46% to 91% of requests. In an interview, state the hit rate as an assumption and say you would measure the real traffic.

### Break it

- Run two copies of the service behind different ports, sharing the database. What goes wrong with disabling?
- Change the code length to 1 and create links until it fails. What should the service return?
- Add expiry, then find where the cache can serve an expired link.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## A real case: Google's goo.gl links

A short link service is hard to switch off.

- In 2018 Google [announced](https://developers.googleblog.com/en/google-url-shortener-links-will-no-longer-be-available/) the end of its URL shortener. It stopped accepting new URLs and kept serving old ones.
- Later it announced that all `goo.gl` links would stop working after 25 August 2025, noting that over 99% had no activity in the previous month.
- Before then, a warning page appeared in front of some links. Google noted that this could disrupt other redirects and link previews.
- In August 2025 Google [changed the plan](https://blog.google/technology/developers/googl-link-shortening-update/): only links with no activity in late 2024 would be deactivated, because links were embedded in countless documents and posts.

Design lessons: a short link is used in places you cannot edit, low average use does not mean unimportant and adding a page to a redirect changes how it behaves.

## Troubleshooting

| Symptom | Likely cause | Check |
|---|---|---|
| A new link returns 404 | Replica lag or cached "not found" | Read the primary, inspect the cache |
| A disabled link still works | Cache, CDN or browser cache | Purge each layer; check the status code used |
| Database load jumps | Hit rate fell or cache restarted | Hit rate and evictions |
| One cache node is hot | A viral link | Per key request counts |
| Create requests fail rarely | Retries exhausted on collision | Fill level of the key space |
| Many 404 responses | Guessing or broken printed links | Sources and patterns of requests |

## What senior and staff answers add

- Name service level objectives, and design the redirect path to meet them without the database when possible.
- Explain how the design behaves when the cache, queue or a region fails, not only when all is well.
- Plan migration: how to change code length or storage without breaking existing links.
- Discuss cost, such as keeping cold links in cheaper storage.
- Treat abuse, privacy and link lifetime as requirements.
- Start simple and say which measurement would trigger the next step.

## Likely follow-up questions

### Core

1. Why seven characters?
2. Why 302 and not 301?
3. How do you avoid duplicate codes?

### Deeper

4. A link suddenly gets 100,000 requests a second. What happens?
5. How do you disable a malicious link everywhere?
6. How would you count clicks accurately?

### Senior and staff

7. How would you run this in three regions?
8. The same long URL should return the same code. What changes?

### Live

9. "Redirect latency has tripled since this morning. Go."

## Answer outlines

### 1. Length

State the link count, the space for each length and the share used. Connect it to collisions and guessing.

### 2. Redirect status

A permanent redirect may be cached by browsers, which loses statistics and control. Accept the extra traffic.

### 3. Duplicates

Unique key in the database, insert and retry. Leased counter ranges are the collision-free alternative, at the cost of predictable codes.

### 4. Viral link

Reads for one key hit one cache node. Add an in-process cache with a short TTL, replicate the key or serve it at the edge, and keep statistics asynchronous.

### 5. Disabling

Set the status in the database, then invalidate shared and in-process caches and the CDN. State how long a stale copy can survive. Avoid permanent redirects, which you cannot recall.

### 6. Accurate counts

Define accurate. Durable events with IDs, deduplication and reconciliation from logs, at higher cost. Filter bots.

### 7. Three regions

Redirects served locally from replicated data and caches. Writes to a home region, or separate key ranges per region. Explain replication delay and failover.

### 8. Same URL, same code

Add an index on a hash of the normalised URL, probably per owner, handle concurrent creates with a unique constraint and decide what "same" means.

### 9. Latency tripled

Ask what changed. Split latency by cache hit and miss, check hit rate, database latency, one hot key or partition, dependency calls on the redirect path and region. Mitigate first, for example by rolling back.

## Quick recall

- Read-heavy: about 40 writes and 3,900 redirects a second.
- 7 base62 characters give 3.5 trillion codes.
- Insert with a unique key; never check then insert.
- Random codes can still be guessed.
- 302 keeps control.
- Plan for the cache failing.
- Statistics never block a redirect.
- Short links must last.

Review these after 1, 3, 7, 21 and 60 days:

1. Redo the capacity estimates from the assumptions.
2. Compare three ways to generate codes.
3. Why can a new link return 404?
4. How do you stop a disabled link redirecting?
5. What breaks with a 301?
6. Draw the design from memory.

## Wrapping up and further reading

The winning answer is not the most boxes. It is clear requirements, numbers that drive choices and an honest account of what fails. Present this design aloud in 45 minutes, record yourself and compare it with the timing table.

Further reading:

- [RFC 9110: redirection status codes](https://www.rfc-editor.org/rfc/rfc9110.html#name-redirection-3xx)
- [Google: URL Shortener links will no longer be available](https://developers.googleblog.com/en/google-url-shortener-links-will-no-longer-be-available/)
- [Google: updated plans for goo.gl links](https://blog.google/technology/developers/googl-link-shortening-update/)
- [OWASP: unvalidated redirects and forwards](https://cheatsheetseries.owasp.org/cheatsheets/Unvalidated_Redirects_and_Forwards_Cheat_Sheet.html)
