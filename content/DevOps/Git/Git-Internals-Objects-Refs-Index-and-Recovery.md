---
title: "Git internals: objects, refs, the index and getting work back"
date: 2026-12-29
tags: git, devops, internals, recovery, interview
---

You run `git reset --hard` on the wrong branch and a day of commits disappears from `git log`. Or a force push replaces a colleague's work on the shared branch. Is it gone?

Usually not. Git stores your history as objects that do not change, and branches are only small pointers to them. Once you can see the objects and the pointers, most "lost" work is a matter of finding the right hash. The exception is work Git never stored.

## Why it matters

DevOps and SRE interviews ask about merge against rebase, undoing a bad change and recovering lost commits. At work, the same knowledge matters when a release branch is broken, a secret is committed or a repository grows too large for your pipelines.

This article explains what everyday Git commands change.

## The pieces involved

```mermaid
flowchart LR
    W["Working tree: your files"] -->|"git add"| I["Index: the next commit"]
    I -->|"git commit"| L["Local repository: objects and refs"]
    L -->|"git push"| R["Remote repository"]
    R -->|"git fetch"| L
    L -->|"git switch or restore"| W
```

Almost everything local lives in the `.git` directory. Knowing which of these areas a command changes tells you whether it is safe.

## Objects

Git's database stores four kinds of object, each named by a hash of its content.

| Type | What it holds |
|---|---|
| blob | The contents of one file, without its name |
| tree | A directory: names, modes and the hashes of blobs and trees |
| commit | One top level tree, parent commits, author, committer and message |
| tag | An annotated tag: a target object, tagger and message |

```mermaid
flowchart TD
    B["refs/heads/main"] --> C["commit"]
    C --> P["parent commit"]
    C --> T["tree"]
    T --> F1["blob, named a.txt"]
    T --> F2["same blob, named b.txt"]
```

### Content decides the name

The hash covers a small header, the type and size, followed by the content. Two files containing `hello` are therefore one blob:

```text
100644 blob ce013625030ba8dba906f756967f9e9ca394464a    a.txt
100644 blob ce013625030ba8dba906f756967f9e9ca394464a    b.txt
```

A commit names its tree and its parents:

```text
tree b5b0cccf7401633f12e0fafc6b85731251b86850
author Lab <lab@example.com> 1767225600 +0000
committer Lab <lab@example.com> 1767225600 +0000

add greetings
```

Three results follow:

- A commit is a **snapshot** of the whole project, not a list of differences. Git computes a diff when you ask.
- Changing anything, including the message or the parent, produces a new commit with a new hash. Nothing is edited in place.
- A commit hash depends on all the history behind it, so a change there cannot go unnoticed.

SHA-1 is the common hash format, and newer versions of Git also support SHA-256 repositories.

### Loose objects and packfiles

A new object is first saved as its own compressed file, a loose object. Later, `git gc` gathers objects into packfiles, where similar ones are stored as deltas to save space. Deltas are only a storage technique. The model is still snapshots.

## Refs and HEAD

A ref is a name that points to a hash.

| Ref | Meaning |
|---|---|
| `refs/heads/main` | Your local branch |
| `refs/remotes/origin/main` | Where `main` was on the remote at your last contact |
| `refs/tags/v1.0` | A tag, expected not to move |
| `HEAD` | What you have checked out |

```bash
cat .git/HEAD
git show-ref
```

`HEAD` normally contains `ref: refs/heads/main`: it points to a branch, and committing moves that branch forward. A branch is only one hash, which is why creating one is instant.

In a **detached HEAD**, `HEAD` holds a commit hash directly. Commits made there belong to no branch, so create one with `git switch -c name` before moving away.

Refs can be individual files, lines in `packed-refs` or entries in the newer reftable format. Use `git show-ref` and `git rev-parse` instead of reading files in scripts.

## The index

The index, or staging area, is the proposed next commit. It lists every tracked path with the hash of the content to be committed.

So three versions of one file can exist at once:

