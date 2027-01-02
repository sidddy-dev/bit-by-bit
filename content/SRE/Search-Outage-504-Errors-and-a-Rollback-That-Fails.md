---
title: "504s when search fails, and a rollback that fails too"
date: 2027-01-01
tags: sre, reliability, solr, aws, cloudformation, troubleshooting, interview
---

A customer's website starts returning `504 Gateway Timeout`, and site search has stopped working. The site uses a separate managed Solr cluster for search. What do you do first, what do you check, and how do you keep a search failure from taking down the rest of the site?

The short answer: first find out how much is broken and which layer is giving up. If search calls are hanging, they are probably holding your web workers, so stop calling search or give up much sooner. That brings the rest of the site back while you work on the cluster. To prevent a repeat, every call to search needs a short timeout and a limit on how many can wait at once, with a fallback when either is hit.

## Why it matters

Search is usually an optional feature. A site that cannot search is annoying. A site that cannot show its home page because search is slow is an outage.

Interviewers use this question to see whether you separate two jobs: getting users working again, and finding what broke. This version adds a third, which is why a release could neither go forward nor back.

Related notes: [reliability patterns](Reliability-Patterns.md), [proxies and timeouts](../Networking/Proxies-and-API-Gateways-Timeouts-Retries-and-WebSockets.md), [deployment strategies and rollback](../DevOps/CI-CD/Deployment-Strategies-and-Rollback.md) and [drift in infrastructure as code](../DevOps/Infrastructure%20as%20Code/State-Drift-Import-and-Refactoring.md).

## The pieces involved

```mermaid
flowchart LR
    V["Visitor"] --> P["CDN, load balancer or web server proxy"]
    P --> W["Application with a fixed number of workers"]
    W -->|"search query"| S["Solr cluster"]
    W -->|"everything else"| D["Database and cache"]
    R["Release pipeline"] -->|"stack update"| S
```

| Part | What it does |
|---|---|
| Proxy | Passes each request on and gives up after a time limit. It is what sends the `504` |
| Worker | One slot in the application that handles one request at a time. There is a fixed number |
| Solr | A search server built on Apache Lucene. A core is one index on one server; a collection is an index spread over several |
| CloudFormation | AWS's tool that creates and updates a group of resources, called a stack, from a template |
| Tag | A key and value label on a cloud resource. Scripts often use tags to find things |

`504` means that a gateway or proxy did not get a timely answer from the server behind it. The proxy is reporting somebody else's slowness, so the first question is whose.

## How it works

### How a search failure becomes a site failure

Suppose the application has 4 workers, and Solr stops answering but does not refuse connections. Each search request now holds a worker until the application gives up.

```mermaid
sequenceDiagram
    participant U as Visitors
    participant P as Proxy
    participant A as 4 workers
    participant S as Solr
    U->>P: search, search, search, search
    P->>A: all four workers taken
    A->>S: query, no answer
    U->>P: home page
    Note over P,A: no free worker
    P-->>U: 504 for the home page too
```

The home page does not use search. It fails because it cannot get a worker.

You can estimate this. The number of requests in progress is roughly the arrival rate times how long each takes. At 2 searches a second, a healthy search of 50 milliseconds uses 0.1 workers. With a 30 second wait, it needs 60.

A dependency that hangs is much worse than one that is down. A refused connection fails in milliseconds and frees the worker at once.

### What to do first

```mermaid
flowchart TD
    A["504 reported"] --> B["Which pages fail, since when, what changed?"]
    B --> C["Which layer sends the 504?"]
    C --> D{"Are calls to search hanging?"}
    D -->|yes| E["Turn search off or cut its timeout"]
    E --> F["Confirm the rest of the site works"]
    F --> G["Repair the search cluster"]
    D -->|no| H["Follow the slow dependency the logs point to"]
```

Step 1, scope it. Compare a page that searches with one that does not, and always set a time limit on your own test:

```sh
curl -s -m 20 -o /dev/null -w "%{http_code} %{time_total}s\n" https://SITE/
curl -s -m 20 -o /dev/null -w "%{http_code} %{time_total}s\n" "https://SITE/search?q=test"
```

Ask what changed at about the time it started: your own deployment, configuration, traffic, or a release by whoever runs the search cluster.

Step 2, find who is giving up. Check the proxy closest to the application. In an nginx error log, `upstream timed out` names the request and the server that did not answer. On an AWS Application Load Balancer, look at the `HTTPCode_ELB_504_Count` metric and the access logs. A CDN says in its error page or headers that it produced the error.

