---
title: "Safe Bash scripting: scripts that fail well"
date: 2026-12-29
tags: bash, shell, automation, devops, interview
---

A nightly backup script has run for a year. On the day you need it, the backup folder is empty. It had been failing all along, and nothing said so.

The short answer is that a safe script stops on failure and says so, survives being interrupted, can be run twice and never does something destructive with a value it did not check. Bash gives you the tools, but its defaults do the opposite.

## Why it matters

Bash runs inside build pipelines, container entry points, cron jobs and incident fixes. Interviewers often show a short script and ask what can go wrong. A good answer covers failure, interruption, repetition and hostile input.

This continues [shell and text processing](../../Linux/Shell-Pipelines-and-Text-Processing.md), which covers quoting, expansion, redirection and the basic safety options. Read that first.

## The pieces involved

```mermaid
flowchart TD
    A["Check arguments"] --> L["Take a lock"]
    L --> W["Work in a temporary directory"]
    W --> V["Verify the result"]
    V --> P["Publish with one rename"]
    P --> C["Cleanup runs however it ends"]
```

This shape suits most scripts that change something.

## Strict mode and where it fails

```bash
#!/usr/bin/env bash
set -Eeuo pipefail
```

`-e` exits on a failed command, `-u` on an unset variable and `pipefail` reports failures inside pipelines. `-E` makes an `ERR` trap apply inside functions too.

`-e` has exceptions that surprise people:

| Situation | What happens |
|---|---|
| Command used by `if`, `while`, `&&`, `!` | Failure does not exit, **even inside a function called there** |
| `local x=$(cmd)` | The status is that of `local`, so failure is lost |
| `((count++))` when count is 0 | Status 1, so the script exits, from Bash 4.1 |
| Command substitution | `-e` is not inherited unless `inherit_errexit` is set |

So declare and assign separately, and check important commands explicitly:

```bash
local output
output=$(fetch_data) || die "could not fetch data"
```

Treat `-e` as a backstop, not as your error handling.

## Arguments, functions and messages

- Put the logic in `main` and call `main "$@"` on the last line.
- Use `local` for variables in functions.
- Parse options with `getopts`.
- Send messages to standard error, and keep standard output for results.
- Return 0 for success, 2 for wrong usage and another non-zero number for failure.

```bash
log() { printf '%s %s\n' "$(date -u +%FT%TZ)" "$*" >&2; }
die() { log "error: $*"; exit 1; }
```

### Build commands as arrays

A string holding a command breaks on spaces and invites injection. An array keeps each argument whole.

```bash
options=(--silent --max-time 10)
if [[ -n $token ]]; then
  options+=(--header "Authorization: Bearer $token")
fi
curl "${options[@]}" "$url"
```

Command line arguments are visible to other users in the process list, so prefer a protected file or standard input for secrets.

## Cleanup, signals and temporary files

```bash
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
```

- `mktemp` gives a unique, private name. A fixed name such as `/tmp/build` can collide or be prepared by someone else.
- The `EXIT` trap runs on success, failure and `exit`. The other two turn signals into an exit.
- While Bash waits for a foreground command, a trap runs only after that command ends. To react at once, run it in the background and `wait`, and stop the child in the trap.
- `SIGKILL` cannot be trapped. Plan for leftovers.

In a container, your script may be process 1. End an entry point with `exec "$@"`, so that the application replaces the shell and receives signals directly.

## Idempotency, locks and atomic changes

**Idempotent** means that running again is harmless.

| Instead of | Use |
|---|---|
| `mkdir dir` | `mkdir -p dir` |
| `ln -s target link` | `ln -sfn target link` |
| `echo line >> file` | `grep -qxF line file` first, and append only if absent |
| Writing straight into the final file | Write elsewhere, then `mv` into place |
| "Create the user" | Check whether it exists, then create |

A rename within one filesystem is atomic: readers see the old file or the new one, never half.

### Only one copy at a time

```bash
exec 9>/var/lock/myjob.lock
flock -n 9 || die "already running"
```

The lock is released when the process ends, even if killed. `flock` is common on Linux but not installed on macOS. A portable alternative is `mkdir`, which fails if the directory exists. It must be removed in the `EXIT` trap, and a killed script leaves it behind.

### Retries