```bash
git show HEAD:a.txt
git show :a.txt
cat a.txt
```

These show the last commit, the index and the working tree. `git status` compares them. `MM` means changes staged and further changes not staged.

During a conflict, the index keeps three entries for the file:

```text
100644 ce013625030ba8dba906f756967f9e9ca394464a 1    a.txt
100644 26f343c083952217e74b016dda8c88e11cf5b394 2    a.txt
100644 84f29964e4e77eff52842e1a23c1a8d3b9173794 3    a.txt
```

Stage 1 is the common ancestor, 2 is "ours" and 3 is "theirs". `git add` replaces all three with your resolved version.

## Merge, rebase and cherry-pick

### Merge

If your branch has not moved since the other one started from it, Git can simply move the pointer forward. This is a fast forward. Otherwise it performs a three way merge: it compares both tips with their common ancestor, the merge base, and records a commit with two parents.

### Rebase

Rebase takes your commits and applies them again on top of another base. The results are **new commits** with new hashes.

```mermaid
flowchart RL
    T1["3f0083b topic work, old"] --> M1["365d30a main change"]
    M2["57f3b00 more main work"] --> M1
    T2["c489719 topic work, new"] --> M2
```

| Question | Merge | Rebase |
|---|---|---|
| Existing commits | Unchanged | Replaced by new ones |
| History shape | Shows the real branching | Straight line |
| Conflicts | Resolved once | May appear at each commit |
| Safe on a shared branch | Yes | No, without agreement |

The usual rule: rebase your own unpublished work to tidy it, and do not rewrite history that others have built on.

During a rebase, "ours" and "theirs" feel reversed: "ours" is the branch you are rebasing onto, and "theirs" is your commit being replayed.

### Cherry-pick

`git cherry-pick` applies the change of one commit somewhere else, as a new commit. It suits a fix that must go to a release branch. To find which commit introduced a fault, use `git bisect`, which is [binary search](../../Software%20Engineering/Algorithms/Binary-Search.md) over history.

## Undoing changes

`git reset` moves the current branch. The option decides what else changes.

| Command | Branch moves | Index reset | Working tree reset |
|---|---|---|---|
| `git reset --soft` | Yes | No | No |
| `git reset`, the mixed default | Yes | Yes | No |
| `git reset --hard` | Yes | Yes | Yes |

Other tools:

- `git restore --staged file` removes a change from the index and keeps the file.
- `git restore file` overwrites the file from the index, discarding unstaged edits.
- `git revert commit` adds a new commit that undoes an earlier one. Use it on shared branches.

Reverting a merge needs `git revert -m 1`. Merging the same branch again later will not bring the changes back until you revert the revert.

## The reflog and recovering lost work

The reflog records where `HEAD` and each local branch have pointed. It is local, and is not copied by clone or push.

```bash
git reflog
git reflog show topic
git branch rescue HEAD@{1}
```

Git also saves `ORIG_HEAD` before operations such as reset, merge and rebase.

| What was lost | Recoverable? | How |
|---|---|---|
| Commits after a reset or rebase | Yes, for a while | Reflog, then branch at the hash |
| A deleted branch | Yes, for a while | The hash printed on deletion, or `git reflog` |
| Staged, never committed | Often, contents only | `git fsck --lost-found` |
| Unstaged edits to a file | Not by Git | Editor history or backups |
| Untracked files removed by `git clean` | Not by Git | Backups |

"For a while" has limits. By default, reflog entries expire after 90 days, or 30 days for commits no longer reachable from the branch, and unreachable objects can then be pruned after a further grace period. Recover early.

## Remotes and force pushing

`git fetch` downloads objects and updates `origin/...` refs without touching your branches. `git pull` is a fetch followed by a merge or a rebase.

A push is rejected if it would discard commits on the remote. Forcing removes that protection.

| Option | Refuses when |
|---|---|
| `--force` | Never, on the client side |
| `--force-with-lease` | The remote differs from your `origin/...` ref |
| `--force-with-lease --force-if-includes` | Also when you have not integrated what you fetched |

