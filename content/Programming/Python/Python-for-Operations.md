---
title: "Python for operations: scripts you can trust"
date: 2026-12-29
tags: python, automation, devops, interview
---

A short script restarts a service on twenty servers and prints "done". On three of them the command failed, one hung and nobody noticed until morning. The code ran. It just could not be trusted.

The short answer is that an operations script must fail loudly, stop when it should, show what it did and be safe to run twice. Python makes each of these easy, but none of them happens by default.

## Why it matters

SRE and DevOps interviews often include a scripting round: parse a log, call an API, clean up resources. Interviewers look past the happy path. They ask what happens on a timeout, a partial failure or a wrong argument.

Related reading: [processes, threads and signals](../../Linux/Process_And_Threads.md) and [shell pipelines](../../Linux/Shell-Pipelines-and-Text-Processing.md). Concurrency has its own topic later.

## The pieces involved

```mermaid
flowchart LR
    A["Arguments and config"] --> V["Validate"]
    V --> P["Plan: what would change"]
    P --> E["Execute with timeouts"]
    E --> R["Logs and exit code"]
```

Validate before you act, and keep the plan separate from the execution. That gives you a dry run almost for free.

## The shape of a good script

```python
import argparse
import sys

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Check a service")
    parser.add_argument("name")
    parser.add_argument("--timeout", type=float, default=10)
    args = parser.parse_args(argv)
    print(f"checking {args.name} with timeout {args.timeout}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
```

- `main` takes the arguments, so a test can call it.
- The guard stops work from starting on import.
- The return value becomes the exit code. Zero means success.
- `argparse` gives you help text and type checks, and exits with 2 on bad usage.

A script is **idempotent** if running it again leaves the same result. Check the current state before changing it, so that a retry after a partial failure is safe.

## Virtual environments

A virtual environment is a private set of installed packages for one project, so two tools can need different versions.

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install requests
python -m pip freeze
```

- Use `python -m pip`, so you know which interpreter you are installing into.
- Many systems now refuse `pip install` into the system Python with an "externally managed environment" error. Use a virtual environment instead of forcing it.
- Pin versions for applications and rebuild from that list or a lock file. A range that floats can change under you.
- Do not commit the `.venv` directory.
- For command line tools you only want to run, `pipx` gives each its own environment.

## Packaging

Once a script is shared, make it a package. One file, `pyproject.toml`, describes it, and an entry point turns a function into a command. A common layout puts code under `src/`, so tests use the installed package and not whatever is in the current directory. The lab builds one.

## Running other programs

Use `subprocess.run` with a list of arguments.

```python
import subprocess

result = subprocess.run(
    ["git", "rev-parse", "HEAD"],
    capture_output=True,
    text=True,
    check=True,
    timeout=10,
)
print(result.stdout.strip())
```

| Setting | Why |
|---|---|
| A list, not a string | No shell, so data cannot become commands |
| `check=True` | A non-zero exit raises `CalledProcessError` |
| `timeout` | A hung command does not hang you |
| `capture_output`, `text` | You get the output as strings |

Without `check=True`, a failed command is ignored unless you test `returncode` yourself.

Handle the three different failures: the program is missing (`FileNotFoundError`), it failed (`CalledProcessError`) and it took too long (`TimeoutExpired`).

### Never build shell strings from data

With `shell=True`, a value such as `x; rm -rf ~` is run as a second command. Pass a list. If you truly need a pipeline, connect processes in Python or do the text processing in Python.

A list removes the shell, not every risk: a value beginning with `-` can still be read as an option. Validate input, and use `--` where the program supports it.

### Timeouts and child processes

On timeout, `subprocess.run` kills the process it started, not that process's children. A shell wrapper can die while the real work carries on. Start a new process group and kill the group:

```python
import os
import signal
import subprocess

def run_group(command, timeout):
    process = subprocess.Popen(command, start_new_session=True)
    try:
        return process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        process.wait()
        raise
