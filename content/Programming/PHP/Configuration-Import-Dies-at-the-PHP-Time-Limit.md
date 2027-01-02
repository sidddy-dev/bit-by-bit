---
title: "A configuration import dies at PHP's time limit: should you raise it?"
date: 2026-12-31
tags: php, drupal, performance, memcached, troubleshooting, interview
---

A deployment for a PHP content site fails. A configuration import step, which loads large layout definitions into the database, runs until it hits a 10-minute PHP execution limit and dies. The site has a database and a Memcached layer. A teammate suggests raising the time limit. What do you do first, and what do you check?

The short answer: first find out what state the half-finished import left behind. Then find out what the limit counts. On a normal Linux server it counts CPU time, not waiting, so reaching it means PHP itself was busy for ten minutes. Measure where that work goes and how much one process is asked to do before you change any limit.

## Why it matters

Long imports and migrations sit inside deployments, so one slow step blocks a release and can leave a site half changed. Interviewers like this question because the quick fix is tempting and the error messages point in the wrong direction.

It connects to [deployment and rollback](../../DevOps/CI-CD/Deployment-Strategies-and-Rollback.md), [Linux performance analysis](../../Linux/Linux-Performance-Analysis-USE-perf-and-Flame-Graphs.md) and [designing a distributed cache](../../Software%20Engineering/System%20Design/Design-a-Distributed-Cache.md). The examples use Drupal, but most of it applies to any long PHP job.

## The pieces involved

```mermaid
flowchart TD
    H["Deployment step"] --> P["Drush parent process"]
    P -->|"starts it and reads JSON back"| C["Batch process<br/>has its own time budget"]
    C --> D[("Database")]
    C --> M[("Memcached")]
    C -.-> X["External services"]
    C -->|"memory running low"| E["Exit, and the parent starts a new one"]
```