The lease alone has a trap. A fetch, perhaps run in the background by your editor, updates `origin/main`. The lease then matches, and you overwrite commits you have never looked at. The lab shows this happening.

Real protection belongs on the server: protect important branches against force pushes and deletion.

## Storage and large repositories

Every version of every committed file stays in history. Deleting a large file in a new commit does not shrink the repository.

| Problem | Option |
|---|---|
| Slow clones in CI | Shallow clone with `--depth`, if history is not needed |
| Large history of file contents | Partial clone with `--filter=blob:none` |
| Huge working tree | `git sparse-checkout` |
| Large binary files | Git LFS or an artifact store |
| Slow log and status | `git maintenance start`, commit graph |

A shallow clone can break steps that need history, such as finding the last tag or computing what changed.

### A committed secret

Revoke and replace the secret first. It may already have been copied. Then, if needed, rewrite history with a tool such as `git filter-repo`, tell everyone to clone again and ask your hosting provider about cached views and forks. Removing it in a new commit leaves it in history.

## Common mistakes

### Treating a branch as a container

A branch is a pointer. Deleting it removes the name, not immediately the commits.

### Rewriting shared history

Others still hold the old commits, and their next push or pull may bring them back or conflict.

### Using --force by habit

Use both safety options, and protect the branch on the server.

### Assuming Git saved everything

Only what was added or committed is in the database.

### Running gc while trying to recover

Do not prune or expire anything until you have what you need. Copy the repository first if the work matters.

## Hands-on lab

Goal: look inside the database, then lose work and get it back.

You need Git 2.32 or later and Python 3. Everything happens in a new temporary directory. Start a separate shell, so that the settings disappear when you exit:

```text
bash
```

### Step 1: a clean, repeatable setup

```bash
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
export GIT_AUTHOR_NAME=Lab GIT_AUTHOR_EMAIL=lab@example.com
export GIT_COMMITTER_NAME=Lab GIT_COMMITTER_EMAIL=lab@example.com
export GIT_AUTHOR_DATE='2026-01-01T00:00:00Z' GIT_COMMITTER_DATE='2026-01-01T00:00:00Z'
export GIT_PAGER=cat
LAB=$(mktemp -d)
cd "$LAB"
git init -q -b main repo
cd repo
```

Your own Git configuration is ignored here. Because the names and dates are fixed, your hashes should match the ones shown.

### Step 2: objects

```bash
echo hello > a.txt
echo hello > b.txt
git add a.txt b.txt
git ls-files -s
printf 'blob 6\0hello\n' | python3 -c 'import sys,hashlib; print(hashlib.sha1(sys.stdin.buffer.read()).hexdigest())'
git commit -qm 'add greetings'
git cat-file -p HEAD
git cat-file -p 'HEAD^{tree}'
cat .git/HEAD
git rev-parse main
```

Expected: one hash, `ce0136...`, for both files, and the same value computed by hand. `main` is `5a84b15...`.

### Step 3: three versions of a file

```bash
echo staged > a.txt
git add a.txt
echo working > a.txt
git show HEAD:a.txt
git show :a.txt
cat a.txt
git status --short
git restore --source=HEAD --staged --worktree a.txt
```

### Step 4: a conflict

```bash
git switch -qc feature
echo 'from feature' > a.txt
git commit -qam 'feature change'
git switch -q main
echo 'from main' > a.txt
git commit -qam 'main change'
git merge feature
cat a.txt
git ls-files -s
git merge --abort
```

Expected: the merge fails, and `a.txt` has index stages 1, 2 and 3.

### Step 5: rebase

```bash
git switch -qc topic
echo topic > t.txt
git add t.txt
git commit -qm 'topic work'
git switch -q main
echo more > m.txt
git add m.txt
git commit -qm 'more main work'
git log --oneline -1 topic
git switch -q topic
git rebase -q main
git log --oneline -1
git reflog show topic
```