```

This works on Linux and macOS. In a real tool, send `SIGTERM` first and allow a moment to clean up. A process in a new session no longer receives your terminal's Ctrl-C, so handle that too.

For large output, do not capture it all in memory. Send it to a file, or read it line by line.

## Errors

- Catch the specific errors you can do something about. Let the rest crash with a traceback.
- Never write a bare `except:`. It also catches Ctrl-C and `sys.exit`.
- Add context without losing the cause: `raise DeployError("rollout failed") from error`.
- Use `with` for files, locks and connections, so they are released even on failure.
- When acting on many items, record each failure, continue if it is safe and exit non-zero at the end.

### Retrying

Retry only failures that may pass, such as timeouts and dropped connections, only for operations safe to repeat, with a limit, increasing delays and randomness.

```python
import random
import time

def retry(operation, attempts=4, base=0.5,
          retryable=(TimeoutError, ConnectionError), sleep=time.sleep):
    for attempt in range(1, attempts + 1):
        try:
            return operation()
        except retryable:
            if attempt == attempts:
                raise
            sleep(random.uniform(0, base * 2 ** (attempt - 1)))
```

Passing `sleep` in lets a test run without waiting.

## Logging

```python
import logging

log = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

log.info("deleted %s", "old.log")
```

| Level | Use for |
|---|---|
| DEBUG | Detail needed only when investigating |
| INFO | Normal actions worth a record |
| WARNING | Unexpected, but the work continues |
| ERROR | Something failed |

- Logs go to standard error by default, which keeps standard output clean for results.
- Configure logging once, in the entry point, not in library modules.
- Inside an `except` block, `log.exception` records the traceback.
- Pass values as arguments, so the message is only formatted if it is emitted.
- For log pipelines, emit one JSON object per line, with the target, action and result.
- Never log passwords, tokens or personal data.

## Files, signals and secrets

### Write files atomically

A crash halfway through a write leaves a broken file. Write a temporary file in the same directory, then rename it over the target.

```python
import os
import tempfile

def write_atomic(path, text):
    directory = os.path.dirname(os.path.abspath(path))
    handle, temporary = tempfile.mkstemp(dir=directory)
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as file:
            file.write(text)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, path)
    except BaseException:
        if os.path.exists(temporary):
            os.unlink(temporary)
        raise
```

The new file is readable only by its owner, so copy the old permissions first if others need it.

### Signals

Kubernetes and systemd stop processes with `SIGTERM`, and Python's default for it is to die at once, without running `finally` blocks. Handle it:

```python
import signal
import sys

signal.signal(signal.SIGTERM, lambda number, frame: sys.exit(143))
```

`sys.exit` raises an exception, so cleanup runs.

### Secrets

Read secrets from a secret store, a protected file or an environment variable. Command line arguments can be seen by other users in the process list. Never put secrets in the code or the repository.

## A complete tool

`tidy` deletes old files. It is small, and it shows the habits above: a dry run by default, a limit, refusal of dangerous targets, no following of symbolic links and a clear exit code.

```text
matched old files -> over the limit? stop -> --apply? delete : only report
```

| Exit code | Meaning |
|---|---|
| 0 | Success |
| 1 | Some files could not be deleted |
| 2 | Refused to run, or bad arguments |

The code is in the lab. Points an interviewer may probe:

- The limit is checked **before** any deletion.
- A file that has already gone counts as success, so a second run is harmless.
- Between listing and deleting, files can change. Do not run it on a directory that untrusted users can write to.

## Python questions that catch people

| Trap | What happens | Fix |
|---|---|---|
| `def add(item, items=[])` | The same list is reused across calls | Default to `None` |
| Lambdas made in a loop | All see the last value | Bind it: `lambda x=x: x` |
| `if not count` | Zero and missing look the same | Test `is None` |
| Changing a list while looping over it | Items are skipped | Build a new list |
| `file.read()` on a huge file | Memory runs out | Loop over lines |

### A typical scripting question

"Print the ten most frequent client addresses in an access log."

```python
from collections import Counter