Step 3, check whether the workers are full. Look at busy workers, request queue length and response time on the web servers. Restarting them is tempting, and they fill up again within seconds while search still hangs.

Step 4, ask Solr directly, ideally from a web server so that you test the same network path:

```sh
curl -s -m 5 -o /dev/null -w "%{http_code} %{time_total}s\n" https://SOLR_HOST/solr/CORE/admin/ping
curl -s -m 5 "https://SOLR_HOST/solr/CORE/select?q=*:*&rows=0"
curl -s -m 5 "https://SOLR_HOST/solr/admin/collections?action=CLUSTERSTATUS"
```

The last command works only in SolrCloud mode. Add credentials if your Solr requires them. A quick error, a timeout and an empty result are three different problems.

Step 5, mitigate before you repair. Turn the search feature off, or lower its timeout to a second or two. Then check that the home page loads. Tell the customer what works and what does not.

### Repairing the cluster

Check the servers, disks, memory and Solr logs, and the history of changes. If you run the cluster with CloudFormation, read the stack's state and the first failure:

```sh
aws cloudformation describe-stacks --stack-name STACK --query "Stacks[0].StackStatus" --output text
aws cloudformation describe-stack-events --stack-name STACK --max-items 50 \
  --query "StackEvents[?contains(ResourceStatus,'FAILED')].[Timestamp,LogicalResourceId,ResourceStatusReason]" --output table
```

Events are listed newest first, so the original cause is usually near the bottom.

Reloading a Solr core is a common first try. It makes a running Solr read its configuration again and reopen the index. It does not start a server that is down, attach a missing disk or repair a stack.

### Why a rollback can fail

An update is not all or nothing. It is a series of steps, and some may change things that the old version relies on. CloudFormation can return the resources in its template to their earlier settings. It does not undo what your own scripts did, or changes made by hand.

```mermaid
flowchart TD
    A["New release starts"] --> B["A startup script renames an old tag"]
    B --> C["A later step needs a new tag on a disk"]
    C --> D["Disk was never migrated: update fails"]
    D --> E["Rollback runs the old script"]
    E --> F["Old tag is gone: rollback fails"]
    F --> G["UPDATE_ROLLBACK_FAILED"]
```

A stack in `UPDATE_ROLLBACK_FAILED` cannot be updated, and it does not recover by itself. Repair whatever blocks the rollback, then tell CloudFormation to continue:

```sh
aws cloudformation continue-update-rollback --stack-name STACK
```

Here that means adding the old tag back next to the new one. Once the stack reaches `UPDATE_ROLLBACK_COMPLETE`, run the missing migration and retry the update.

The command can also skip resources with `--resources-to-skip`. Treat that as a last resort. CloudFormation marks skipped resources as complete although nothing happened, so the template and reality no longer match.

Afterwards, check that search is really back: node health, query results and document counts. If index data was lost or is out of date, reindex, at a rate that does not overload the cluster you have just repaired.

### Making the release safe

Use expand and contract, which means adding the new thing before removing the old one:

1. Add the new tags and keep the old ones.
2. Release code that reads the new tag and falls back to the old one.
3. Check that every resource has the new tag.
4. In a later release, stop reading the old tag, and only then remove it.

Every step before the last can be rolled back.

Make the pipeline enforce the order. A script in a runbook depends on someone remembering it. A check that fails the release does not. This one lists volumes that have the old key and lack the new one, and the release should stop if it prints anything:

```sh
aws ec2 describe-volumes --filters "Name=tag-key,Values=OLD_KEY" \
  --query 'Volumes[?length(Tags[?Key==`NEW_KEY`])==`0`].VolumeId' --output text
```

A change set shows what a template change will do. It does not show what your scripts will do, so also rehearse the rollback.

## Common mistakes

| Wrong | Right | Why |
|---|---|---|
| Restarting web servers again and again | Stop or shorten the search calls | New workers hang on the same calls |
| Raising the proxy timeout | Lower the application's timeout for search | Longer waits hold workers longer |
| A circuit breaker with a long timeout | A short timeout first, then the breaker | The breaker learns of a failure only when a call ends |
| Retrying failed searches straight away | Fail fast, or retry once with backoff | Retries multiply load on something already struggling |
| Trying a core reload as the fix | Find out what is down | A reload cannot restore servers, disks or stacks |
| Renaming tags in one step | Add, migrate, remove later | The old version still needs the old name |
| Relying on a runbook step | Make the pipeline check it | Optional steps get skipped |

## Hands-on lab

Goal: watch a search failure take down a page that does not use search, then find out which protections prevent it. A second part shows a rollback that cannot finish.