Expected: the same message with a different hash, `3f0083b` before and `c489719` after.

### Step 6: lose commits and get them back

```bash
git switch -q main
git log --oneline
git reset -q --hard HEAD~1
git log --oneline -1
git reflog -2
git reset -q --hard 'HEAD@{1}'
git log --oneline -1

git branch -D topic
git reflog | grep 'topic work'
git branch topic c489719
git log --oneline -1 topic
```

### Step 7: what can and cannot be saved

```bash
echo 'precious staged work' > s.txt
git add s.txt
echo 'never added' >> m.txt
git reset -q --hard
ls
cat m.txt
git fsck --lost-found
grep -l 'precious' .git/lost-found/other/*
```

Expected: `s.txt` is gone, but `grep` finds a file holding its contents, without its name. The line "never added" is nowhere.

`git fsck` also lists a dangling commit. With `--lost-found`, commits held only by the reflog are listed too.

### Step 8: packing

```bash
git count-objects -v
git gc -q
git count-objects -v
```

Expected: the loose count drops to zero. With Git 2.41 or later, `packs` shows 2: the second pack holds objects that nothing refers to, so that they can expire later.

### Step 9: the force push trap

```bash
cd "$LAB"
git init -q --bare -b main server.git
git clone -q server.git alice
cd alice
echo one > f
git add f
git commit -qm 'first'
git push -q origin main
cd ..
git clone -q server.git bob
cd bob
echo two >> f
git commit -qam 'bob adds a fix'
git push -q
cd ../alice
echo alice > g
git add g
git commit -qm 'alice work'
git push --force-with-lease
git fetch -q
git push --force-with-lease --force-if-includes
git push --force-with-lease
git --git-dir=../server.git log --oneline
```

Expected: the first push is rejected as `stale info`. After the fetch, adding `--force-if-includes` still rejects it. The lease alone succeeds, and Bob's commit has vanished from the server.

### Step 10: repair it

```bash
git reflog show origin/main
git rebase -q 'origin/main@{1}'
git push -q --force-with-lease
git --git-dir=../server.git log --oneline
```

Expected: the server now has `first`, then Bob's fix, then Alice's work.

### Break it

Before cleaning up, try these without looking back:

- Check out an old commit, commit something, switch away and recover it.
- Delete `main` while on another branch and restore it.
- Stop a rebase in the middle of a conflict and return to where you began.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

Then type `exit`.

## A real incident: Jenkins repositories force pushed

