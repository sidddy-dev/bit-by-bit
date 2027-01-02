---
title: "Design a web crawler"
date: 2027-01-02
tags: system-design, crawler, queues, interview
---

You must download a billion web pages a month, follow their links, avoid downloading the same thing twice and never overload anyone's site. How do you build it?

The short answer: keep a queue of URLs to visit, called the frontier, organised by host. Fetch politely, extract links, drop the ones already seen and store the content. Then defend against endless and hostile pages.

## Why it matters

It tests queues, deduplication, rate control and failure handling in one problem, and rewards candidates who think about the sites being crawled.

This builds on [queues and delivery semantics](../Distributed%20Systems/Queues-Streams-and-Delivery-Semantics.md), [DNS](../../Networking/DNS-Resolution-Records-Caching-and-Debugging.md) and [estimation](Back-of-the-Envelope-Estimation.md).

## Requirements

Ask, then state your assumptions:

- HTML pages, starting from seed URLs.
- 1 billion pages a month, revisiting important ones more often.
- Respect `robots.txt`, the file in which a site says what crawlers may fetch.
- Do not store duplicate content.
- Keep running when machines fail.

### Estimate

1 billion over 30 days is about 400 pages a second. At 500 KB a page that is 500 TB a month before compression, and about 200 MB a second of download.

## The high-level design

```mermaid
flowchart LR
    S["Seed URLs"] --> F["Frontier: priority and per-host queues"]
    F --> W["Fetchers"]
    W --> R["robots.txt and DNS caches"]
    W --> P["Parser"]
    P --> C{"Content seen?"}
    C -- No --> O[("Page store")]
    P --> L["Extract and normalise links"]
    L --> U{"URL seen?"}
    U -- No --> F
```

## The frontier

It does two jobs that pull against each other:

- **Priority:** important and often-changing pages first.
- **Politeness:** one request at a time per host, with a pause between.

Use priority queues that feed one queue per host. A fetcher takes a host only when that host is due again. Assign hosts to machines by hashing the host name, so that one machine controls each host's rate.

## Politeness

- Fetch `robots.txt` first and cache it, normally for no more than 24 hours.
- If it returns a 4xx status, RFC 9309 allows crawling. If it cannot be reached or returns 5xx, assume nothing is allowed.
- Slow down on `429` or `503`, and honour `Retry-After`.
- Identify your crawler and give a way to contact you.

`robots.txt` is a request, not access control. Pages that need protection need authentication.

## Deduplication

| What | How |
|---|---|
| Same URL written differently | Normalise: lower-case the host, drop fragments and tracking parameters |
| URL already seen | A Bloom filter in front of a store |
| Same content at different URLs | A hash of the content |
| Nearly the same content | A similarity hash such as SimHash |

A Bloom filter is a small structure that can say "definitely not seen" or "probably seen". A false positive means skipping a new page, so choose its size for an error rate you accept.

## Traps and hostile pages

- Endless URLs, such as a calendar with a "next month" link for ever: limit depth and pages per host and path.
- Huge or slow responses: cap size and time.
- Addresses pointing inside your own network: resolve the name and refuse private and link-local addresses, including after a redirect. Otherwise a page can make your crawler call internal services.

## When things go wrong

| Problem | Response |
|---|---|
| Fetcher dies | URLs are leased and return to the queue if not confirmed |
| A host is slow | Only its queue waits |
| DNS is slow | Cache answers and look up ahead |
| Frontier grows without limit | Keep most of it on disk, drop low priority |

## A practice scenario

This story is hypothetical.

A site owner complains that your crawler is requesting thousands of pages a minute. A calendar on the site links to the next month without end, and each address is new. The team stops the host, adds a budget per host and path pattern, and limits depth.

## Hands-on lab

Goal: crawl a small site, obey `robots.txt` and escape a trap.

You need Python 3. The site runs on your own machine.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > crawl.py <<'EOF'
import hashlib, re, threading, urllib.robotparser
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urldefrag, urljoin, urlsplit
from urllib.request import urlopen

PAGES = {
    "/": '<a href="/a">a</a> <a href="/a#top">a again</a> <a href="/private/x">x</a> <a href="/calendar?m=1">cal</a>',
    "/a": '<a href="/">home</a> <a href="/copy">copy</a>',
    "/copy": '<a href="/">home</a> <a href="/copy">copy</a>',
}