def top_clients(lines, n=10):
    counts = Counter(line.split(maxsplit=1)[0] for line in lines if line.strip())
    return counts.most_common(n)
```

It reads one line at a time, so memory grows with the number of distinct addresses, not the file size. Say what you assume about the format, and what you would do with a bad line.

## Common mistakes

### Ignoring exit codes

`os.system` and `run` without `check` let failures pass silently.

### No timeout

Every network call and subprocess needs one. Many libraries wait forever by default.

### `print` for everything

You lose levels and timestamps, and mix results with diagnostics.

### Deleting without a dry run

Show the plan first, and cap how much one run can change.

### Installing into the system Python

It can break tools the operating system depends on.

## Hands-on lab

Goal: see how subprocess calls fail, then package and test `tidy`.

You need Python 3.10 or later on Linux or macOS. Step 3 downloads the build tool from your package index.

```bash
LAB=$(mktemp -d)
cd "$LAB"
```

### Step 1: how commands fail

```bash
cat > runs.py <<'EOF'
import os
import signal
import subprocess
import time

result = subprocess.run(["false"])
print("without check, the script continues; code", result.returncode)
try:
    subprocess.run(["false"], check=True)
except subprocess.CalledProcessError as error:
    print("with check, an exception; code", error.returncode)

name = "x; echo INJECTED"
print("--- shell string")
subprocess.run(f"echo hello {name}", shell=True)
print("--- argument list", flush=True)
subprocess.run(["echo", "hello", name])

def running(pid):
    state = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)],
                           capture_output=True, text=True).stdout.strip()
    return bool(state) and not state.startswith("Z")

WRAPPER = ["sh", "-c", "sleep 30 & echo $! > child.pid; wait"]

def child_pid():
    with open("child.pid") as file:
        return int(file.read())

try:
    subprocess.run(WRAPPER, timeout=1)
except subprocess.TimeoutExpired:
    time.sleep(0.5)
    pid = child_pid()
    print("after run() timeout, child still running:", running(pid))
    os.kill(pid, signal.SIGKILL)

process = subprocess.Popen(WRAPPER, start_new_session=True)
try:
    process.wait(timeout=1)
except subprocess.TimeoutExpired:
    os.killpg(process.pid, signal.SIGKILL)
    process.wait()
    time.sleep(0.5)
    print("after killpg, child still running:", running(child_pid()))
EOF
python3 -u runs.py
```

Expected: `INJECTED` appears on its own line only for the shell string. The child survives the first timeout and not the second.

### Step 2: write the tool

```bash
mkdir -p tidy/src/tidy tidy/tests
cd tidy

cat > pyproject.toml <<'EOF'
[build-system]
requires = ["setuptools>=61"]
build-backend = "setuptools.build_meta"

[project]
name = "tidy"
version = "0.1.0"
requires-python = ">=3.10"

[project.scripts]
tidy = "tidy.cli:main"
EOF

touch src/tidy/__init__.py
cat > src/tidy/cli.py <<'EOF'
"""Delete old files from a directory. Nothing is deleted without --apply."""
import argparse
import logging
import time
from pathlib import Path

log = logging.getLogger("tidy")

def find_old(root, max_age_days, now):
    limit = now - max_age_days * 86400
    for path in sorted(root.rglob("*")):
        if path.is_symlink() or not path.is_file():
            continue
        if path.stat().st_mtime < limit:
            yield path

