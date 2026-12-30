---
title: "Shell and text processing: pipelines, quoting, grep, sed, awk and jq"
date: 2026-12-29
tags: linux, shell, bash, awk, sed, jq, text processing, interview
---

You have a log file with a few million lines and a question: which client is causing the errors? You could write a program. Or you could join four small commands with pipes and have the answer before the program's first compile. When does that work, and why do shell scripts break in such surprising ways?

The short answer is that the shell connects small programs that each do one job, passing text from one to the next. It is fast to write and powerful. The surprises come from what the shell does to your line before any program runs: it splits words, expands patterns and hides failures unless you ask it not to.

## Why it matters

Shell commands are how you investigate a production host, and shell scripts run many builds, deployments and cron jobs. Infrastructure interviews often ask you to pull numbers out of a log on the spot, and a short script with an unquoted variable can destroy data.

This article supports the [troubleshooting playbook](Linux-Troubleshooting-Playbook.md) and builds on [processes](Process_And_Threads.md) and [filesystems](Filesystems-Inodes-and-the-Page-Cache.md). A later article in the programming track goes deeper into writing safe Bash. The behavior described here was checked with Bash 5.2 on Ubuntu unless noted.

## How a command line works

Every process starts with three streams: standard input (0), standard output (1) and standard error (2). A pipe connects one program's output to the next program's input.

```mermaid
flowchart LR
    F["access.log"] --> A["awk: pick the client field"]
    A -->|stdout| S["sort: group equal lines"]
    S -->|stdout| U["uniq -c: count each group"]
    U -->|stdout| R["sort -rn: biggest first"]
    R --> T["terminal"]
    A -.->|stderr goes straight to the terminal| T
```

The programs run at the same time, and data flows through as it is produced. Only standard output goes down the pipe, so error messages still reach your screen.

The examples use this small log, with fields for time, client address, method, path, status and milliseconds:

```text
2026-12-29T10:00:01Z 10.0.0.1 GET /api/users 200 12
2026-12-29T10:00:02Z 10.0.0.2 GET /api/orders 500 840
2026-12-29T10:00:03Z 10.0.0.1 POST /api/orders 201 95
```

The full file has ten lines and is created in the lab.

```console
$ awk '{print $2}' access.log | sort | uniq -c | sort -rn | head -3
      4 10.0.0.1
      3 10.0.0.2
      2 10.0.0.3
```

The first `sort` is needed because `uniq` only merges neighbouring lines. Without it the same address is counted in several separate pieces.

## Quoting and expansion

Before a program starts, the shell rewrites your line. The program receives the result, never what you typed.

```mermaid
flowchart TD
    L["The line you typed"] --> V["Expand variables, command output and arithmetic"]
    V --> W["Split unquoted results into words"]
    W --> G["Expand unquoted patterns such as * into file names"]
    G --> Q["Remove quotes"]
    Q --> E["Run the program with these arguments"]
```

This is simplified. Brace and tilde expansion happen first.

| You write | The shell does |
|---|---|
| `'$HOME'` | Nothing. Everything in single quotes is literal |
| `"$HOME"` | Expands the variable, keeps it as one word |
| `$HOME` | Expands, then splits into words and expands patterns |

A file called `my report.txt` shows the difference:

```console
$ f="my report.txt"
$ ls $f
ls: cannot access 'my': No such file or directory
ls: cannot access 'report.txt': No such file or directory
$ ls "$f"
my report.txt
```

The rule that prevents most bugs: put double quotes around every variable and command substitution, unless you have a reason not to.

```bash
cp "$source" "$destination"
for file in ./*.log; do wc -l "$file"; done
today="$(date +%F)"
```

For a list of arguments use an array, not a string:

```bash
args=(--exclude '*.tmp' --exclude 'cache dir')
tar "${args[@]}" -czf backup.tar.gz data/
```

`"$@"` passes a script's arguments on exactly as received.

## Redirection and exit status

### Redirection

```bash
command > out.txt           # stdout to a file, replacing it
command >> out.txt          # append
command 2> err.txt          # stderr only
command > all.txt 2>&1      # both into the file
command < input.txt         # stdin from a file
```

Order matters, because redirections are applied from left to right. `2>&1` means "send stderr to wherever stdout points now".

```console
$ ls /nope > a.txt 2>&1          # the error goes into a.txt
$ ls /nope 2>&1 > b.txt          # the error appears on screen, b.txt is empty
ls: cannot access '/nope': No such file or directory
```

### Exit status

Every command returns a number. 0 means success and anything else means failure. `$?` holds the last one. By convention, 126 means found but not executable, 127 means not found, and 128 plus a number means ended by that signal.

