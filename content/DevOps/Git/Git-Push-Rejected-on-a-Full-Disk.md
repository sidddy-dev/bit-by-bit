---
title: "git push is rejected for everyone on one server"
date: 2027-01-02
tags: devops, git, linux, disk, troubleshooting, interview
---

Many customers suddenly cannot deploy. Their `git push` commands to your hosted Git server are rejected, and the affected customers share one repository server. Their sites are still up. What do you do first, what do you check, and how do you restore pushes without losing data?

The short answer: treat it as one server problem, not many customer problems. Check the disk first, both space and inodes, because a shared volume that cannot take new files blocks every repository on it. Restore room in a way that deletes nothing, usually by growing the volume. Only then compact or move the repository that filled it.

## Why it matters

A Git server that cannot accept pushes stops deployments, including urgent fixes, even while every website looks healthy. Interviewers like this question because the quick reactions, deleting files or running a cleanup at once, can lose data or make things worse.

This builds on [Git internals and recovery](Git-Internals-Objects-Refs-Index-and-Recovery.md), [filesystems and inodes](../../Linux/Filesystems-Inodes-and-the-Page-Cache.md) and [EBS and other AWS storage](../../AWS/Storage/S3-EBS-EFS-and-Lifecycle.md).

## The pieces involved

```mermaid
flowchart LR
    C["Developer: git push"] --> R["Server: receive-pack"]
    R --> Q["Quarantine directory"]
    Q --> O[("Repository objects")]
    O --> F["Branch is updated"]
    F --> D["Deployment starts"]
    V[("One shared volume")] --- Q
    V --- O
```

On the server, a program called `receive-pack` handles the push. It first stores the incoming objects in a temporary quarantine directory inside the repository. Objects are the files in which Git keeps your commits and their contents. Only when they have arrived safely, and the server's pre-receive check has passed, are they moved into the repository and the branch updated.

All repositories on the server share one volume. One very large repository can therefore stop pushes to all the others.

Two limits apply to that volume. Space is the number of blocks for file contents. Inodes are the records the filesystem needs for every file and directory. You can run out of either.

## How it works

### The error, and what it does not tell you

A rejected push often looks like this:

```text
error: remote unpack failed: unable to create temporary object directory
 ! [remote rejected] main -> main (unpacker error)
```

It means the server could not create the quarantine directory. It does not say why. The lab below produces this exact message in four different ways:

| Cause | How to confirm it |
|---|---|
| No free blocks | `df -h` shows 100% |
| No free inodes | `df -i` shows 100% |
| Wrong ownership or permissions | `ls -ld <repo.git>/objects` |
| Filesystem mounted read-only | `grep " /srv " /proc/mounts` shows `ro` |

If the volume has a little room left, the directory may be created and the push may fail later instead, with messages such as `unpack-objects abnormal exit`, `index-pack abnormal exit` or `No space left on device`.

### Is any data lost?

A rejected push changes no branch, and the developer still has the commits locally. They can push again once the server is fixed. The risk of loss comes from what you do next on the server.

### What to do first

1. Confirm the scope: which server, which repositories, since when.
2. Tell people. Open an incident and post an update, so customers stop retrying and plan around it.
3. Read the server's own error and check the volume.
4. Pause scheduled jobs that write to the volume, such as repository maintenance.
5. Take a snapshot before you change anything.

### What to check

These commands only read. Replace `/srv/git` with your data volume.

```bash
df -h /srv/git
df -i /srv/git
grep " /srv/git " /proc/mounts
du -xsh /srv/git/* 2>/dev/null | sort -h | tail -20
git -C <repo.git> count-objects -vH
lsof +L1
sudo dmesg -T | tail -50
```

- `du` finds the large repositories. It reads the whole tree and adds disk load, so run it with care.
- `count-objects` shows how big one repository is. `size-garbage` counts leftover files that Git does not recognise.
- `lsof +L1` lists deleted files that a process still holds open. Their space is not freed until the process closes them.
- `dmesg` shows disk errors, which can turn a filesystem read-only.

Read your alert closely too. The standard `check_disk` monitoring plugin reports what is free, not what is used. A line ending `(4% inode=1%)` means 4% of the space and only 1% of the inodes are left.