def tidy(root, max_age_days, apply, max_delete):
    root = root.resolve()
    if root in (Path(root.anchor), Path.home().resolve()):
        raise ValueError(f"refusing to clean {root}")
    if not root.is_dir():
        raise ValueError(f"not a directory: {root}")
    if not max_age_days >= 0:
        raise ValueError("days must be zero or more")

    old = list(find_old(root, max_age_days, time.time()))
    if len(old) > max_delete:
        raise ValueError(f"{len(old)} files match, above the limit of {max_delete}")

    failed = 0
    for path in old:
        if not apply:
            log.info("would delete %s", path)
            continue
        try:
            path.unlink(missing_ok=True)
            log.info("deleted %s", path)
        except OSError as error:
            log.error("cannot delete %s: %s", path, error)
            failed += 1
    return len(old), failed

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--days", type=float, default=30)
    parser.add_argument("--max-delete", type=int, default=100)
    parser.add_argument("--apply", action="store_true", help="really delete")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    try:
        matched, failed = tidy(args.directory, args.days, args.apply, args.max_delete)
    except (ValueError, OSError) as error:
        log.error("%s", error)
        return 2
    log.info("matched=%d failed=%d applied=%s", matched, failed, args.apply)
    return 1 if failed else 0
EOF

cat > tests/test_tidy.py <<'EOF'
import os
import tempfile
import time
import unittest
from pathlib import Path

from tidy.cli import main, tidy

class TidyTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        base = Path(temporary.name)
        self.root = base / "logs"
        self.root.mkdir()
        (base / "outside").mkdir()
        self.old = self.make(self.root / "old.log", age_days=40)
        self.new = self.make(self.root / "new.log", age_days=1)
        self.outside = self.make(base / "outside" / "keep.txt", age_days=40)
        (self.root / "link-to-file").symlink_to(self.outside)
        (self.root / "link-to-dir").symlink_to(base / "outside")

    def make(self, path, age_days):
        path.write_text("x")
        stamp = time.time() - age_days * 86400
        os.utime(path, (stamp, stamp))
        return path

    def test_dry_run_deletes_nothing(self):
        self.assertEqual(tidy(self.root, 30, apply=False, max_delete=10), (1, 0))
        self.assertTrue(self.old.exists())

    def test_apply_deletes_only_old_regular_files_inside(self):
        self.assertEqual(tidy(self.root, 30, apply=True, max_delete=10), (1, 0))
        self.assertFalse(self.old.exists())
        self.assertTrue(self.new.exists())
        self.assertTrue(self.outside.exists())

    def test_limit_stops_before_deleting(self):
        self.assertEqual(main([str(self.root), "--days", "0", "--max-delete", "1", "--apply"]), 2)
        self.assertTrue(self.old.exists() and self.new.exists())

    def test_refuses_root_and_bad_age(self):
        self.assertEqual(main(["/", "--apply"]), 2)
        self.assertEqual(main([str(self.root), "--days=-1", "--apply"]), 2)
        self.assertTrue(self.new.exists())

if __name__ == "__main__":
    unittest.main()
EOF
```

### Step 3: install, test and run

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -q -e .
python -m unittest discover -s tests

mkdir demo
touch -t 202001010000 demo/ancient.log
touch demo/today.log
tidy demo
tidy demo --apply
ls demo
tidy /
echo "exit $?"
deactivate
```

Expected: four tests pass. The first run only reports `ancient.log`, the second deletes it, `today.log` remains and `tidy /` exits with 2.

### Break it

- Make a file that cannot be deleted by removing write permission from its directory. What exit code do you get?
- Remove the symlink check and run the tests again. Which protection do you lose, and which remains?
- Add `--json` output to standard output while logs stay on standard error.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## A real incident: Amazon S3, February 2017