`&&` runs the next command on success and `||` on failure.

### Pipelines hide failures

By default, a pipeline's status is that of its last command only.

```console
$ false | true; echo $?
0
$ set -o pipefail; false | true; echo $?
1
```

In Bash, `"${PIPESTATUS[@]}"` lists the status of each stage.

Without `pipefail`, a command such as `pg_dump mydb | gzip > backup.gz` reports success even when the dump fails, leaving you with a useless backup.

## grep, sed and awk

Use `grep` to find lines, `sed` to edit them and `awk` to work with fields and totals.

### grep

```bash
grep -E ' 5[0-9]{2} ' access.log     # lines with a 5xx status
grep -c ' 500 ' access.log           # count matching lines
grep -rn "timeout" /etc/myapp        # search a folder, show line numbers
grep -v '/health' access.log         # everything that does not match
grep -C 3 "panic" app.log            # three lines of context either side
grep -F '10.0.0.1' access.log        # plain text, not a pattern
```

`grep` exits with 0 if it matched, 1 if it did not and 2 on an error. A script that treats every non-zero status as "not found" will miss a missing file.

### sed

`sed` applies editing commands to a stream, line by line.

```bash
sed -n '2,3p' access.log                              # print lines 2 to 3
sed -E 's/ 10\.0\.0\.[0-9]+ / x.x.x.x /' access.log   # mask addresses
sed -i.bak 's/^port=.*/port=8080/' app.conf           # edit a file, keep a copy
```

`sed -i` differs between systems. GNU `sed` on Linux accepts `-i` alone, while the `sed` on macOS needs a suffix argument. Writing `-i.bak` works on both.

### awk

`awk` splits each line into fields, `$1`, `$2` and so on, and runs `pattern { action }` rules. It has variables and associative arrays, which are tables indexed by text.

Errors and totals per path:

```console
$ awk '$5 >= 500 { errors[$4]++ } { total[$4]++ }
       END { for (p in total) printf "%s %d/%d\n", p, errors[p], total[p] }' access.log | sort
/api/orders 3/5
/api/users 0/4
/health 0/1
```

Average response time per path:

```console
$ awk '{ sum[$4] += $6; n[$4]++ }
       END { for (p in n) printf "%-12s %.1f ms\n", p, sum[p]/n[p] }' access.log | sort -k2 -rn
/api/orders  693.0 ms
/api/users   11.5 ms
/health      1.0 ms
```

The `for (p in n)` order is not defined, so sort the output.

A 90th percentile, using the nearest rank method:

```bash
awk '{print $6}' access.log | sort -n |
  awk '{ v[NR] = $1 } END { i = int(NR * 0.9); if (i < NR * 0.9) i++; print v[i] }'
```

For this log it prints 910: nine of the ten requests took 910 ms or less.

Ubuntu's default `awk` is `mawk`. GNU `awk` (`gawk`) has extra functions, so stick to standard features in portable scripts.

## jq for JSON

Many logs and APIs use JSON. Splitting JSON with `grep` or `awk` breaks as soon as field order or spacing changes. `jq` parses it properly. Here each log line is one JSON object:

```console
$ head -1 access.jsonl
{"time":"2026-12-29T10:00:01Z","ip":"10.0.0.1","path":"/api/users","status":200,"ms":12}
```

Filter and print chosen fields as tab-separated text:

```console
$ jq -r 'select(.status >= 500) | [.time, .path, .status] | @tsv' access.jsonl
2026-12-29T10:00:02Z	/api/orders	500
2026-12-29T10:00:05Z	/api/orders	500
2026-12-29T10:00:10Z	/api/orders	503
```

Group and summarise. `-s` reads all the input into one array:

```console
$ jq -s -c 'group_by(.path) | map({path: .[0].path, count: length, max_ms: (map(.ms) | max)})' access.jsonl
[{"path":"/api/orders","count":5,"max_ms":1500},{"path":"/api/users","count":4,"max_ms":15},{"path":"/health","count":1,"max_ms":1}]
```

`-s` holds everything in memory, so avoid it on very large files.

Pass shell values in with `--arg`, never by building the program from strings:

```bash
jq -c --arg p "$wanted" 'select(.path == $p)' access.jsonl
```

`-r` prints raw strings without JSON quotes, and `-e` sets a failing exit status when the result is false or null, which is useful in scripts.

## Safer scripts

A common starting point:

