---
title: "Testing infrastructure code"
date: 2026-12-29
tags: testing, devops, python, infrastructure, interview
---

A script that deletes old releases has worked for months. Then someone rolls back to an older version, the cleanup job runs that night and it deletes the release that is serving traffic. Which test would have caught it, and where would you have put it?

The short answer is to test decisions with many fast tests that touch nothing, test the edges where your code meets real systems with fewer slower ones, check that your fakes behave like the real thing and release changes gradually, because tests never cover everything.

## Why it matters

Interviewers ask how you test automation, infrastructure changes and code that calls cloud APIs. "We run it in staging" is a weak answer. A strong one says what each kind of test proves and what it cannot.

This builds on [Python for operations](../Python/Python-for-Operations.md) and [safe Bash scripting](../Bash/Safe-Bash-Scripting.md).

## The pieces involved

```mermaid
flowchart TD
    E["End to end: few, slow, realistic"] --> I["Integration: some, against real components"]
    I --> U["Unit: many, fast, no input or output"]
    U --> S["Static checks: every change, seconds"]
```

This is often drawn as a pyramid: most tests at the cheap, fast level and few at the slow, broad level. Google's testing blog has suggested about 70% unit, 20% integration and 10% end to end as a first guess. Treat that as a starting point, not a rule.

| Kind | Proves | Does not prove |
|---|---|---|
| Static checks | It parses, types and follows rules | It does the right thing |
| Unit | A decision is correct | The real system behaves as you assume |
| Contract | Two sides agree on an interface | Either side is correct inside |
| Integration | Your code works with a real component | The whole system works |
| End to end | A user journey works | Why it broke, when it does |

## Make code testable

Separate **deciding** from **doing**. A function that takes data and returns a plan needs no cloud account to test.

```python
def releases_to_delete(releases, keep, active):
    """Newest first; never the active one, never the newest `keep`."""
    if keep < 1:
        raise ValueError("keep at least one release")
    ordered = sorted(releases, key=lambda r: r.created, reverse=True)
    protected = {r.name for r in ordered[:keep]} | {active}
    return [r.name for r in ordered if r.name not in protected]
```

The part that lists and deletes stays thin, and receives its dependency as an argument:

```python
def prune(store, keep, apply=False):
    doomed = releases_to_delete(store.list(), keep, store.active())
    if apply:
        for name in doomed:
            store.delete(name)
    return doomed
```

Do the same with time, randomness and the network: pass them in, so a test can control them.

### What to test

- The normal case.
- Boundaries: zero, one, exactly the limit, one over.
- The dangerous case: what must **never** happen.
- Failures: timeouts, partial success, missing items.
- Running twice.

## Test doubles

| Double | What it is |
|---|---|
| Stub | Returns fixed answers |
| Fake | A working, simplified implementation, such as an in-memory store |
| Mock | Records calls, so the test can check them |
| Spy | Wraps the real thing and records calls |

### Mocks can agree with anything

A plain `Mock` accepts any method name, including a misspelt one.

```python
from unittest.mock import Mock, create_autospec

loose = Mock()
loose.delette("v1")                       # passes silently

strict = create_autospec(DirectoryStore, instance=True)
strict.delette("v1")                      # AttributeError
```

Use `create_autospec` or `autospec=True`, which follow the real signature. Prefer checking outcomes over checking which calls were made. A test that repeats the implementation breaks on every refactor and finds nothing.

## Contract tests

A fake is only useful while it behaves like the real thing. Write the tests of the interface once, and run them against both.

```mermaid
flowchart LR
    C["Contract tests"] --> F["Fake store"]
    C --> R["Real store"]
```

If the real store refuses to delete the active release and the fake allows it, the contract fails before the difference reaches production.

Between services, **consumer driven** contracts work similarly: the consumer records what it needs from the provider, and the provider's build verifies it. Pact is a common tool.

## Testing infrastructure code

| What | Static | Behaviour |
|---|---|---|
| Terraform | `terraform fmt`, `validate`, a linter, policy checks on the plan | `terraform test`, apply to a temporary account |
| Kubernetes and Helm | `helm lint`, `helm template`, schema validation | Install into a temporary cluster |
| Container images | Dockerfile linter, vulnerability scan | Start the container and probe it |
| Configuration management | Linter and dry run | Apply to a disposable host, then apply again |
| Shell | `shellcheck` | `bats` |
| Pipelines | Schema check | Run on a test project |