AWS [reported](https://aws.amazon.com/message/41926/) that while debugging a slow billing system, an authorised engineer ran a command from an established playbook to remove a few servers. One input was entered incorrectly, and a larger set was removed, including servers supporting two critical S3 subsystems. Both needed a full restart, and S3 could not serve requests in the US-EAST-1 region while that happened. Many services depending on it were affected.

AWS changed the tool to remove capacity more slowly, and to block removals that would take a subsystem below its minimum capacity.

The lesson for your scripts: assume that one day someone types the wrong value. Limit how much a run can change, how fast it can do it and how far below a safe minimum it can go.

## Troubleshooting

| Symptom | Likely cause | What to do |
|---|---|---|
| `ModuleNotFoundError` under cron or systemd | A different interpreter | Call the virtual environment's Python by full path |
| Works in a shell, fails from a scheduler | Different `PATH`, directory or variables | Set them explicitly and use absolute paths |
| "externally-managed-environment" | Installing into system Python | Create a virtual environment |
| Script hangs | A call without a timeout | Add timeouts, then dump the stack |
| Success reported but nothing changed | Exit code ignored | `check=True` |
| Output appears late in a container | Buffering | `python -u` or `PYTHONUNBUFFERED=1` |
| `UnicodeDecodeError` | Unexpected encoding | State the encoding and decide on error handling |

To see where a hung Python process is, `py-spy dump --pid` can print its stack, given permission.

## At scale

- Run across hosts in batches, and stop when the failure rate rises.
- Canary first: one host, check it, then more.
- Make every action idempotent, because retries and reruns will happen.
- Record who ran what, when and against which targets.
- Prevent two runs at once with a lock.
- When a script becomes a service that others rely on, give it tests, ownership, metrics and review.

## Interview questions

Answer each aloud before reading the outlines.

### Core

1. Why use a virtual environment?
2. Why pass a list to `subprocess.run`?
3. What is wrong with a mutable default argument?

### Deeper

4. A command times out but the work continues. Why?
5. How do you make a cleanup script safe?
6. When should you retry, and how?

### Senior and staff

7. A script must restart a service on 2,000 hosts. How do you design it?
8. How do you decide when a script should become a service?

### Live

9. "Write a script that reports the top ten client addresses in a large log."

## Answer outlines

### 1. Virtual environment

Isolate dependencies per project, avoid touching the system Python and make builds repeatable with pinned versions.

### 2. List arguments

No shell parses the values, so spaces and metacharacters stay data. Still validate, and watch for option injection.

### 3. Mutable default

The default is created once, when the function is defined, and shared. Use `None` and create inside.

### 4. Orphaned work

Only the direct child was killed. Kill the process group, terminate first, and make sure the remote side has its own timeout too.

### 5. Safe cleanup

Dry run by default, narrow selection, limits, refuse dangerous paths, do not follow links, log each action, idempotent and tested.

### 6. Retry

Transient errors on repeatable operations, with a cap, exponential backoff, jitter and an overall deadline.

### 7. Fleet restart

Inventory and health checks, canary, batches that keep enough capacity, timeouts per host, stop on failures, resume from recorded state, rollback and audit. Ask whether an existing deployment system should do it.

### 8. Script to service

Signals: many users, scheduled or continuous running, shared state, permissions that need control and a need for an on-call owner.

### 9. Top addresses

Ask for the format and size. Stream the file, count with a `Counter`, skip and count bad lines, return the top ten, state memory use and add a test with a small sample. If distinct keys do not fit in memory, partition by address and merge.

## Quick recall

- Fail loudly and exit non-zero.
- List arguments, `check=True`, timeout.
- Kill the process group.
- Virtual environment per project.
- Log to standard error, never secrets.
- Write files atomically.
- Dry run and limits for anything destructive.

Review these after 1, 3, 7, 21 and 60 days:

1. Which three exceptions can a subprocess call raise here?
2. What does `SIGTERM` do to Python by default?
3. Why can a timeout leave work running?
4. What does an entry point do?
5. Write `retry` from memory.
6. What did the S3 tool change after 2017?

## Wrapping up and further reading

Trustworthy automation is mostly about the unhappy path. Take one script you use at work and check it for timeouts, exit codes, a dry run and limits. Fix the worst gap first.

Further reading:

- [Python: subprocess](https://docs.python.org/3/library/subprocess.html)
- [Python: logging how-to](https://docs.python.org/3/howto/logging.html)
- [Python: argparse](https://docs.python.org/3/library/argparse.html)
- [Python: virtual environments](https://docs.python.org/3/library/venv.html)
- [Python packaging user guide](https://packaging.python.org/en/latest/)
- [PEP 668: externally managed environments](https://peps.python.org/pep-0668/)
- [AWS: summary of the S3 disruption](https://aws.amazon.com/message/41926/)