```bash
#!/usr/bin/env bash
set -euo pipefail

: "${BACKUP_DIR:?BACKUP_DIR must be set}"

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

tar -czf "$work/config.tar.gz" -C /etc myapp
mv "$work/config.tar.gz" "$BACKUP_DIR/"
```

| Part | What it does |
|---|---|
| `set -e` | Exit when a command fails |
| `set -u` | Treat an unset variable as an error |
| `set -o pipefail` | A pipeline fails if any stage fails |
| `${VAR:?message}` | Stop if the variable is unset or empty |
| `mktemp -d` | A private temporary folder with an unpredictable name |
| `trap ... EXIT` | Clean up however the script ends |

### set -e is not a safety net

It has surprising exceptions. These are real results:

- Inside a function called by `if`, a failing command does not stop the function.
- `local x=$(false)` continues, because the status is that of `local`, which succeeded. Declare first, then assign.
- `((n++))` when `n` is 0 returns a failing status and ends the script. Write `n=$((n + 1))`.

So still check the results that matter:

```bash
if ! pg_dump mydb > dump.sql; then
  echo "dump failed" >&2
  exit 1
fi
```

### set -u does not catch empty values

`set -u` stops on a variable that was never set. A variable set to an empty string passes. For anything used in a path to delete, use `${VAR:?}`:

```bash
rm -rf "${BUILD_DIR:?}/cache"
```

Run `shellcheck` on your scripts. It finds quoting and many other mistakes before they run.

## Common mistakes

### Changing variables inside a pipeline

Wrong, because the loop runs in a subshell, a copy of the shell, and its changes are lost:

```bash
count=0
grep ' 500 ' access.log | while read -r line; do count=$((count+1)); done
echo "$count"                      # prints 0
```

Right, so that the loop runs in the current shell:

```bash
count=0
while read -r line; do count=$((count+1)); done < <(grep ' 500 ' access.log)
echo "$count"                      # prints 2
```

### Looping over ls

Wrong: `for f in $(ls *.log)`. It breaks on spaces. Right: `for f in ./*.log`. For folders in a tree, pass names separated by a null byte:

```bash
find . -name '*.log' -print0 | xargs -0 wc -l
```

### Reading lines carelessly

`read` without `-r` treats backslashes specially, and without `IFS=` trims leading and trailing spaces.

```bash
while IFS= read -r line; do printf '%s\n' "$line"; done < file.txt
```

### Running text from outside as code

Wrong: `eval "$user_input"`, or `ssh host "rm $file"` with an unchecked name. Treat outside input as data: quote it, validate it and pass it as an argument.

### Putting secrets on the command line

Arguments can be seen by other users with `ps` and end up in shell history. Read secrets from a file with tight permissions or from a secrets manager.

## Hands-on lab

Goal: answer questions from a log with pipelines and `jq`, then repair a broken script.

You need Docker. Nothing needs extra privileges.

```bash
docker run --rm -it ubuntu:24.04 bash
```

Inside the container:

```bash
apt-get update && apt-get install -y jq
mkdir /lab && cd /lab
cat > access.log <<'EOF'
2026-12-29T10:00:01Z 10.0.0.1 GET /api/users 200 12
2026-12-29T10:00:02Z 10.0.0.2 GET /api/orders 500 840
2026-12-29T10:00:03Z 10.0.0.1 POST /api/orders 201 95
2026-12-29T10:00:04Z 10.0.0.3 GET /api/users 200 15
2026-12-29T10:00:05Z 10.0.0.2 GET /api/orders 500 910
2026-12-29T10:00:06Z 10.0.0.1 GET /health 200 1
2026-12-29T10:00:07Z 10.0.0.4 GET /api/users 404 8
2026-12-29T10:00:08Z 10.0.0.2 GET /api/orders 200 120
2026-12-29T10:00:09Z 10.0.0.1 GET /api/users 200 11
2026-12-29T10:00:10Z 10.0.0.3 GET /api/orders 503 1500
EOF
awk '{ printf "{\"time\":\"%s\",\"ip\":\"%s\",\"path\":\"%s\",\"status\":%s,\"ms\":%s}\n", $1, $2, $4, $5, $6 }' access.log > access.jsonl
```

The `awk` line that builds JSON is safe only because these values contain no quotes or backslashes.

### Exercises

Write one pipeline for each, then check your answer.

- Which client address made the most requests? Expected: `10.0.0.1`, with 4.
- How many requests returned a 5xx status? Expected: 3.
- What was the slowest request to `/api/orders`? Expected: 1500 ms.
- Which clients saw at least one 500? Expected: `10.0.0.2`.

Then answer the second and third with `jq` and `access.jsonl`.

### Break it