The Jenkins project [reported](https://www.jenkins.io/blog/2013/11/25/summary-report-git-repository-disruption-incident-of-nov-10th/) that in November 2013 a developer started a partly misconfigured Gerrit replication plugin, pointed at a local directory holding 186 cloned repositories.

- The clones were about two months old.
- The plugin forced its pushes by default, so branches on GitHub were moved back to older commits.
- The newer commits were still on the server. What was lost was the branch pointing to them.
- Developers with current clones pushed them back, and most popular plugins were restored within 24 hours.
- GitHub support restored most branch heads, and a script reading GitHub's events API found others, which were restored by hand.
- The project planned to record every ref change and to narrow access.

Lessons: block forced updates where you can, keep a record of where refs pointed, and remember that automation repeats a mistake very quickly.

## Troubleshooting

| Symptom | Likely cause | What to do |
|---|---|---|
| Commits missing after reset or rebase | Branch moved | Find the hash in `git reflog` |
| Push rejected as non fast forward | Remote has commits you lack | Fetch, then rebase or merge |
| "You are in detached HEAD state" | A commit or tag is checked out | `git switch -c name` to keep work |
| Same conflict again and again | Long lived branch | Integrate more often, or enable `rerere` |
| Duplicate commits after a pull | Someone rewrote history | Rebase your own commits onto the new branch |
| Repository is very large | Big files in history | `git count-objects -vH`, then filter or move to LFS |
| `index.lock` exists | Another Git process, or one that crashed | Check no Git process is running before removing it |
| Version from tags fails in CI | Shallow clone | Fetch more history and tags |

## At scale

- Protect main branches: require review and checks, and forbid force pushes and deletion.
- Enforce rules on the server. Local hooks can be skipped.
- Large monorepos combine partial clone, sparse checkout and background maintenance.
- CI should fetch only what it needs, and cache or mirror repositories to reduce load on the server.
- Keep independent backups. A clone is useful, but holds only what it has fetched and not the server's settings.
- Scan for secrets before they are merged.

## Interview questions

Answer each aloud before reading the outlines.

### Core

1. What is a commit?
2. What is a branch?
3. What is the difference between merge and rebase?

### Deeper

4. Explain soft, mixed and hard reset.
5. You ran `git reset --hard` and lost commits. What now?
6. How is `git revert` different from `git reset`?

### Senior and staff

7. A production key was pushed to the main branch. What do you do?
8. Cloning your monorepo takes 20 minutes in CI. How do you improve it?

### Live

9. "Someone force pushed to main and yesterday's commits are gone. Go."

## Answer outlines

### 1. Commit

An immutable object naming one tree, its parents, author, committer and message. A snapshot identified by its hash.

### 2. Branch

A movable ref holding a commit hash. `HEAD` usually points to it.

### 3. Merge and rebase

Merge joins histories and keeps existing commits. Rebase replays commits as new ones. Choose by whether others depend on them and what history the team wants.

### 4. Reset

Soft moves the branch only. Mixed also resets the index. Hard also overwrites the working tree, so unstaged work can be lost.

### 5. Recovery

Stop, check `git reflog` or `ORIG_HEAD`, create a branch at the old hash and verify. Uncommitted unstaged changes are not in Git.

### 6. Revert and reset

Revert adds an opposite commit and keeps history, so it is safe on shared branches. Reset moves a branch and hides commits from it.

### 7. Pushed key

Revoke and rotate immediately, check usage logs, then decide on a history rewrite and coordinate it. Handle forks and caches. Add scanning so it is caught before merge.

### 8. Slow clone

Measure first. Then shallow or partial clone according to what the job needs, sparse checkout, a nearby mirror or cache, and moving large files out.

### 9. Lost commits on main

Pause pushes and automation. Find the previous hash from a colleague's clone, the server's audit or activity log, a CI run or your own `git reflog show origin/main`. Check what has been pushed since, so restoring does not remove it. Restore the branch, verify with the team, then protect it and find how the forced push was possible.

A bare repository keeps no reflog by default, so do not assume the server has one.

## Quick recall

- Objects are immutable and named by content.
- A commit is a snapshot.
- A branch is a pointer; `HEAD` says where you are.
- The index is the next commit.
- Rebase makes new commits.
- Revert on shared branches.
- Check the reflog before despairing.
- Rotate a leaked secret first.

Review these after 1, 3, 7, 21 and 60 days:

1. Name the four object types.
2. Why do two identical files take one blob?
3. What are index stages 1, 2 and 3?
4. Which work can Git not recover?
5. Why is `--force-with-lease` alone not enough?
6. What does `git fetch` change?
7. How long do reflog entries last by default?

## Wrapping up and further reading

Git is a store of unchanging objects with a few movable names on top. When something seems lost, ask which name moved and where it pointed before. Run the lab once, especially steps 6, 7 and 9, until recovery feels routine.

Further reading:

- [Pro Git: Git objects](https://git-scm.com/book/en/v2/Git-Internals-Git-Objects)
- [git reflog documentation](https://git-scm.com/docs/git-reflog)
- [git push documentation, including the lease options](https://git-scm.com/docs/git-push)
- [git gc documentation](https://git-scm.com/docs/git-gc)
- [git filter-repo](https://github.com/newren/git-filter-repo)
- [GitHub: removing sensitive data from a repository](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/removing-sensitive-data-from-a-repository)
- [Jenkins: report on the repository disruption](https://www.jenkins.io/blog/2013/11/25/summary-report-git-repository-disruption-incident-of-nov-10th/)