You need Docker, about 1 GB of free memory and ports 8088 and 8984. Everything stays on your machine. Make an empty folder and save these four files in it.

`app.py`, a web server with only 4 workers:

```python
import json
import os
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, HTTPServer

SOLR = "http://s504-solr:8983/solr/site/select?q=*:*&rows=0"
WORKERS = 4
TIMEOUT = float(os.environ.get("SEARCH_TIMEOUT", "30"))
SLOTS = threading.Semaphore(int(os.environ.get("SEARCH_LIMIT", str(WORKERS))))
BREAKER = os.environ.get("BREAKER") == "on"
failures, open_until = 0, 0.0


def search():
    global failures, open_until
    if BREAKER and time.time() < open_until:
        return "search unavailable: breaker open"
    if not SLOTS.acquire(blocking=False):
        return "search unavailable: too many searches waiting"
    try:
        with urllib.request.urlopen(SOLR, timeout=TIMEOUT) as reply:
            found = json.load(reply)["response"]["numFound"]
        failures = 0
        return f"found {found}"
    except OSError:
        failures += 1
        if failures >= 2:
            open_until = time.time() + 15
        return "search unavailable: Solr did not answer"
    finally:
        SLOTS.release()


class Page(BaseHTTPRequestHandler):
    def do_GET(self):
        body = search() if self.path == "/search" else "home page"
        self.send_response(200)
        self.end_headers()
        self.wfile.write(body.encode() + b"\n")


class FixedPool(HTTPServer):
    """A web server with only a few workers, like a real application server."""

    request_queue_size = 128
    pool = ThreadPoolExecutor(WORKERS)

    def process_request(self, request, address):
        self.pool.submit(self.work, request, address)

    def work(self, request, address):
        try:
            self.finish_request(request, address)
        finally:
            self.shutdown_request(request)


FixedPool(("", 8000), Page).serve_forever()
```

`nginx.conf`, a proxy that gives up after 5 seconds:

```text
server {
    listen 80;
    location / {
        proxy_pass http://s504-app:8000;
        proxy_connect_timeout 2s;
        proxy_read_timeout 5s;
        proxy_next_upstream off;
    }
}
```

`try.sh`, six searches followed by one visit to the home page:

```sh
for i in 1 2 3 4 5 6; do
  curl -s -m 20 -o /dev/null -w "search %{http_code} after %{time_total}s\n" http://127.0.0.1:8088/search &
done
sleep 1
curl -s -m 20 -o /dev/null -w "home   %{http_code} after %{time_total}s\n" http://127.0.0.1:8088/
wait
```

`release.py`, a stack update in miniature:

```python
"""A stack update that changes something its rollback depends on. No AWS needed."""
import sys

node = {"role": "search"}          # set by the old release
disk = {"cluster": "blue"}         # created long ago, not managed by the update


def boot_old():
    return "role" in node and "cluster" in disk


def boot_new_careless():
    node["app:role"] = node.pop("role")          # renames its own tag first
    return "app:cluster" in disk                 # then needs a tag nobody added


def boot_new_safe():
    node["app:role"] = node["role"]              # adds, never removes
    return "app:cluster" in disk or "cluster" in disk


def update(boot_new):
    if boot_new():
        return "UPDATE_COMPLETE"
    print("update failed:   node", node, "disk", disk)
    return "UPDATE_ROLLBACK_COMPLETE" if boot_old() else "UPDATE_ROLLBACK_FAILED"


if sys.argv[1:] == ["safe"]:
    print(update(boot_new_safe), node, disk)
else:
    state = update(boot_new_careless)
    print(state)
    node["role"] = node["app:role"]              # repair: put the old tag back
    print("continue rollback:", "UPDATE_ROLLBACK_COMPLETE" if boot_old() else "UPDATE_ROLLBACK_FAILED")
    disk["app:cluster"] = disk["cluster"]        # the migration that was missing
    print("retry update:     ", update(boot_new_careless))
```

### Step 1: start it and see it healthy

```sh
docker network create s504
docker run -d --name s504-solr --network s504 -p 127.0.0.1:8984:8983 solr:9 solr-precreate site
docker run -d --name s504-app --network s504 -v "$PWD/app.py:/app.py:ro" python:3.13-slim python -u /app.py
docker run -d --name s504-web --network s504 -p 127.0.0.1:8088:80 -v "$PWD/nginx.conf:/etc/nginx/conf.d/default.conf:ro" nginx:alpine
until curl -sf -m 2 http://127.0.0.1:8984/solr/site/admin/ping >/dev/null; do sleep 2; done
sh try.sh
```