- **Drupal** is a content system written in PHP. A **configuration import** loads settings and definitions from files into its database.
- **Drush** is Drupal's command line tool.
- A **batch** is a long job cut into **operations**. Drush runs them in a separate **sub-process**, and starts another one when needed.
- **Memcached** is a cache held in memory. It refuses a single item over [1 MB by default](https://github.com/memcached/memcached/blob/master/doc/memcached.1).

The parent does little work. It starts a child, waits, and reads the result.

## How it works

### First, check what the failure left behind

An import that stops halfway is not undone for you. Before you run it again or let traffic reach the site, ask what changed, and whether you can restore the database from a backup taken before the deployment.

```bash
drush config:status
```

### The last error is not the first one

The end of the log often says `Unable to decode output into JSON`. The parent expected a JSON result from the child and got a fatal error instead. Find the first fatal error, which may be above this line or printed inside the same message:

```text
PHP Fatal error:  Maximum execution time of 600 seconds exceeded in ...
```

The file named there is where PHP was when time ran out. It is one sample, not an explanation.

### What the limit counts

The [PHP manual](https://www.php.net/manual/en/function.set-time-limit.php) says time spent waiting, such as on database queries or network calls, does not count, while CPU-bound work does. PHP's [timer on Linux](https://github.com/php/php-src/blob/PHP-8.3/Zend/zend_execute_API.c) measures CPU time.

| What the process is doing | Counts towards the limit? |
|---|---|
| Waiting for a database server to answer | No |
| Waiting for an HTTP call | No |
| Sleeping | No |
| Turning rows into objects, encoding or decoding JSON | Yes |
| Serialising and compressing cache items | Yes |

So a process that dies at a 600-second limit after 20 minutes on the clock spent about half its time computing. "It is waiting on an API" cannot by itself use up this limit.

There are exceptions where the timer measures real time: Windows, Apple Silicon Macs and PHP builds with Zend max execution timers, which thread-safe Linux builds use. Check yours:

```bash
php -i | grep -E 'Thread Safety|Zend Max Execution Timers'
```

### Find out who set the limit

PHP on the command line [starts with no time limit](https://github.com/php/php-src/blob/PHP-8.3/sapi/cli/php_cli.c), whatever `php.ini` says. If your job has one, something set it while running, or passed it with `-d`.

```bash
drush php:eval 'print ini_get("max_execution_time") . PHP_EOL;'
grep -rnE 'set_time_limit|max_execution_time' web/sites web/modules/custom vendor/bin
```

Also read the deployment script and any wrapper around `php` or `drush`.

### Why smaller batches and more memory may not help

Each PHP process has its own time budget. Drush [starts a new batch process only when memory runs low](https://github.com/drush-ops/drush/blob/13.x/includes/batch.inc), at a little over 60% of `memory_limit`.

This has two surprising effects:

- More memory keeps one process alive longer, so it piles up more CPU time and is more likely to hit the limit.
- Smaller operations do not by themselves start a new process. They only give Drush more chances to check memory.

And if one operation loops over everything itself, Drush cannot break it up at all.

### What "item too big" really means

A large site may log `Memcache set failed ... ITEM TOO BIG`. It looks like the cause: the item was not cached, so it is rebuilt again and again. Check before you believe that.

The Drupal Memcache module [splits a value that is too large into chunks](https://git.drupalcode.org/project/memcache/-/blob/8.x-2.9/src/MemcacheBackend.php) and stores those. The warning is written when the first, whole attempt fails. In release 8.x-2.9 it also says the site is running without the cache while the server is unreachable, which is not what happened.

The split costs extra work, and it can still fail if a chunk is refused. So read the item back, and check the server's limit and which cache is really in use:

```bash
printf 'stats settings\r\nquit\r\n' | nc <memcached-host> 11211 | grep item_size_max
drush php:eval 'print get_class(\Drupal::cache("entity")) . PHP_EOL;'
```

Only the first such failure in a request is logged, unless the module's debug setting is on. One warning does not tell you how often it happens.

### Measure before you change anything

`<import-command>` stands for your import command.

**1. Compare CPU time with clock time**, in a test environment with production-like content:

```bash
time drush <import-command>
```

If `user` plus `sys` is close to `real`, you have a computing problem. If it is far smaller, much of the time is waiting, which slows the deployment but does not use up the limit.

**2. Time one item.** If the log shows each item taking a minute, you know what to profile and how many items fit in the limit.

**3. Profile one slow item** with a PHP profiler such as [Xdebug](https://xdebug.org/docs/profiler) or SPX. Look for the same work repeated, very large arrays, recursion and repeated encoding.

**4. Change one thing and measure again.**

### Fix it

| What you find | What to change |
|---|---|
| Each item is expensive to compute | Make it cheaper: reuse results, skip unchanged items |
| One process runs many operations | Let it recycle sooner, or split the import into several commands |
| You own the batch code | Reset the timer in each operation |
| One operation does everything | Break it into real operations |
| The release cannot wait | Raise the limit for this one job, and keep investigating |

Calling `set_time_limit()` [restarts the counter from zero](https://www.php.net/manual/en/function.set-time-limit.php). Drupal has [a helper](https://github.com/drupal/core/blob/11.x/lib/Drupal/Component/Utility/Environment.php) that does so only when a limit already exists:

```php
\Drupal\Component\Utility\Environment::setTimeLimit(240);
```

The limit then applies to each operation, which still catches one that is stuck.

To change memory or time for one job, read an environment variable in `settings.php`. The sub-processes inherit it, while a `php -d` option on the parent may not reach them.

```php
if (PHP_SAPI === 'cli' && getenv('IMPORT_MEMORY')) {
  ini_set('memory_limit', getenv('IMPORT_MEMORY'));
}
```

Do not set memory so low that one operation cannot fit.

## Common mistakes

| Wrong | Right | Why |
|---|---|---|
| Raise the limit first | Measure where the CPU goes | The job stays slow and will hit the next limit |
| Run it again at once | Check the half-finished state first | The import is not rolled back for you |
| "The API is slow, so we time out" | Compare CPU and clock time | Waiting does not count on Linux |
| Blame the file in the fatal error | Profile a whole item | It is only where the clock ran out |
| "Item too big, so it was never cached" | Read it back | The module splits large items |
| Add memory to a batch that times out | Check when the process recycles | It may live longer and fail |
| Edit `max_execution_time` in `php.ini` | Find the runtime setting | The command line ignores it |

## Hands-on lab

Goal: reproduce both error messages, see that waiting does not count, fix the failure by giving the job less memory, and watch a "too big" item get cached.

You need Docker, about 2 GB of disk and internet access to build. It runs a real Drupal site with Drush and Memcached. The limit is 9 seconds instead of 600.

### Setup

```bash
LAB=$(mktemp -d) && cd "$LAB" && mkdir import_lab

cat > import_lab/import_lab.info.yml <<'EOF'
name: Import lab
type: module
core_version_requirement: ^11
EOF

cat > import_lab/import_lab.module <<'EOF'
<?php

function import_lab_cpu_seconds(): float {
  $u = getrusage();
  return $u['ru_utime.tv_sec'] + $u['ru_stime.tv_sec']
    + ($u['ru_utime.tv_usec'] + $u['ru_stime.tv_usec']) / 1e6;
}

// One operation: 2 seconds of work, and 20 MB that is never freed.
function import_lab_item(int $i, string $kind, &$context): void {
  static $held = [];
  if ($kind === 'wait') {
    sleep(2);
  }
  else {
    $end = import_lab_cpu_seconds() + 2;
    while (import_lab_cpu_seconds() < $end) {
      md5(str_repeat('x', 100000));
    }
  }
  $held[] = str_repeat('x', 20 * 1024 * 1024);
  fwrite(STDERR, sprintf("item %d  process %d  cpu used %.0f s\n", $i, getmypid(), import_lab_cpu_seconds()));
}
EOF

cat > import.php <<'EOF'
<?php
$kind = $extra[0] ?? 'compute';
$operations = [];
foreach (range(1, 8) as $i) {
  $operations[] = ['import_lab_item', [$i, $kind]];
}
batch_set(['operations' => $operations]);
drush_backend_batch_process();
EOF

cat > Dockerfile <<'EOF'
FROM drupal:11-php8.3
RUN apt-get update \
  && apt-get install -y libmemcached-dev zlib1g-dev libssl-dev netcat-openbsd \
  && yes '' | pecl install memcached \
  && docker-php-ext-enable memcached
RUN composer require --working-dir=/opt/drupal drush/drush drupal/memcache:2.9
COPY import_lab /opt/drupal/web/modules/custom/import_lab
COPY import.php /opt/drupal/import.php
EOF

docker build -q -t import-lab .
docker network create import-lab
docker run -d --name lab-memcached --network import-lab memcached:1.6
docker run -d --name lab-drupal --network import-lab import-lab sleep infinity

dr() { docker exec -w /opt/drupal -e LAB_LIMIT -e LAB_MEMORY lab-drupal vendor/bin/drush "$@"; }
dr site:install minimal --db-url=sqlite://sites/default/files/.ht.sqlite -y
dr pm:install import_lab -y

docker exec -i -w /opt/drupal lab-drupal sh -c \
  'chmod u+w web/sites/default web/sites/default/settings.php && cat >> web/sites/default/settings.php' <<'EOF'
if (PHP_SAPI === 'cli') {
  set_time_limit((int) (getenv('LAB_LIMIT') ?: 9));
  ini_set('memory_limit', getenv('LAB_MEMORY') ?: '1G');
}
EOF
```

### Step 1: reproduce the failure

```bash
dr php:script import.php
```

Expected: one process runs about four items, then `Maximum execution time of 9 seconds exceeded`, followed by `Unable to decode output into JSON`.

### Step 2: waiting does not count

The same eight items now sleep for 2 seconds each instead of computing.

```bash
docker exec -w /opt/drupal lab-drupal bash -c 'time vendor/bin/drush php:script import.php wait'
```

Expected: all eight finish in one process. `real` is over 16 seconds, well past the limit, while `user` plus `sys` is small.

### Step 3: fix it with less memory

```bash
LAB_MEMORY=128M dr php:script import.php
```

Expected: Drush reports that it is starting a new thread, the process number changes, and all eight items finish. The limit is still 9 seconds.

### Step 4: raise the limit, for comparison

```bash
LAB_LIMIT=60 dr php:script import.php
```

Expected: it finishes in one process. It takes the same CPU time as before. Nothing got faster.

### Step 5: the item that is too big

Turn on the cache module and point one cache at Memcached.

```bash
dr pm:install memcache -y
docker exec -i -w /opt/drupal lab-drupal sh -c 'cat >> web/sites/default/settings.php' <<'EOF'
$settings['memcache']['servers'] = ['lab-memcached:11211' => 'default'];
$settings['cache']['bins']['data'] = 'cache.backend.memcache';
EOF
dr cache:rebuild

dr php:eval '\Drupal::cache("data")->set("lab:big", random_bytes(3000000));'
dr php:eval 'var_dump(\Drupal::cache("data")->get("lab:big") !== FALSE);'
```

Expected: the first command logs an error containing `ITEM TOO BIG`, with text about an unreachable server. The second prints `bool(true)`: the value was stored in chunks.

### Break it

Restart Memcached with a limit smaller than one chunk, then repeat.

```bash
docker rm -f lab-memcached
docker run -d --name lab-memcached --network import-lab memcached:1.6 -I 256k -o slab_chunk_max=64
sleep 2
dr php:eval '\Drupal::cache("data")->set("lab:big", random_bytes(3000000));'
dr php:eval 'var_dump(\Drupal::cache("data")->get("lab:big") !== FALSE);'
```

Expected: the same `ITEM TOO BIG` error, but now `bool(false)`. The message alone cannot tell these two cases apart.

### Clean up

```bash
docker rm -f lab-drupal lab-memcached
docker network rm import-lab
docker image rm import-lab
cd / && rm -rf "$LAB"
```

## A practice scenario

A deployment to a test environment of a multilingual site fails. The import dies at the ten-minute limit, and the log has an `ITEM TOO BIG` warning for one large layout. Someone makes the batches smaller and gives PHP more memory. It fails again, this time in a different file. Each content item takes more than a minute to rebuild.

It is tempting to blame the cache, or an external build service. The clues say to slow down. The limit counts CPU, so waiting on a service cannot fill it. The warning does not prove the item was left uncached. More memory can keep a single process running longer.

No cause is proven at this point. The next step is to compare CPU with clock time, profile one item and check when the batch process restarts. Then change one thing. It counts as solved when the import completes more than once, with clear room under the limit, and a measurement explains the difference.

## Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| `Unable to decode output into JSON` | The child process died | The first fatal error, above or inside it |
| `Maximum execution time` | Too much CPU in one process | CPU time, items per process |
| Fails only with more memory | The process no longer recycles | Memory limit, new thread notices |
| `Allowed memory size exhausted` | One operation is too big, or a leak | Memory per operation |
| `ITEM TOO BIG` | A value over the server's item limit | Read it back, `item_size_max` |
| Slow, but never times out | Time spent waiting | Slow query log, call timings |
| Passes in test, fails in production | Less content in test | Item counts, languages, sizes |

## At scale

- Record how long each import takes, and alert well before it nears a limit.
- Test with production-like content, including the number of languages.
- Keep long rebuilds resumable, and consider running them as a separate job after the deployment. The trade-off is a period when old and new data exist side by side.
- Back up before an import, and practise restoring.
- Keep limits. Without one, a loop that never ends holds the deployment until something else kills it.

## Interview questions

Answer each aloud before reading the outlines.

### Core

1. What does `max_execution_time` measure on Linux?
2. Why might a command line job have a time limit when PHP's default there is none?

### Deeper

3. A configuration import dies at a 10-minute PHP limit, and a teammate suggests raising it. What do you do first, and what do you check?
4. Giving the job more memory made no difference, or made it worse. Why?
5. The log says an item was too big for Memcached. Is that your cause?

### Senior and staff

6. When is raising the limit the right call?
7. How would you stop this from blocking releases again?

## Answer outlines

### 1. What it measures

CPU time of the process, not clock time. Waiting is excluded. Some builds and platforms measure real time.

### 2. Where it comes from

`set_time_limit()`, `ini_set()` or `-d`, from settings, a module or a wrapper.

### 3. The import

Protect the site: check the half-finished state. Find the first error. Confirm what sets the limit. Compare CPU and clock time, time one item and profile it. Check how operations are split across processes and what the cache really does. Change one thing and measure.

- Follow-up: the API is slow. Is that it? Not for this limit, if it counts CPU time.
- Follow-up: you must ship today. Raise it for this job only, with a bound, and say the cause is open.

### 4. Memory

Drush recycles a process when memory runs low. More memory means more operations in one process and more CPU time there.

### 5. The warning

Not proven. The Drupal module splits large values. Read the item back and check the server limit.

### 6. Raising the limit

When the work is measured, legitimate and bounded, or as a short-term unblock with an owner for the real fix.

### 7. Prevention

Duration metrics and alerts, realistic test data, resumable operations, a restore path and a budget for import time.

## Quick recall

- On Linux the limit counts CPU time, not waiting.
- The command line starts with no limit, so find who set one.
- A new batch process starts when memory runs low, not when time does.
- "Item too big" does not prove "not cached".
- A JSON decode error usually hides an earlier fatal error.

Review these after 1, 3, 7, 21 and 60 days:

1. Which work counts towards the time limit?
2. Why can less memory make a batch succeed?
3. How do you compare CPU time with clock time?
4. What do you check before running a failed import again?
5. When would you still raise the limit?

## Wrapping up and further reading

Before you move a limit, find out what it is counting. Steps 1 to 3 of the lab show why: the same work fails, waits past the limit without trouble, and then succeeds with less memory.

Further reading:

- [PHP manual: set_time_limit](https://www.php.net/manual/en/function.set-time-limit.php)
- [PHP source: the command line's fixed settings](https://github.com/php/php-src/blob/PHP-8.3/sapi/cli/php_cli.c)
- [Drush source: batch processing](https://github.com/drush-ops/drush/blob/13.x/includes/batch.inc)
- [Drupal Memcache module source](https://git.drupalcode.org/project/memcache/-/blob/8.x-2.9/src/MemcacheBackend.php)
- [Memcached manual page](https://github.com/memcached/memcached/blob/master/doc/memcached.1)
- [Xdebug: profiling](https://xdebug.org/docs/profiler)