```bash
retry() {
  local attempts=$1 delay=1 attempt
  shift
  for ((attempt = 1; ; attempt++)); do
    "$@" && return 0
    ((attempt < attempts)) || return 1
    sleep "$delay"
    ((delay *= 2))
  done
}
```

Use `retry 5 curl --fail --max-time 10 "$url"`. Retry only actions that are safe to repeat, and give each attempt its own time limit.

## Input and security

- Validate before use. Check numbers with `[[ $n =~ ^[0-9]+$ ]]`. Bash treats variables in arithmetic as expressions, which can execute commands.
- Never `eval` or run text that came from outside.
- Put `--` before file names, so a name starting with `-` is not read as an option.
- Before deleting, make sure variables are set and the path is what you expect: `rm -rf -- "${work:?}"`.
- In scripts run with more privilege, set `PATH` yourself.
- Use `umask 077` before creating files with secrets.

## Portability

- `#!/bin/sh` may be a minimal shell without arrays or `[[`. Say `bash` if you need Bash.
- macOS ships Bash 3.2 at `/bin/bash`, without associative arrays or `mapfile`.
- Linux and macOS differ in the options of `date`, `sed`, `stat` and others. Test where it will run.

## A complete script

`backup.sh` archives a directory and keeps the newest few archives. It validates input, locks, verifies the archive before publishing it, cleans up and offers a dry run. The full code is in the lab.

Questions worth asking about it, which an interviewer might:

- What if the source directory contains the backup directory?
- What happens after `kill -9`?
- How would you know it stopped running altogether?

The last one is the important one. A script cannot report that it never ran. Monitor the **age of the newest good backup**, and test restoring it.

## Common mistakes

### Silence as success

Cron output goes nowhere unless you arrange it. Alert on missing success, not only on errors.

### Trusting `-e` in functions used in conditions

It is switched off there.

### Fixed temporary file names

Two runs overwrite each other.

### `rm -rf "$dir/"*` with an unchecked variable

If `dir` is empty, this targets the root directory.

### Writing long programs in Bash

Move to Python or Go when you need data structures, parsing or serious tests.

## Hands-on lab

Goal: see strict mode fail, handle a signal, run the backup script and use ShellCheck.