Every line shows `200` in a few milliseconds.

### Step 2: make search hang

Pausing the container freezes Solr without closing anything, which imitates a hung server:

```sh
docker pause s504-solr
sh try.sh
curl -s -m 3 -o /dev/null -w "ping %{http_code}\n" http://127.0.0.1:8984/solr/site/admin/ping
docker logs s504-web 2>&1 | grep "timed out" | tail -1
```

Expected: every search returns `504`, and so does the home page. The ping prints `000`, because nothing came back within 3 seconds. The nginx log says `upstream timed out` for `GET /`.

### Step 3: test each protection

This helper restarts the application with new settings and pauses Solr again:

```sh
app() {
  docker unpause s504-solr >/dev/null 2>&1
  docker rm -f s504-app >/dev/null
  docker run -d --name s504-app --network s504 "$@" -v "$PWD/app.py:/app.py:ro" python:3.13-slim python -u /app.py >/dev/null
  docker restart s504-web >/dev/null
  sleep 2
  docker pause s504-solr >/dev/null
}
app -e SEARCH_TIMEOUT=2;  sh try.sh
app -e SEARCH_LIMIT=2;    sh try.sh
app -e BREAKER=on;        sh try.sh; sh try.sh
app -e SEARCH_TIMEOUT=2 -e SEARCH_LIMIT=2 -e BREAKER=on; sh try.sh; sh try.sh
```

Results from the test run:

| Settings | Home page | Searches |
|---|---|---|
| None | `504` | `504` |
| Timeout 2 seconds | `200` after about 1 second | `200` with a fallback after 2 or 4 seconds |
| At most 2 searches at once | `200`, instantly | 4 get a fallback at once, 2 still get `504` |
| Breaker only | `504` | `504`, in both rounds |
| All three | `200`, instantly | Fallback; the first 2 take 2 seconds |

The breaker alone does nothing here. It opens after calls fail, and with a 30 second timeout no call has failed yet when the proxy gives up.

### Break it

- Run `app` with no settings, then `docker unpause s504-solr`, `docker stop s504-solr` and `sh try.sh`. Solr is now down instead of hanging. Searches fail in a fraction of a second and the home page stays up. Explain the difference.
- Set the timeout to 10 seconds, longer than the proxy's 5. What does the visitor get?
- Add a retry to `search()` and measure how much longer each worker is held.

### Step 4: the rollback that cannot finish

```sh
python3 release.py
python3 release.py safe
```

The first run ends in `UPDATE_ROLLBACK_FAILED`, then recovers once the old tag is put back and the migration is run. The safe version completes, because it only ever adds.

### Clean up

```sh
docker unpause s504-solr 2>/dev/null
docker rm -f s504-web s504-app s504-solr
docker network rm s504
```

## A practice scenario

This is a practice scenario, not a report of a particular event.

A platform team releases new code for its search clusters. The code expects new tag names. The team had written a script to add them, and ran it while preparing the test environments, so every test passed. The script was not part of the release steps.

In production, the update fails on older clusters. The rollback fails too, and the stacks are left unusable. A website that depends on one of them starts returning `504`, and reloading the Solr core changes nothing.

The clue is the state and its first error: the stack events show a resource that cannot be found by the name the code is looking for, first on the way forward and then on the way back. Comparing tags on a healthy cluster with a broken one shows what differs.

The team adds the old tags back beside the new ones, continues the rollback until each stack is healthy, runs the migration, retries the update and reindexes where needed.

The lesson is not that someone should have remembered the script. A test environment that was prepared by hand did not look like production, nothing stopped the release when the step was missing, and the rollback had never been tried.

Be careful with one detail. If the old tags had simply never been migrated, they should still have been there for the rollback. For the rollback to fail, something must have removed or changed them along the way. Find out what, or your fix for next time may miss it.

## Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| `504` on all pages | Workers held by a slow dependency | Busy workers, and which upstream times out |
| `504` only on search | Search is slow, the rest is protected | Solr response time directly |
| Instant errors, no `504` | Search refuses connections | Is the process or load balancer up? |
| Ping works, queries are slow | Heavy queries, memory pressure or a rebuild | Solr logs, memory and query times |
| Search returns nothing after recovery | Index lost or not rebuilt | Document counts against the source |
| Stack in `UPDATE_ROLLBACK_FAILED` | Rollback is blocked | The first failed event |
| Worked in test, failed in production | The environments differ | Tags and manual steps in each |

## At scale