### Restore pushes without deleting data

Start with the safest action that gives you room.

Grow the volume. It removes nothing. On AWS:

```bash
aws ec2 create-snapshot --volume-id <vol-id> --description "before resize"
aws ec2 modify-volume --volume-id <vol-id> --size <new-GiB>
aws ec2 describe-volumes-modifications --volume-ids <vol-id>
```

Wait until the modification reaches `optimizing`, then extend what is on the volume:

```bash
lsblk
sudo growpart <disk> <partition-number>   # only if the volume has partitions
sudo resize2fs <device>                   # ext4
sudo xfs_growfs /srv/git                  # XFS
df -h /srv/git && df -i /srv/git
```

You cannot make an EBS volume smaller later, and you can change one only up to four times in 24 hours, so choose a size with room to spare. On ext4, growing adds inodes in the same proportion as space.

If you cannot grow at once on ext4, there is often a hidden reserve. By default ext4 keeps 5% of its blocks for the root user. Lowering it frees space immediately:

```bash
sudo tune2fs -l <device> | grep -i 'reserved block count'
sudo tune2fs -m 1 <device>
```

Write down the old value and treat this as a bridge, not a fix. It does not help if you are out of inodes.

You can also remove or move files that are clearly not repository data, such as old logs, once you know what they are.

If the cause was not space, fix that cause: restore ownership and permissions, or find out why the filesystem became read-only and check it before mounting it for writing again.

### Deal with the large repository

Git compacts a repository with `git gc`, which gathers objects into pack files. It writes the new pack before it removes the old files, so for a while it needs extra space, possibly as much as the repository itself.

So do not run `git gc` on a full volume. In the lab, a `gc` with too little room fails, leaves a temporary file behind and fills the volume again.

Once there is room:

1. Make sure no Git process is using the repository, and back it up.
2. Look for leftover temporary files. List them before removing anything, and keep the age filter.

```bash
pgrep -af git
find <repo.git>/objects -type f -name 'tmp_*' -mtime +1 -ls
find <repo.git>/objects -type f -name 'tmp_*' -mtime +1 -delete
```

3. Compact it, limiting memory and processor use, then check it:

```bash
git -C <repo.git> -c pack.threads=1 -c pack.windowMemory=256m gc
git -C <repo.git> fsck --full
git -C <repo.git> count-objects -vH
```

`pack.threads` and `pack.windowMemory` protect the server's memory. They do not reduce the disk space needed.

Avoid `git gc --prune=now` on a server: it removes unused objects at any age, and can damage a repository that something else is writing to. If repositories borrow objects from each other, for example forks set up with Git alternates, check that before any cleanup.

If there is still not enough room, move that repository to another volume while writes to it are stopped, and compact it there.

### Verify

Push to a test repository on the same server, watch space and inodes for a while, then tell customers to push again.

## Common mistakes

| Wrong | Right | Why |
|---|---|---|
| Deleting files inside a repository by hand | Grow the volume first | A missing object breaks history |
| Running `git gc` straight away | Make room first | It needs space to work and can leave more behind |
| Checking only `df -h` | Check `df -i` as well | Inodes run out separately |
| Assuming the message means a full disk | Confirm the cause | Permissions and read-only mounts look the same |
| Rewriting a customer's history to shrink it | Agree it with the customer | It changes their commits |
| Restarting the server | Read the error and the disk | A restart frees no repository space |

## Hands-on lab

Goal: fill a small disk, see the push error, restore service, watch an early `git gc` make things worse, then repair it properly.

You need Docker and internet access. The lab creates a 64 MB ext4 disk inside a privileged container. Because privileged containers have wide access to the Docker host, run it only on your own test machine. It was run with Docker Desktop on Apple silicon. Use bash, and keep the same shell for every step.

### Set up

`r` runs a command as root. `u` runs it as an ordinary user, as a Git service would.