You need Bash 4.1 or later, and [ShellCheck](https://www.shellcheck.net/) for the last step. Check with `bash --version`.

```bash
LAB=$(mktemp -d)
cd "$LAB"
```

### Step 1: where strict mode does not help

```bash
cat > condition.sh <<'EOF'
set -euo pipefail
work() { false; echo "  work carried on after a failure"; }
if work; then echo "  and reported success"; fi
EOF
cat > masked.sh <<'EOF'
set -euo pipefail
show() { local out=$(false); echo "  local hid the failure, status $?"; }
show
EOF
cat > increment.sh <<'EOF'
set -euo pipefail
count=0
((count++))
echo "  never printed"
EOF
for script in condition masked increment; do
  echo "$script:"
  bash "$script.sh" && status=0 || status=$?
  echo "  exit $status"
done
```

Expected: the first two carry on and exit 0. The third exits 1 without any message.

### Step 2: a signal

```bash
cat > signal.sh <<'EOF'
set -euo pipefail
work=$(mktemp -d)
echo "$work" > where
child=""
trap 'rm -rf -- "$work"; echo "  cleaned up"' EXIT
trap 'kill "$child" 2>/dev/null; exit 143' TERM
sleep 30 &
child=$!
wait "$child"
EOF
bash signal.sh &
script=$!
sleep 1
kill -TERM "$script"
wait "$script" && status=0 || status=$?
echo "exit $status"
test -e "$(cat where)" || echo "temporary directory removed"
```

Expected: it cleans up at once, without waiting 30 seconds, and exits 143.

### Step 3: the backup script

```bash
cat > backup.sh <<'EOF'
#!/usr/bin/env bash
# Archive a directory and keep the newest archives.
set -Eeuo pipefail

work=""
lock=""

usage() { echo "usage: ${0##*/} [-n keep] [-d] source_dir backup_dir" >&2; }
log() { printf '%s %s\n' "$(date -u +%FT%TZ)" "$*" >&2; }
die() { log "error: $*"; exit 1; }

cleanup() {
  if [[ -n $work ]]; then rm -rf -- "$work"; fi
  if [[ -n $lock ]]; then rmdir -- "$lock"; fi
}

main() {
  local keep=7 dry_run=0 option
  while getopts 'n:dh' option; do
    case $option in
      n) keep=$OPTARG ;;
      d) dry_run=1 ;;
      h) usage; return 0 ;;
      *) usage; return 2 ;;
    esac
  done
  shift $((OPTIND - 1))
  if [[ $# -ne 2 || ! $keep =~ ^[1-9][0-9]*$ ]]; then
    usage
    return 2
  fi

  local source=$1 target=$2 name
  [[ -d $source ]] || die "no such directory: $source"
  name="backup-$(date -u +%Y%m%dT%H%M%SZ)-$$.tar.gz"

  if ((dry_run)); then
    log "would create $target/$name"
  else
    mkdir -p -- "$target"
    trap cleanup EXIT
    trap 'exit 130' INT
    trap 'exit 143' TERM
    mkdir -- "$target/.lock" 2>/dev/null || die "locked: $target/.lock"
    lock=$target/.lock

    work=$(mktemp -d "$target/.work.XXXXXX")
    tar -czf "$work/$name" -C "$source" .
    tar -tzf "$work/$name" >/dev/null   # can it be read back?
    mv -- "$work/$name" "$target/$name"
    log "created $target/$name"
  fi

  local archives=() file
  for file in "$target"/backup-*.tar.gz; do
    if [[ -e $file ]]; then archives+=("$file"); fi
  done
  # A dry run must count the archive that a real run would add.
  if ((dry_run)); then archives+=("$target/$name"); fi

  local excess=$((${#archives[@]} - keep)) i
  for ((i = 0; i < excess; i++)); do
    if ((dry_run)); then
      log "would delete ${archives[i]}"
    else
      rm -- "${archives[i]}"
      log "deleted ${archives[i]}"
    fi
  done
}

main "$@"
EOF
```

The names begin with a timestamp, so the glob lists them oldest first.

### Step 4: run it

```bash
mkdir source
echo "important" > source/data.txt
for run in 1 2 3; do
  bash backup.sh -n 2 source out
  sleep 1
done
ls out
bash backup.sh -d -n 1 source out

mkdir out/.lock
bash backup.sh source out && status=0 || status=$?
echo "locked run exit $status"
rmdir out/.lock

bash backup.sh -n abc source out && status=0 || status=$?
echo "bad option exit $status"
```

Expected: two archives remain after three runs. The dry run with `-n 1` says it would create one archive and delete both existing ones. The locked run exits 1 and leaves the lock alone, and the bad option exits 2.

A dry run must report what the real run would do, including the effect of its own earlier steps. One that does not is worse than none, because people trust it.

### Step 5: ShellCheck

```bash
cat > bad.sh <<'EOF'
#!/usr/bin/env bash
dir=$1
cd $dir
for f in $(ls *.log); do
  rm $f
done
EOF
shellcheck bad.sh || true
shellcheck backup.sh && echo "backup.sh is clean"
```

Expected: warnings about the unquoted variables, the unchecked `cd` and looping over `ls`. Explain each, then rewrite `bad.sh`.

### Break it

- Add `kill -9` in step 2 instead of `TERM`. What is left behind?
- Remove `tar -tzf` and think about which failures you would now miss.
- Run `backup.sh` with a source directory that contains the target.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## A real incident: GitLab, January 2017

GitLab [described](https://about.gitlab.com/blog/postmortem-of-database-outage-of-january-31/) an outage in which an engineer, working on a replication problem, removed the data directory on the primary database instead of the secondary. About 300 GB had gone before the command was stopped.

Then the backups were needed, and the daily dumps were not there:

- The job ran `pg_dump` version 9.2 against a 9.6 database, so it failed.
- Error emails from the scheduled job were enabled, but were rejected by the receiving side.
- So nobody knew the backups had been failing.

Lessons for scripts: check the versions of tools you depend on, deliver failures to somewhere that is watched, alert when success is missing and restore from your backups regularly. For people: make it obvious which host you are on before anything destructive.

## Troubleshooting

| Symptom | Likely cause | What to do |
|---|---|---|
| Works by hand, fails in cron | Different `PATH`, directory and variables | Set them in the script and use absolute paths |
| `$'\r': command not found` | Windows line endings | Convert the file to Unix endings |
| `unbound variable` | `set -u` and a missing value | Give a default with `${name:-}` or require it |
| Exits with no message | `-e` on a command expected to fail | `bash -x`, or add an `ERR` trap |
| "locked" on every run | A killed run left its lock | Confirm no run is active, then remove it |
| Container ignores stop | The shell is process 1 | `exec` the application |
| `declare: -A: invalid option` | Old Bash | Use a newer Bash or avoid the feature |

To see where a script failed:

```bash
trap 'echo "failed: line $LINENO: $BASH_COMMAND" >&2' ERR
```

## At scale

- Run ShellCheck in the pipeline, so problems are caught before review.
- Test important scripts, for example with `bats`.
- Keep pipeline steps short, and move logic into tested scripts in the repository.
- Give scheduled jobs time limits, locks and a success signal that is monitored.
- When many people depend on a script, give it an owner, or replace it with a tool that has proper tests.

## Interview questions

Answer each aloud before reading the outlines.

### Core

1. What does `set -euo pipefail` do?
2. How do you make sure a temporary directory is removed?
3. What does idempotent mean?

### Deeper

4. Name two cases where `set -e` does not stop a script.
5. How do you stop two copies of a cron job running together?
6. How do you update a configuration file safely?

### Senior and staff

7. Backups have silently failed for weeks. How do you prevent this?
8. When would you stop using Bash?

### Live

9. "Review this: `cd $BUILD_DIR; rm -rf *`."

## Answer outlines

### 1. Strict options

Exit on failure, on unset variables and on pipeline failures, with exceptions you should be able to name.

### 2. Temporary directory

`mktemp -d` and an `EXIT` trap, with signal traps. Note that `SIGKILL` cannot be handled.

### 3. Idempotent

Repeating gives the same result without harm, so retries and reruns are safe.

### 4. Exceptions

Commands in conditions, including whole functions called there, and assignments hidden by `local`.

### 5. Overlap

`flock`, or an atomic `mkdir` with cleanup. Add a time limit and alert when runs are skipped.

### 6. Configuration

Write to a temporary file on the same filesystem, validate it, keep a copy of the old one, `mv` into place and reload, with a rollback.

### 7. Silent backups

Alert on the age and size of the newest backup from outside the job, fail loudly, verify, restore on a schedule and give it an owner.

### 8. Leaving Bash

Complex data, parsing, concurrency, the need for tests or many maintainers. A few lines gluing programs together are fine.

### 9. Review

If `cd` fails, or `BUILD_DIR` is empty, `rm -rf *` runs in the wrong place. An unset variable makes `cd` go to the home directory. Require the variable, quote it, check the path, stop if `cd` fails and delete the exact directory: `rm -rf -- "${BUILD_DIR:?}"`. Consider what `BUILD_DIR=/` would do.

## Quick recall

- Strict mode is a backstop with gaps.
- Declare, then assign.
- `mktemp` and an `EXIT` trap.
- Lock, verify, then rename.
- Quote, use arrays, use `--`.
- Alert when success is missing.

Review these after 1, 3, 7, 21 and 60 days:

1. Why does `((count++))` sometimes end a script?
2. When does a trap run during a long command?
3. What makes `mv` safe for publishing?
4. Why does an entry point use `exec`?
5. What did GitLab's backups do wrong?
6. Write `retry` from memory.

## Wrapping up and further reading

Ask four questions of any script: what if a command fails, what if it is interrupted, what if it runs twice and what if the input is strange? Run steps 1 and 5 of the lab, then apply the four questions to one script you use.

Further reading:

- [Bash manual: the set builtin](https://www.gnu.org/software/bash/manual/html_node/The-Set-Builtin.html)
- [BashFAQ 105: why doesn't set -e do what I expected](https://mywiki.wooledge.org/BashFAQ/105)
- [ShellCheck wiki](https://www.shellcheck.net/wiki/)
- [Google shell style guide](https://google.github.io/styleguide/shellguide.html)
- [GitLab: postmortem of the database outage](https://about.gitlab.com/blog/postmortem-of-database-outage-of-january-31/)