- Put a timeout on every network call, and make it shorter than the proxy's timeout. In Solr, the `timeAllowed` parameter also limits search time and can return partial results.
- Give search its own limit on waiting requests, so that it can never use every worker.
- Serve a fallback: a message, cached popular results or links to categories.
- Queue content changes while search is down and index them later.
- Count fallbacks and alert on them. A page that returns `200` with "search unavailable" will not show up in an error rate.
- Alert on search latency from the application's side, before customers report it.
- Release to one cluster first, check it, and stop the pipeline automatically on failure.
- Rehearse rollback on a copy that looks like your oldest cluster, not your newest.

The trade-offs are real. A short timeout cuts off some slow but valid searches. A low limit rejects searches during a busy minute. Choose the numbers from measured latency, not from habit.

## Interview questions

Core:

1. What does `504 Gateway Timeout` tell you, and how does it differ from `502` and `503`?
2. Why can a broken search service stop the home page from loading?
3. Why is a hanging dependency worse than one that is down?

Working level:

4. A customer's site returns `504` and search has stopped. It uses a separate Solr cluster. What do you do first, and what do you check?
5. Follow up: how do you keep this from taking down the rest of the site?
6. Follow up: you added a circuit breaker and the site still failed. Why?
7. Someone reloaded the Solr core and nothing changed. What does that tell you?

Senior:

8. A release failed and the rollback failed too. How can that happen?
9. How do you recover a stack in `UPDATE_ROLLBACK_FAILED`?
10. How would you design a change that renames something live infrastructure depends on?
11. Testing passed and production failed. What would you change in the process?

## Answer outlines

1. A proxy waited too long for the server behind it. `502` is an invalid or refused answer. `503` is a service saying it cannot take the request now.
2. Requests waiting on search hold the workers, so requests that never use search cannot get one.
3. A refused connection frees the worker at once. A hang holds it for the whole timeout.
4. Scope the failure and ask what changed, find the layer that times out, check worker use and Solr directly with time limits, turn search off to restore the site, then repair the cluster. In short: "First I would find out whether everything fails or only search, and who is timing out. If search calls are holding workers, I stop them, which brings the site back. Then I work on the cluster, starting with what changed."
5. A short timeout, a limit on searches in progress, a circuit breaker and a fallback. Test it by making search hang, not only by stopping it.
6. The timeout was longer than the proxy's, so calls never counted as failed in time. Or nothing limited the first wave.
7. The fault is probably below the core: a server, disk, network or configuration it cannot reload.
8. The update changed something the old version needs, such as data, a schema or a tag, or something was changed outside the tool.
9. Read the first failure, repair the blocker, run `continue-update-rollback`, and skip resources only as a last resort. Then fix the original problem and retry.
10. Expand and contract: add the new name, read both, migrate, verify, remove later.
11. Make tests start from production-like state, make required steps part of the pipeline with a check that blocks, rehearse rollback and release to one cluster first.

## Quick recall

- A `504` is somebody else's slowness.
- Hanging is worse than down.
- Restore the site first, then repair search.
- Timeout, limit, breaker, fallback.
- A breaker needs a short timeout to work.
- Add before you remove.
- A failed rollback needs a repair, then `continue-update-rollback`.

Review after 1, 3, 7, 21 and 60 days:

1. Why does the home page fail when only search is broken?
2. What is your first mitigation?
3. Why did the breaker alone not help in the lab?
4. Why can a rollback fail?
5. What must the pipeline do about a required migration?

Answers: all workers are waiting on search; stop calling search or cut its timeout; no call had failed yet when the proxy gave up; the update changed something the old version needs; check for it and stop the release if it is missing.

## Wrapping up and further reading

Treat search as something that will fail, and decide now what your site shows when it does. Treat rollback the same way: if you have not tried it, you do not know that you have one.

Further reading:

- [Continue rolling back an update](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/using-cfn-updating-stacks-continueupdaterollback.html)
- [ContinueUpdateRollback API](https://docs.aws.amazon.com/AWSCloudFormation/latest/APIReference/API_ContinueUpdateRollback.html), including what skipping does
- [Solr ping handler](https://solr.apache.org/guide/solr/latest/deployment-guide/ping.html) and [common query parameters](https://solr.apache.org/guide/solr/latest/query-guide/common-query-parameters.html)
- [nginx proxy module](https://nginx.org/en/docs/http/ngx_http_proxy_module.html)
- [HTTP semantics, RFC 9110](https://www.rfc-editor.org/rfc/rfc9110.html)
- [Circuit breaker](https://martinfowler.com/bliki/CircuitBreaker.html) and [parallel change](https://martinfowler.com/bliki/ParallelChange.html)
- [Timeouts, retries and backoff with jitter](https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/)