This script should count the 500 errors in a log. Create it and run it:

```bash
cp access.log "my access.log"
cat > count.sh <<'EOF'
#!/bin/bash
errors=0
log="my access.log"
cat $log | while read -r line; do
  case $line in *" 500 "*) errors=$((errors+1)) ;; esac
done
echo "errors: $errors"
EOF
bash count.sh; echo "exit=$?"
```

It prints an error from `cat`, reports 0 errors and exits successfully. There are three separate problems. Explain each, fix it until it prints `errors: 2`, and make it fail properly if the file is missing.

### Cleanup

Type `exit`. The container and everything in it is removed.

## A real incident: a launcher script that deleted user files

This comes from a public issue reported against Steam for Linux in January 2015.

Symptom: a user had moved Steam's folder to another drive and linked to it. After starting Steam, they found that it had apparently deleted everything their account owned, including a mounted backup drive. Another commenter reported losing their home directory.

The code: commenters found this line in the launcher script, marked with a comment saying "Scary!":

```bash
rm -rf "$STEAMROOT/"*
```

Likely cause, as analysed by commenters: the variable was set from a `cd` inside a command substitution:

```bash
STEAMROOT="$(cd "${0%/*}" && echo $PWD)"
```

If that `cd` failed, `STEAMROOT` would be empty, and the delete line would become `rm -rf "/"*`. This is the commenters' reading of the script. The issue does not give a confirmed explanation of how the user's move led to it.

```mermaid
flowchart LR
    A["cd fails"] --> B["STEAMROOT is empty"]
    B --> C["rm -rf expands to every top level folder"]
    C --> D["files the user can write are deleted"]
```

Notice that the quotes were there. Quoting stops word splitting, but it does not stop an empty value.

How to prevent it:

- Refuse to continue without a value: `rm -rf "${STEAMROOT:?}/"*`.
- Check that the folder is what you expect before deleting, for example that it contains a known file.
- Treat a failed `cd` as fatal: `cd "$dir" || exit 1`.
- Never run destructive scripts with more privilege than they need, and keep backups that the account running them cannot modify.