Three habits matter:

- **Read the plan.** A test or a policy can fail a change that destroys or replaces a database.
- **Test the second run.** Applying again should change nothing.
- **Clean up.** Temporary resources cost money. Tag them and delete stragglers on a schedule.

## Flaky tests

A flaky test passes and fails without a code change. It trains people to ignore red builds.

Common causes are fixed sleeps, shared state, test order, real clocks and real networks. Wait for a condition instead of sleeping, give each test its own data and control time. Quarantine a flaky test quickly, but give it an owner and a date.

## Testing does not end at merge

Some failures appear only with production data and scale. So limit the damage:

- Roll out to a small group first, then widen.
- Watch error rates and health between steps, and stop automatically.
- Keep a rollback that has been tried.
- Use feature flags to turn behaviour off without a deployment.

Configuration and data deserve the same care as code.

## Common mistakes

### Mocking everything

The tests pass while the integration is broken.

### Only the happy path

The failure handling has never run.

### Chasing a coverage number

Coverage shows which lines ran, not whether anything was checked.

### End to end tests for every rule

They are slow and hard to diagnose.

### A test that cannot fail

Break the code once and confirm that the test goes red.

## Hands-on lab

Goal: test a release cleanup tool, and catch a fake that lies.

You need Python 3 on Linux or macOS.

```bash
LAB=$(mktemp -d)
cd "$LAB"
```

### Step 1: the code

```bash
cat > releases.py <<'EOF'
import os
import shutil
from dataclasses import dataclass
from pathlib import Path

@dataclass(frozen=True)
class Release:
    name: str
    created: float

def releases_to_delete(releases, keep, active):
    """Newest first; never the active one, never the newest `keep`."""
    if keep < 1:
        raise ValueError("keep at least one release")
    ordered = sorted(releases, key=lambda r: r.created, reverse=True)
    protected = {r.name for r in ordered[:keep]} | {active}
    return [r.name for r in ordered if r.name not in protected]

def prune(store, keep, apply=False):
    doomed = releases_to_delete(store.list(), keep, store.active())
    if apply:
        for name in doomed:
            store.delete(name)
    return doomed

class DirectoryStore:
    """Releases are directories; the link 'current' points at the live one."""

    def __init__(self, root):
        self.root = Path(root)

    def list(self):
        return [Release(p.name, p.stat().st_mtime) for p in self.root.iterdir()
                if p.is_dir() and not p.is_symlink()]

    def active(self):
        return Path(os.readlink(self.root / "current")).name

    def delete(self, name):
        if name == self.active():
            raise ValueError("cannot delete the active release")
        path = self.root / name
        if Path(name).name != name or name == ".." or not path.is_dir():
            raise KeyError(name)
        shutil.rmtree(path)
EOF
```

### Step 2: the tests