class Site(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/robots.txt":
            body = "User-agent: *\nDisallow: /private/\n"
        elif self.path.startswith("/calendar"):
            month = int(self.path.split("=")[1])
            body = f'<a href="/calendar?m={month + 1}">next</a> month {month}'
        else:
            body = PAGES.get(self.path, "not found")
        self.send_response(200)
        self.end_headers()
        self.wfile.write(body.encode())
    def log_message(self, *args):
        pass

server = ThreadingHTTPServer(("127.0.0.1", 0), Site)
threading.Thread(target=server.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{server.server_port}"

robots = urllib.robotparser.RobotFileParser()
robots.parse(urlopen(base + "/robots.txt").read().decode().splitlines())

def crawl(path_budget, max_pages=50):
    queue, seen, contents, per_path = deque([base + "/"]), {base + "/"}, set(), {}
    fetched = duplicates = blocked = 0
    while queue and fetched < max_pages:
        url = queue.popleft()
        path = urlsplit(url).path
        if not robots.can_fetch("lab-crawler", url):
            blocked += 1
            continue
        per_path[path] = per_path.get(path, 0) + 1
        if path_budget and per_path[path] > path_budget:
            continue
        html = urlopen(url).read().decode()
        fetched += 1
        digest = hashlib.sha256(html.encode()).hexdigest()
        duplicates += digest in contents
        contents.add(digest)
        for link in re.findall(r'href="([^"]+)"', html):
            target = urldefrag(urljoin(url, link)).url
            if target.startswith(base) and target not in seen:
                seen.add(target)
                queue.append(target)
    print(f"budget {path_budget}: fetched {fetched}, blocked {blocked}, duplicate content {duplicates}")

crawl(path_budget=None)
crawl(path_budget=3)
server.shutdown()
EOF
python3 crawl.py
```

Expected: without a budget the crawler fetches 50 pages, almost all calendar months. With a budget of 3 per path it fetches 6. Both block the private page, and one page is a copy of another.

Links are parsed with a regular expression to keep the lab short. Use an HTML parser in real code.

### Break it

- Add a link such as `/a?session=123` and normalise it away.
- Add a one-second pause per host and measure the crawl time.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Running it

Watch pages per second, queue depth per priority, error and `429` rates per host, duplicate rate and complaints. Keep a fast way to stop crawling one host or all of them.

## Interview questions

### Basic

1. What is the frontier?
2. What is `robots.txt`?

### Intermediate

3. How do you avoid fetching a URL twice?
4. How do you stay polite with many fetchers?

### Senior and staff

5. How do you decide when to revisit a page?
6. How do you protect your own network?

### Scenario

7. Crawl throughput halved overnight. Where do you look?

## Answer outlines

### 1. Frontier

The queue of URLs to fetch, ordered by priority and politeness.

### 2. robots.txt

A site's rules for crawlers, which well-behaved ones follow.

### 3. Seen URLs

Normalise, then check a Bloom filter and a store.

### 4. Politeness

One owner per host with its own queue and delay.

### 5. Revisit

By how often it changed before and how important it is.

### 6. Own network

Block private and link-local addresses after name resolution and on every redirect.

### 7. Throughput

DNS latency, slow hosts holding workers, queue imbalance, storage backpressure and rising error rates.

## Quick recall

- Frontier: priority then per-host queues.
- One owner per host.
- Normalise, then deduplicate.
- Budgets stop traps.
- Never fetch internal addresses.

Review after 1, 3, 7, 21 and 60 days:

1. What happens if `robots.txt` returns 500?
2. What does a Bloom filter get wrong?
3. Why hash by host?

## Wrapping up and further reading

A crawler is a guest on other people's servers. Design the limits first, and the speed afterwards.

Further reading:

- [RFC 9309: Robots Exclusion Protocol](https://www.rfc-editor.org/rfc/rfc9309.html)
- [Mercator: a scalable, extensible web crawler](https://link.springer.com/article/10.1023/A:1019213109274)
- [OWASP: server-side request forgery prevention](https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html)