Source: [Steam for Linux issue 3671](https://github.com/ValveSoftware/steam-for-linux/issues/3671).

## Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| "No such file" for half a file name | Unquoted variable | Quote it |
| Script succeeds but did nothing useful | Failure hidden in a pipeline | `set -o pipefail`, check statuses |
| Variable is empty after a loop | Loop ran in a subshell | Redirect into the loop instead |
| Works by hand, fails in cron | Different `PATH`, shell, folder or environment | Full paths, set variables in the script |
| `bad interpreter` or odd `\r` errors | Windows line endings | `file script.sh`, convert them |
| `[[: not found` | Bash script run with `sh` | Fix the first line or the call |
| `Argument list too long` | A pattern expanded to too many files | `find` with `-exec` or `xargs` |
| Counts look wrong | `uniq` on unsorted data | Sort first |
| Script stops with no message | `set -e` on an expected non-zero status | `bash -x script.sh` |

`bash -x` prints each command after expansion, which shows exactly what ran. Be careful, because it also prints secrets held in variables.

## At scale

### Performance

- Filter early. A `grep` at the start means every later stage handles less.
- Starting a process for every line is slow. One `awk` program beats a shell loop that calls `cut` and `expr` for each line.
- `sort` handles input larger than memory by using temporary files. `-S` sets its memory, `-T` where the temporary files go and `--parallel` the threads.
- `LC_ALL=C` makes sorting and matching compare bytes, which is often much faster, and changes the ordering of text.
- `xargs -P` runs work in parallel.
- Compressed logs can be read directly with `zcat` or `zgrep`.

```bash
zcat access.log.*.gz | LC_ALL=C grep -F ' 500 ' | awk '{print $2}' | sort | uniq -c | sort -rn | head
```

### When to stop using shell

Move to a real language when a script grows past a screen or two, handles structured data, needs tests or retries, or talks to several APIs. The shell is excellent at joining programs and weak at error handling.

### Running across many hosts

Make scripts safe to run twice, give them a dry-run option, run on one host first and then in small batches, and log what changed. A central log system is usually a better place to search than every machine in turn.

| Tool | Good at | Weak at |
|---|---|---|
| Shell pipeline | Quick questions, joining programs | Complex logic and error handling |
| `awk` | Fields, counts and sums | Nested data |
| `jq` | JSON | Very large input with `-s` |
| Python or Go | Larger tools, tests, APIs | More to write for a one-off question |

## Interview questions

Answer each out loud, and type the commands, before reading the outlines.

### Basic

1. What is the difference between single and double quotes?
   - Follow-up: what happens to an unquoted `*` in a variable?
2. What do `>`, `>>`, `2>&1` and `|` do?
   - Follow-up: why does the order of redirections matter?

### Intermediate

3. Find the ten client addresses with the most requests in a log.
   - Follow-up: the file is 200 GB. Does your answer still work?
4. What does `set -euo pipefail` do?
   - Follow-up: where does `set -e` not stop a script?
5. A counter updated inside a `while` loop is 0 afterwards. Why?
   - Follow-up: give two fixes.

### Senior and staff

6. How do you write a script that deletes old files safely?
   - Follow-up: what if two copies run at once?
7. A nightly backup script has reported success for months, and the backups are empty. How could that happen?
   - Follow-up: what would you change beyond the script?
8. When would you replace a shell script with a program?
   - Follow-up: how would you do the replacement safely?

### Live problem

9. "Here is an access log. Show the error rate per minute and list the minutes above 5 percent." Explain, then write it.

## Answer outlines

### 1. Quotes

Single quotes are literal. Double quotes allow variables and command substitution but prevent splitting and pattern expansion. An unquoted `*` in a variable is expanded into file names.

### 2. Redirection and pipes

Replace, append, point stderr at stdout's current target, and connect stdout to the next stdin. They apply left to right.

### 3. Top ten

`awk '{print $2}' | sort | uniq -c | sort -rn | head`. It works on large files because `sort` spills to disk, but it is slow. Counting in `awk` first uses memory in proportion to the number of distinct addresses, which is usually far faster. Across hosts, count on each and merge the full counts, not only each top ten.

### 4. Strict options

Exit on failure, error on unset variables, pipeline fails if any stage does. `set -e` is ignored in conditions, including functions called there, and masked by `local` with a substitution.

### 5. Lost counter

The loop is a stage of a pipeline and runs in a subshell. Use input redirection or process substitution, or let `awk` or `grep -c` do the counting.

### 6. Safe deletion

Require and check the path, use a narrow `find` with age and name tests, print before deleting, run with little privilege and keep backups. Prevent overlap with `flock`.

### 7. Empty backups

A pipeline without `pipefail` reporting the status of `gzip`, or an ignored exit status, or a changed path. Beyond the script: check size and content, alert when the last good backup is too old and test restores regularly.

### 8. Replacing a script

Complexity, structured data, testing and reliability needs. Write tests for current behavior, run both side by side, compare the outputs and switch gradually.

### 9. Error rate per minute

Cut the timestamp to the minute, count totals and 5xx in two arrays, then print those over the limit and sort:

```bash
awk '{ m = substr($1, 1, 16); total[m]++ }
     $5 >= 500 { errors[m]++ }
     END { for (m in total) { r = 100 * errors[m] / total[m]; if (r > 5) printf "%s %.1f%%\n", m, r } }' access.log | sort
```

For the lab log, all ten lines fall in one minute and it prints `2026-12-29T10:00 30.0%`. Mention that a minute with very few requests can cross a percentage threshold by chance.

## Quick recall

- The shell expands your line before the program sees it.
- Quote variables.
- A pipeline's status is the last stage's unless `pipefail` is set.
- `uniq` needs sorted input.
- `grep` finds, `sed` edits, `awk` totals, `jq` parses JSON.
- `set -e` has exceptions.
- Use `${VAR:?}` before deleting.

Review these after 1, 3, 7, 21 and 60 days:

1. What are the three standard streams?
2. What is the difference between `$@` and `"$@"`?
3. Why is `2>&1 > file` usually wrong?
4. What does `sort | uniq -c | sort -rn` produce?
5. How do you pass a shell variable into `jq`?
6. What does `trap ... EXIT` do?
7. Why does `set -u` not protect against an empty variable?
8. What made the Steam delete line dangerous?

## Wrapping up and further reading

The shell rewards two habits: build a pipeline one stage at a time and look at the output after each, and quote and check anything that came from a variable. With those, you can answer most questions about a log in a minute, and your scripts will fail loudly instead of quietly.

Further reading:

- [bash(1) manual page](https://man7.org/linux/man-pages/man1/bash.1.html)
- [gawk(1) manual page](https://man7.org/linux/man-pages/man1/gawk.1.html)
- [sed(1) manual page](https://man7.org/linux/man-pages/man1/sed.1.html)
- [jq manual](https://jqlang.org/manual/)
- [ShellCheck](https://www.shellcheck.net/)
- [Steam for Linux issue 3671](https://github.com/ValveSoftware/steam-for-linux/issues/3671)