```bash
cat > test_releases.py <<'EOF'
import os
import tempfile
import unittest
from pathlib import Path

from releases import DirectoryStore, Release, prune, releases_to_delete

RELEASES = [Release("v1", 1), Release("v2", 2), Release("v3", 3), Release("v4", 4)]

class DecisionTest(unittest.TestCase):
    def test_keeps_the_newest(self):
        self.assertEqual(releases_to_delete(RELEASES, 2, "v4"), ["v2", "v1"])

    def test_never_deletes_the_active_release(self):
        self.assertEqual(releases_to_delete(RELEASES, 1, "v1"), ["v3", "v2"])

    def test_must_keep_at_least_one(self):
        with self.assertRaises(ValueError):
            releases_to_delete(RELEASES, 0, "v4")

class FakeStore:
    def __init__(self, names, active):
        self.releases = {name: Release(name, i) for i, name in enumerate(names)}
        self.current = active

    def list(self):
        return list(self.releases.values())

    def active(self):
        return self.current

    def delete(self, name):
        if name == self.current:
            raise ValueError("cannot delete the active release")
        del self.releases[name]

class StoreContract:
    """Every store must behave like this."""

    def names(self, store):
        return sorted(release.name for release in store.list())

    def test_delete_removes_a_release(self):
        store = self.make(["v1", "v2"], active="v2")
        store.delete("v1")
        self.assertEqual(self.names(store), ["v2"])

    def test_active_release_is_protected(self):
        store = self.make(["v1", "v2"], active="v1")
        with self.assertRaises(ValueError):
            store.delete("v1")
        self.assertEqual(self.names(store), ["v1", "v2"])

    def test_unknown_release_is_an_error(self):
        with self.assertRaises(KeyError):
            self.make(["v1"], active="v1").delete("v9")

class FakeStoreTest(StoreContract, unittest.TestCase):
    def make(self, names, active):
        return FakeStore(names, active)

class DirectoryStoreTest(StoreContract, unittest.TestCase):
    def make(self, names, active):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        root = self.base / "releases"
        for i, name in enumerate(names):
            (root / name).mkdir(parents=True)
            os.utime(root / name, (i, i))
        (root / "current").symlink_to(active)
        return DirectoryStore(root)

    def test_names_cannot_escape_the_root(self):
        store = self.make(["v1"], active="v1")
        (self.base / "precious").mkdir()
        with self.assertRaises(KeyError):
            store.delete("../precious")
        self.assertTrue((self.base / "precious").exists())

class PruneTest(unittest.TestCase):
    def test_dry_run_changes_nothing(self):
        store = FakeStore(["v1", "v2", "v3"], active="v3")
        self.assertEqual(prune(store, keep=1), ["v2", "v1"])
        self.assertEqual(len(store.list()), 3)

    def test_apply_deletes_what_it_planned(self):
        store = FakeStore(["v1", "v2", "v3"], active="v3")
        prune(store, keep=1, apply=True)
        self.assertEqual([r.name for r in store.list()], ["v3"])

if __name__ == "__main__":
    unittest.main()
EOF
python3 -m unittest -q
```

Expected: 12 tests pass.

### Step 3: prove the tests can fail

Remove the protection for the active release, then run the tests again.

```bash
cp releases.py original.py
sed 's/ | {active}//' original.py > releases.py
python3 -m unittest -q 2>&1 | grep -E '^(FAIL:|Ran|FAILED)'
cp original.py releases.py
```

Expected: the test for the active release fails. That is the bug from the opening story.

### Step 4: a fake that lies

Make the fake forget to protect the active release.

```bash
cp test_releases.py saved.txt
sed '/if name == self.current:/,+1d' saved.txt > test_releases.py
python3 -m unittest -q 2>&1 | grep -E '^(FAIL:|Ran|FAILED)'
cp saved.txt test_releases.py
rm saved.txt
```

Expected: the contract test fails for the fake only, which shows that the fake no longer matches the real store.

### Step 5: mocks

```bash
cat > mocks.py <<'EOF'
from unittest.mock import Mock, create_autospec

from releases import DirectoryStore

Mock().delette("v1")
print("plain mock: accepted a misspelt method")
try:
    create_autospec(DirectoryStore, instance=True).delette("v1")
except AttributeError as error:
    print("autospec:", error)
EOF
python3 mocks.py
```

### Break it

- Add a rule that releases younger than one day are kept. Which level of test do you write, and how do you control time?
- Make `current` a broken link. What should the tool do?
- Write a test for a delete that fails halfway through a list.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## A real incident: CrowdStrike, July 2024