```bash
docker run -d --name gitfull-lab --privileged alpine:3.22 sleep 3600 >/dev/null
r() { docker exec gitfull-lab sh -c "$1" 2>&1; }
u() { docker exec -u 1000:1000 -e HOME=/tmp gitfull-lab sh -c "$1" 2>&1; }

r 'apk add -q git e2fsprogs e2fsprogs-extra losetup'
r 'truncate -s 64M /disk.img && mkfs.ext4 -q -F -N 2048 /disk.img'
r 'mkdir -p /srv && mount -o loop /disk.img /srv && chmod 1777 /srv'

u 'git config --global user.email lab@example.com
git config --global user.name lab
git config --global init.defaultBranch main
git init -q --bare /srv/big.git
git init -q --bare /srv/small.git
git init -q /tmp/big
git init -q /tmp/small
cd /tmp/big
for i in 1 2 3 4; do
  head -c 5000000 /dev/urandom > f$i
  git add f$i && git commit -qm c$i && git push -q /srv/big.git main
done
cd /tmp/small
echo hi > a && git add a && git commit -qm first && git push -q /srv/small.git main'
```

### Steps

1. Fill the disk, then push to the small repository.

```bash
u 'dd if=/dev/zero of=/srv/filler bs=64k 2>/dev/null'
u 'cd /tmp/small && echo more >> a && git commit -qam more && git push /srv/small.git main'
```

Expected: `unable to create temporary object directory`. The small repository fails although it did not fill anything.

2. Investigate.

```bash
r 'df -h /srv; df -i /srv; du -xsh /srv/*'
u 'git -C /srv/big.git count-objects -vH'
```

Expected: 100% of space used, few inodes used.

3. Release the ext4 reserve and push again.

```bash
r 'tune2fs -m 1 $(losetup -j /disk.img | cut -d: -f1); df -h /srv'
u 'cd /tmp/small && git push /srv/small.git main'
```

Expected: the push now succeeds, and nothing was deleted.

4. Now run `git gc` too early.

```bash
u 'git -C /srv/big.git -c pack.threads=1 gc'
u 'git -C /srv/big.git count-objects -vH'
r 'df -h /srv'
u 'cd /tmp/small && echo again >> a && git commit -qam again && git push /srv/small.git main'
```

Expected: `gc` fails with an out of disk space error, `size-garbage` is no longer zero, the disk is full again and the push fails.

### Fix

Grow the disk, remove the leftover temporary file, then compact and check.

```bash
r 'truncate -s 160M /disk.img
dev=$(losetup -j /disk.img | cut -d: -f1)
losetup -c $dev && resize2fs $dev
df -h /srv; df -i /srv'
u 'find /srv/big.git/objects -type f -name "tmp_*" -print -delete'
u 'git -C /srv/big.git gc -q && git -C /srv/big.git fsck --full && git -C /srv/big.git count-objects -vH'
u 'cd /tmp/small && git push /srv/small.git main'
```

Expected: more space and more inodes, no garbage, a single pack and a successful push. The lab skips the age filter on `find` because nothing else is running.

### Break it

Produce the same error without a full disk.

Use up the inodes:

```bash
u 'mkdir /srv/many; i=0; while touch /srv/many/$i 2>/dev/null; do i=$((i+1)); done'
r 'df -h /srv; df -i /srv'
u 'cd /tmp/small && echo x >> a && git commit -qam x && git push /srv/small.git main'
u 'rm -rf /srv/many'
```

Then break the permissions, and after that make the filesystem read-only:

```bash
r 'chmod 555 /srv/small.git/objects'
u 'cd /tmp/small && git push /srv/small.git main'
r 'chmod 755 /srv/small.git/objects'

r 'mount -o remount,ro /srv'
u 'cd /tmp/small && git push /srv/small.git main'
r 'mount -o remount,rw /srv'
u 'cd /tmp/small && git push /srv/small.git main'
```

Expected: the same message each time while something is broken, and a successful push at the end.

### Clean up

```bash
r 'umount /srv'
docker rm -f -v gitfull-lab
```

## A practice scenario

This story is built for practice.

Deployments start failing for many customers at once. Each reports a rejected push with `unable to create temporary object directory`. Their websites are up, so nothing else is alerting loudly.

The clue is what the failures share: one repository server. Its data volume is nearly full, and one repository is far larger than the rest. Someone has already tried `git gc` on it, and it could not finish.