On 19 July 2024 a content update for CrowdStrike's Windows sensor crashed many Windows hosts. The company's [preliminary review](https://www.crowdstrike.com/en-us/blog/falcon-content-update-preliminary-post-incident-report/) reports:

- The type of content involved had been stress tested in March, using one instance of it, and earlier instances had worked in production.
- On 19 July, a bug in the content validator let an instance with problematic data pass.
- It was deployed on the strength of the earlier tests, the validator and the previous successes.
- When loaded, it caused an out of bounds memory read that could not be handled, and Windows crashed.
- The update was reverted 78 minutes after release, which helped hosts that had not yet received it.

The company said it would add validator checks and roll such content out in stages, starting with a canary.

Lessons: a validator is code that needs testing, test the content that actually ships, make the consumer survive bad input and never send a change to everyone at once.

## Troubleshooting

| Symptom | Likely cause | What to do |
|---|---|---|
| Passes locally, fails in the pipeline | Different versions, time zone or missing tool | Pin versions and run in the same container |
| Fails only sometimes | Timing, order or shared state | Remove sleeps and isolate data |
| Tests pass, production breaks | A double differs from reality | Add contract or integration tests |
| Suite takes an hour | Too many end to end tests | Move rules down to unit tests |
| Every refactor breaks tests | Testing calls, not behaviour | Assert on outcomes |
| Leftover cloud resources | Cleanup skipped on failure | Always clean up, and sweep by tag |

## At scale

- Run the fast checks on every change, and slower ones where the risk is.
- Run only the tests affected by a change when the repository is large, with a full run on a schedule.
- Track flakiness and suite duration like any other service measure.
- Give teams shared, tested modules, so that each does not test the basics again.
- For risky changes, combine tests with staged rollouts and automatic rollback.
- Test recovery too: restores, failovers and rollbacks.

## Interview questions

Answer each aloud before reading the outlines.

### Core

1. What is the test pyramid?
2. Unit test or integration test: what is the difference?
3. What is a mock, and what is a fake?

### Deeper

4. How do you test code that deletes cloud resources?
5. What is a contract test?
6. How do you deal with flaky tests?

### Senior and staff

7. How do you test a Terraform module used by many teams?
8. A tested change caused an outage. What do you change?

### Live

9. "Here is a script that rotates certificates. How do you test it?"

## Answer outlines

### 1. Pyramid

Many cheap fast tests, fewer broad ones. Explain the trade of speed and clear failure against realism.

### 2. Unit and integration

A unit test checks a decision with no external parts. An integration test uses a real component.

### 3. Mock and fake

A mock records and checks calls. A fake works, simply. Keep fakes honest with contract tests.

### 4. Deleting code

Separate the plan from the action, test the plan with dangerous cases, dry run by default, limits, a fake plus contract tests and one integration run in a disposable account.

### 5. Contract

A shared statement of an interface that both sides are tested against.

### 6. Flaky

Measure, quarantine with an owner, find the source of non-determinism and fix or delete.

### 7. Shared module

Validate and lint, tests over several inputs, a real apply and destroy in a test account, a second apply with no changes, upgrade from the previous version, versioned releases and a few early adopters.

### 8. Outage

Find which assumption the tests did not cover, add a test at the lowest level that shows it, then ask why it reached everyone: rollout stages, health checks and rollback. Keep the review blameless.

### 9. Certificates

Unit test the decision of what to rotate with a controlled clock. Test edge dates. Fake the issuing service with contract tests. Run against a test authority. Check that the service loads the new certificate, that running twice is harmless and that failure keeps the old one. Alert on expiry independently.

## Quick recall

- Separate deciding from doing.
- Test what must never happen.
- Autospec your mocks.
- Run contract tests against fakes and real.
- Make sure a test can fail.
- Fix flakiness.
- Roll out in stages.

Review these after 1, 3, 7, 21 and 60 days:

1. What does each level of the pyramid prove?
2. Why can a plain mock hide bugs?
3. How do you keep a fake honest?
4. What makes tests flaky?
5. What would you check in a Terraform plan?
6. What let CrowdStrike's bad update reach customers?

## Wrapping up and further reading

Tests are a way of asking "what would hurt if this were wrong?" and checking that first. Take one destructive script you own, pull its decision into a function and write the test for the case that must never happen.

Further reading:

- [Google Testing Blog: just say no to more end-to-end tests](https://testing.googleblog.com/2015/04/just-say-no-to-more-end-to-end-tests.html)
- [Python: unittest.mock and autospeccing](https://docs.python.org/3/library/unittest.mock.html#autospeccing)
- [Terraform: tests](https://developer.hashicorp.com/terraform/language/tests)
- [Pact documentation](https://docs.pact.io/)
- [CrowdStrike: preliminary post incident review](https://www.crowdstrike.com/en-us/blog/falcon-content-update-preliminary-post-incident-report/)