The fix is to snapshot the volume, grow it and confirm that a push works. With service restored, you clear the leftover temporary files, compact the large repository and check it. Then you talk to its owner about what is making it so large.

The lesson is that cleanup needs free space. Make room first, and tidy up second.

## Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| Push rejected, cannot create temporary directory | Blocks, inodes, permissions or read-only mount | `df -h`, `df -i`, `ls -ld`, `/proc/mounts` |
| `unpack-objects` or `index-pack` abnormal exit | Volume filled during the push, or low memory | The lines above it, `dmesg` |
| `git gc` fails with out of disk space | Not enough room for the new pack | Free space against repository size |
| `du` total is much lower than what `df` shows as used | Deleted files still open | `lsof +L1` |
| `df` shows nothing available but used is less than size | ext4 reserved blocks | `tune2fs -l` |
| `size-garbage` above zero | Interrupted or failed Git operations | `tmp_*` files and their age |
| Automatic `gc` never runs | An old failure left `gc.log` | Read `gc.log` in the repository |

## At scale

- Alert on time until full, not only on a percentage, and page someone who owns the alert.
- Alert on inodes as well as space.
- Limit what a push can bring: `receive.maxInputSize` for its size, a pre-receive hook for large files.
- Keep large binaries out of Git, or use Git LFS.
- Give very large repositories their own volume or server, so one cannot block the rest.
- Watch for failing maintenance. By default the server runs `git gc --auto` after a push, and a failure can go unnoticed.
- Rehearse the resize, including the filesystem step, before you need it.

The trade-off: more volumes limit how far one problem spreads, but they are more to monitor and you need a way to move repositories between them. A generous disk delays the problem without removing it.

## Interview questions

### Core

1. What is the difference between running out of space and running out of inodes?
2. Why is nothing lost on the developer's side when a push is rejected?

### Intermediate

3. What can cause `unable to create temporary object directory`?
4. Why can `git gc` fail on a full disk, and what can it leave behind?

### Senior

5. Many customers cannot push to one shared Git server. What do you do first, what do you check, and how do you restore pushes without losing data?
6. You cannot resize the volume right now. What are your options?
7. How would you stop one repository from blocking everyone again?

Follow-ups: What if `df -h` shows free space? What if the volume has already been changed four times today?

## Answer outlines

### 1. Space and inodes

Space holds file contents. Inodes are needed for each file and directory. Either at zero stops new files.

### 2. Rejected push

No branch changed on the server and the commits are still local.

### 3. Causes

No blocks, no inodes, wrong permissions or a read-only filesystem.

### 4. gc

It writes new packs before removing old files. A failed run can leave temporary files that use the remaining space.

### 5. The incident

Confirm scope and communicate, check space, inodes, mount and permissions, snapshot, grow the volume, test a push, then compact or move the large repository and verify it. Delete nothing inside repositories.

### 6. No resize

Lower the ext4 reserve, remove known non-repository files such as old logs, or move a repository to another volume. If the volume cannot be changed, attach a second one.

### 7. Prevention

Growth alerts with an owner, size limits, large files elsewhere, isolation of big repositories and monitored maintenance.

## Quick recall

- One shared volume, many affected repositories.
- `df -h` and `df -i`.
- Same error, four causes.
- Grow first, clean second.
- `git gc` needs room.

Review after 1, 3, 7, 21 and 60 days:

1. What does `inode=1%` mean in `check_disk` output?
2. Which four causes give the temporary directory error?
3. What does `tune2fs -m` change?
4. Why should you not run `git gc` on a full disk?
5. What do you do before resizing a volume?

## Wrapping up and further reading

When many pushes fail together, look at what they share. Make room without deleting anything, prove a push works, and only then clean up.

Further reading:

- [git-receive-pack: quarantine environment](https://git-scm.com/docs/git-receive-pack)
- [git-gc](https://git-scm.com/docs/git-gc)
- [git-count-objects](https://git-scm.com/docs/git-count-objects)
- [AWS: modify an EBS volume](https://docs.aws.amazon.com/ebs/latest/userguide/ebs-modify-volume.html)
- [Monitoring Plugins](https://github.com/monitoring-plugins/monitoring-plugins)
