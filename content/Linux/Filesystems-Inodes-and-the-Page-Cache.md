---
title: "Filesystems and I/O: why a disk is full when it isn't, and what fsync promises"
date: 2026-12-29
tags: linux, filesystems, io, inodes, page cache, fsync, interview
---

Your service starts failing with `No space left on device`. You run `df -h` and the disk is 40% used. Or `df` says it is nearly full, but `du` over the same filesystem adds up to half of that. What is going on?

The short answer is that a filesystem can run out of more than one thing, and a file is not the same as a file name. Space is handed out in blocks, each file is described by an inode, names are entries in directories that point at inodes, and a file's space is only freed when no name and no running process refers to it. On top of that, most writes land in memory first and reach the disk later, which is why `fsync` exists and why it is slow.

## Why it matters

In production, this topic sits behind full disks, services that lose data after a crash, databases with slow commits, and hosts with high load but idle CPUs. In interviews, it shows up as troubleshooting rounds ("the disk is full, go"), Linux internals questions ("what happens when you delete an open file?") and system design follow-ups ("when is this write actually durable?").

It builds on [processes and threads](Process_And_Threads.md), because open files belong to processes, and on [virtual memory](Virtual_Memory.md), because file data is cached in RAM.

## The pieces involved

```mermaid
flowchart TD
    A[Application] -->|"open, read, write, fsync, rename"| S[System calls]
    S --> V["VFS: one interface for every filesystem"]
    V --> DC["Dentry cache: name to inode lookups"]
    V --> IC["Inode cache: file metadata"]
    V --> PC["Page cache: file data in RAM"]
    PC -->|"writeback of dirty pages"| FS["Filesystem: ext4, XFS"]
    V -.->|"O_DIRECT bypasses the page cache"| FS
    FS --> BL["Block layer: queues and I/O scheduler"]
    BL --> DR["Device driver: NVMe, SCSI, virtio"]
    DR --> D[("Disk or cloud volume")]
```

Read it from top to bottom. Your program asks the kernel for things using system calls, which are the doorway from a program into the kernel.

- The VFS (virtual filesystem switch) is the kernel layer that lets `cat` work the same way on ext4, XFS, NFS, tmpfs or `/proc`.
- An inode is the record that describes one file: owner, permissions, size, timestamps, link count and where its data lives. It does not contain the file's name.
- A directory entry, or dentry, maps a name to an inode number. A directory is essentially a list of these. The kernel caches them so it does not have to read the disk for every path lookup.
- The page cache keeps file data in RAM in fixed-size chunks called pages, usually 4 KB.
- The filesystem decides which disk blocks belong to which file. ext4 and XFS both keep a journal, a log of intended changes that lets them recover their own structure after a crash.
- The block layer queues requests for the device and may reorder them.

Think of a library. The catalogue card (inode) describes a book and says which shelf it is on. The title index (directory) points to cards. The book can be listed under two titles, and it is only thrown away when no title lists it and nobody is still reading it.

## Names, inodes and links

Create a file, give it a second name, and look at both. The output is illustrative.

```console
$ echo hello > a.txt
$ ln a.txt b.txt
$ ls -li a.txt b.txt
1311 -rw-r--r-- 2 you you 6 Dec 29 10:00 a.txt
1311 -rw-r--r-- 2 you you 6 Dec 29 10:00 b.txt
$ stat -c '%i links=%h size=%s' a.txt
1311 links=2 size=6
```

Both names show the same inode number, 1311, and a link count of 2. `ln` made a hard link: a second name for the same file. Neither name is the "real" one.

Now run `rm a.txt`. It does not delete the file. It calls `unlink()`, which removes one name and lowers the link count to 1. The kernel frees the inode and its blocks only when both of these are true:

- The link count is 0, so there are no names left.
- No process still has the file open or mapped into memory.

The second condition causes one of the most common disk full puzzles.

### What an open file looks like inside

```mermaid
flowchart LR
    P1["Process: fd 3"] --> O1["Open file description: offset and flags"]
    P2["Forked child: fd 3"] --> O1
    P3["Another process: fd 5"] --> O2["Open file description: its own offset"]
    O1 --> I["Inode 1311"]
    O2 --> I
    N1["Name: a.txt"] --> I
    N2["Name: b.txt"] --> I
```

A file descriptor (fd) is a small number in a process's table. It points to an open file description, which holds the current position and the open flags, and that points to the inode. A forked child shares its parent's description, so they move the same position. Two separate `open()` calls get separate descriptions. Interviewers like this distinction because it explains why two writers can overwrite each other, and why `O_APPEND` (always write at the end) is what log files use.

### Symbolic links

A symbolic link (`ln -s`) is its own small file whose content is a path. It can point to another filesystem, to a directory, or to nothing at all. A hard link cannot cross filesystems, because inode numbers are only unique within one filesystem, and you cannot hard link directories.

### Paths and permissions

To open `/var/log/app.log`, the kernel looks up `var` in `/`, then `log` in that directory, then `app.log`. You need execute (search) permission on every directory along the way. Deleting or renaming a file is a change to the directory, so it needs write permission on the directory, not on the file.

## Why a filesystem says it is full

The error is called `ENOSPC`. Start with this flow and the rest of the section explains each branch.

```mermaid
flowchart TD
    E["Write fails with No space left on device"] --> A{"Does df -h show it full?"}
    A -->|No| B{"Does df -i show 100 percent inodes used?"}
    B -->|Yes| I["Out of inodes: too many files"]
    B -->|No| Q["Check you are looking at the right mount, then quotas"]
    A -->|Yes| C{"Does du roughly match df?"}
    C -->|Yes| R["Really full: find large files, clean up or grow"]
    C -->|No, du is much smaller| H["Deleted but open files, or files hidden under a mount"]
```

Run `findmnt -T /path/that/failed` first. It tells you which filesystem that path is actually on, which is often not the one you were looking at.

### Out of blocks

This is the obvious case: `df -h` shows 100%. There is one twist. By default, ext4 reserves 5% of blocks for the root user, so `df` can show 0 available to ordinary users even though Used is still smaller than Size. You can see the reservation:

```bash
sudo tune2fs -l /dev/<device> | grep -E 'Block count|Reserved block count'
```

### Out of inodes

This output is from the lab below, on a deliberately tiny filesystem:

```console
$ df -h /mnt/lab
Filesystem      Size  Used Avail Use% Mounted on
/dev/loop0       60M   24K   56M   1% /mnt/lab
$ df -i /mnt/lab
Filesystem     Inodes IUsed IFree IUse% Mounted on
/dev/loop0        128   128     0  100% /mnt/lab
```

Almost all the space is free, but every inode is used, so creating a file fails with the same error. ext4 fixes the number of inodes when the filesystem is created (`mkfs.ext4 -N` or `-i`). Millions of tiny files, such as session files, cache entries or a mail queue, can use them all. XFS creates inodes as it needs them, up to a limit, so it hits this much less often.

To find the culprit, count files instead of measuring size:

```bash
sudo find /var -xdev -type f | awk -F/ 'NF>3 {print "/"$2"/"$3"/"$4}' | sort | uniq -c | sort -rn | head
```

`-xdev` stops `find` from wandering into other filesystems. This walks every file, so on a busy host run it with `ionice -c3 nice`.

### Deleted but still open

A log grows to many gigabytes. Someone runs `rm` on it. `df` does not change, because the application still has it open and keeps writing to it. `du` walks directory names, so it cannot see the file any more. That is why the two disagree.

Find such files:

```bash
sudo lsof -nP +L1
sudo find /proc/[0-9]*/fd -lname '*(deleted)' -printf '%p -> %l\n' 2>/dev/null
```

`+L1` means "open files with fewer than 1 link". To free the space without restarting the process, truncate the file through the process's own descriptor:

```bash
sudo sh -c ': > /proc/<pid>/fd/<fd>'
```

This works even if the process opened the file read-only, because opening that `/proc` path opens the underlying file again. It destroys the file's contents, so check you have the right descriptor, and copy it out first if you need the data.

If the writer did not open the file with `O_APPEND`, it carries on writing at its old position. The file then has a hole at the start: its apparent size looks large, but the hole uses no blocks.

### Hidden under a mount

Files written into a directory before something was mounted on it are still on the parent filesystem, using space, but you cannot see them. A bind mount shows the parent without the mounts on top:

```bash
sudo mkdir -p /mnt/rootview
sudo mount --bind / /mnt/rootview
sudo du -xsh /mnt/rootview/var
sudo umount /mnt/rootview
```

A plain `--bind` does not carry over submounts, which is exactly what you want here.

## The write path, fsync and the block layer

### What write() really does

```mermaid
sequenceDiagram
    participant App as Application
    participant K as Kernel page cache
    participant F as Flusher threads
    participant D as Disk
    App->>K: write(fd, data)
    K->>K: copy into pages and mark them dirty
    K-->>App: success, data is only in RAM
    Note over K,F: later, when pages are old or too many are dirty
    F->>D: write back dirty pages
    App->>K: fsync(fd)
    K->>D: write remaining data and metadata, flush the device cache
    D-->>K: done or error
    K-->>App: 0, or -1 with an error such as EIO
```

A successful `write()` usually means only that the kernel has your data in memory. A page that has been changed but not yet written to disk is called dirty. If the machine loses power now, that data is gone. Writing dirty pages out is called writeback, and a few settings control when it happens:

```console
$ sysctl vm.dirty_background_ratio vm.dirty_ratio vm.dirty_expire_centisecs
vm.dirty_background_ratio = 10
vm.dirty_ratio = 20
vm.dirty_expire_centisecs = 3000
```

- Above `dirty_background_ratio` percent of available memory, background threads start writing pages out.
- Above `dirty_ratio`, the processes doing the writing are slowed down until writeback catches up. This is when a fast writer suddenly stalls.
- Pages dirty for longer than `dirty_expire_centisecs`, 30 seconds here, are written on the next pass.

You can watch the backlog with `grep -E '^(Dirty|Writeback):' /proc/meminfo`.

Reads work the other way round. A page cache hit needs no disk access, and when you read sequentially the kernel fetches the next chunk before you ask, which is called readahead. This is why the second run of a job is often much faster. It is also why a large `buff/cache` figure in `free` is normally useful work, not memory that is used up.

### What fsync promises

`fsync(fd)` writes the file's dirty data and metadata to stable storage, including flushing the device's own cache, and returns only when the device says it is done. `fdatasync(fd)` skips metadata that is not needed to read the data back, such as the modification time, so it can be cheaper.

It costs real time. In the lab below, writing 8 MB in 4 KB blocks gave:

```console
$ dd if=/dev/zero of=/mnt/lab/a bs=4k count=2000
8192000 bytes (8.2 MB, 7.8 MiB) copied, 0.00496017 s, 1.7 GB/s
$ dd if=/dev/zero of=/mnt/lab/b bs=4k count=2000 oflag=dsync
8192000 bytes (8.2 MB, 7.8 MiB) copied, 0.645556 s, 12.7 MB/s
```

The first only filled the page cache. The second waited for every block to be durable. Your numbers will differ, but the gap is usually large. Databases cope with this by group commit: many transactions share one flush.

Two details separate a good answer from a great one.

The first is that the directory needs syncing too. A new file's name lives in its directory, and `fsync` on the file does not necessarily make that entry durable. After creating or renaming a file you care about, open the directory and `fsync` it.

The second is that a failed `fsync` cannot simply be retried. When writeback fails, the kernel records the error and reports it to the files that were open at the time. Linux filesystems commonly mark the failed pages clean, so there is nothing left to write again. Your next `fsync` can then succeed although the data never reached the disk.

### Durability choices

| Option | What it does | Use it when |
|---|---|---|
| `write` only | Fast, data lost on power failure | Caches, data you can rebuild |
| `fsync` or `fdatasync` | Durable at the points you choose | Most databases and queues |
| `O_SYNC` or `O_DSYNC` | Every write waits for durability | Simple, low-rate, critical writes |
| `O_DIRECT` | Bypasses the page cache, needs aligned buffers | Databases that manage their own cache |

`O_DIRECT` on its own does not promise durability. It skips the page cache, but the device cache and file metadata may still need a flush.

### From filesystem to device

Modern kernels use a multi-queue block layer (blk-mq): each CPU submits to its own queue, which maps onto the device's hardware queues. Each device has an I/O scheduler, and the one in brackets is active. In the lab container:

```console
$ cat /sys/block/loop0/queue/scheduler
[none] mq-deadline kyber
```

- `none` does no reordering. It is common for fast NVMe drives, which handle many requests in parallel.
- `mq-deadline` limits how long a request can wait, and suits slower or rotating disks.
- `bfq` shares the disk fairly between processes and favors interactive use.
- `kyber` tunes queue depths to hit latency targets on fast devices.

Which ones you see depends on your kernel.

### Is the disk the bottleneck?

```bash
iostat -x 1
pidstat -d 1
cat /proc/pressure/io
```

`iostat` and `pidstat` come from the sysstat package.

| Column | Meaning | How to read it |
|---|---|---|
| `r/s`, `w/s` | Requests completed per second | Compare with the volume's IOPS limit |
| `rkB/s`, `wkB/s` | Throughput | Compare with the throughput limit |
| `r_await`, `w_await` | Average milliseconds per request, including queueing | The latency your application feels |
| `aqu-sz` | Average queue length | Staying high means requests are waiting |
| `%util` | Share of time at least one request was in flight | On SSDs and arrays that work in parallel, 100% does not mean full |

In `/proc/pressure/io`, the `some` line is the share of time at least one task was stalled on I/O, and `full` is when all non-idle tasks were stalled together. Tasks waiting on a disk usually sit in the `D` state (uninterruptible sleep), which raises the [load average](Linux-Performance-Analysis-USE-perf-and-Flame-Graphs.md) even while CPUs are idle.

## Common mistakes

### Removing a log to free space

Wrong:

```bash
rm /var/log/app/huge.log
```

The name disappears, the space stays allocated while the process holds the file open, and you can no longer find it by path.

Right:

```bash
: > /var/log/app/huge.log
```

For the long term, set up rotation that the application understands. With logrotate, either signal the application to reopen its log in `postrotate`, or use `copytruncate`, which copies the file and then truncates it. `copytruncate` can lose lines written between those two steps.

### Overwriting a file in place

Wrong, because a crash in the middle can leave an empty or half-written config:

```python
with open("config.json", "w") as f:
    f.write(new_config)
```

Better: write a temporary file, make it durable, rename it over the original, then make the rename durable.

```python
import os

def write_atomically(path: str, data: bytes) -> None:
    directory = os.path.dirname(os.path.abspath(path))
    tmp = f"{path}.tmp.{os.getpid()}"
    try:
        with open(tmp, "wb") as f:
            f.write(data)
            f.flush()                # Python buffer to kernel
            os.fsync(f.fileno())     # kernel to stable storage
        os.replace(tmp, path)        # atomic rename
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
    dir_fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(dir_fd)             # make the new name durable
    finally:
        os.close(dir_fd)
```

Readers see either the whole old file or the whole new one. Rename is only atomic within one filesystem, so keep the temporary file beside the target, not in `/tmp`. The new file has its own inode, so its owner and permissions come from how you created it, not from the old file. Set them before the rename if they matter.

### Confusing flush with fsync

`f.flush()` only moves data from your program's buffer into the kernel. It survives your process crashing, but not the machine losing power. `os.fsync()` is what asks for durability.

### Measuring a disk with dd and no sync

A plain `dd` write test mostly measures RAM. Add `oflag=direct`, `oflag=dsync` or `conv=fsync`, depending on what you want to measure, and prefer `fio` for real benchmarking.

## Hands-on lab

Goal: run out of inodes while space is free, hold space with a deleted file, and measure the cost of durability.

You need Docker. The lab uses a 64 MB file as a pretend disk. Loop mounting needs a privileged container, which has broad access to the Docker host or its virtual machine, so run it only on your own machine or a disposable VM, never on a shared or production host.

Setup:

```bash
docker run --rm -it --privileged ubuntu:24.04 bash
```

Then, inside the container:

```bash
apt-get update && apt-get install -y e2fsprogs lsof sysstat
truncate -s 64M /tmp/lab.img
mkfs.ext4 -q -N 128 /tmp/lab.img
mkdir -p /mnt/lab && mount -o loop /tmp/lab.img /mnt/lab
df -h /mnt/lab; df -i /mnt/lab
```

### Part 1: run out of inodes

```bash
for i in $(seq 1 200); do touch /mnt/lab/f$i || { echo "failed at $i"; break; }; done
df -h /mnt/lab; df -i /mnt/lab
rm -f /mnt/lab/f*
```

Expected: `touch` fails with `No space left on device` at around file 118, `df -h` shows about 1% used, and `df -i` shows 100%.

### Part 2: deleted but still open

```bash
dd if=/dev/zero of=/mnt/lab/big.log bs=1M count=40 status=none
sleep 600 < /mnt/lab/big.log &
rm /mnt/lab/big.log
df -h /mnt/lab; du -sh /mnt/lab
lsof -nP +L1
: > /proc/$!/fd/0
df -h /mnt/lab
kill $!
```

Expected: before the truncate, `df` shows about 41M used while `du` shows about 20K, and `lsof` lists `big.log (deleted)`. After the truncate the space is back, even though the process is still running.

### Part 3: the cost of durability

```bash
dd if=/dev/zero of=/mnt/lab/a bs=4k count=2000
dd if=/dev/zero of=/mnt/lab/b bs=4k count=2000 oflag=dsync
```

Expected: the second command is far slower, often by a factor of ten or more.

### Break it

With the filesystem still mounted:

```bash
mkdir /mnt/lab/data
dd if=/dev/zero of=/mnt/lab/data/hidden.bin bs=1M count=20 status=none
mount -t tmpfs tmpfs /mnt/lab/data
df -h /mnt/lab; du -xsh /mnt/lab
```

Your task: explain the gap between `df` and `du`, and find the hidden file without unmounting the tmpfs. The "hidden under a mount" part of this article has the technique.

### Cleanup

```bash
umount /mnt/lab/data
umount /mnt/lab
exit
```

The container is removed when you exit.

## A real incident: PostgreSQL and the retried fsync

This is a public case, reported by a PostgreSQL developer to the project's mailing list in March 2018 and widely known as "fsyncgate".

Symptom: a user found data corruption after a storage error.

What happened, according to that report: PostgreSQL wrote some blocks, which sat in the page cache as dirty pages. Writeback failed because of the storage error. At the next checkpoint (the point where PostgreSQL makes its data files durable), `fsync()` returned `EIO`, and PostgreSQL correctly treated the checkpoint as failed. Then it retried. The retry succeeded, because the first `fsync()` had already consumed the error. PostgreSQL completed the checkpoint although the blocks had never reached the disk. The filesystem in the report was XFS.

```mermaid
sequenceDiagram
    participant P as PostgreSQL
    participant K as Kernel
    participant D as Storage
    P->>K: write data blocks
    K->>D: background writeback
    D-->>K: I/O error
    P->>K: fsync at checkpoint
    K-->>P: EIO, checkpoint fails
    P->>K: fsync again
    K-->>P: success, error already reported
    Note over P,D: checkpoint completes but the data is not on disk
```

Recovery: the reporter repaired the system by forcing PostgreSQL to replay its write-ahead log from before the first wrongly successful checkpoint, which wrote the lost blocks again.

Fix: PostgreSQL now treats an `fsync()` failure as fatal (PANIC) and recovers from the write-ahead log, instead of retrying. The change was backpatched to the supported versions. MySQL's InnoDB and MongoDB's WiredTiger made similar changes.

The wider investigation found another gap. PostgreSQL's checkpointer is a separate process that often opens files after other processes have written them, and on Linux kernels of that time it could miss an error that happened before it opened the file.

Prevention and lessons:

- Treat a failed `fsync` as possibly lost data. Recover from a log or a replica, not by retrying.
- Test error paths by injecting I/O failures, because they are rarely exercised.
- Check what an API promises in its documentation instead of assuming it.

Sources: [the original report](https://www.postgresql.org/message-id/flat/CAMsr%2BYHh%2B5Oq4xziwwoEfhoTZgr07vdGG%2Bhu%3D1adXx59aTeaoQ%40mail.gmail.com), [PostgreSQL wiki: Fsync Errors](https://wiki.postgresql.org/wiki/Fsync_Errors), and [LWN: PostgreSQL's fsync() surprise](https://lwn.net/Articles/752063/).

## Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| `No space left on device` but `df -h` shows free space | Inodes used up, quota, or a different mount | `df -i`, `quota`, `findmnt -T <path>` |
| `df` far higher than `du` | Deleted files held open, or files under a mount | `lsof -nP +L1`, then a bind mount of the parent |
| Ordinary users fail but root can write | ext4 reserved blocks | `tune2fs -l <device>` |
| Writes are fast, then the application stalls | Dirty pages reached the throttling limit | `Dirty` and `Writeback` in `/proc/meminfo`, `/proc/pressure/io` |
| High load but low CPU use | Tasks in `D` state waiting on disk or NFS | `ps -eo state,pid,wchan:32,comm` and look for `D` |
| High `w_await` while the device looks idle enough | Cloud volume IOPS or throughput limit, or burst credit used up | Provider volume metrics, `iostat -x` |
| Config file empty after a crash | Overwritten in place without sync and rename | The write path in the code |
| Filesystem suddenly read-only | The filesystem hit an error and protected itself | `dmesg`, `journalctl -k`, then unmount and run the filesystem's repair tool |

A good first pass for any disk full page is `findmnt -T <path>`, `df -h`, `df -i`, then `du -xsh` against `lsof +L1`.

## At scale

### Trade-offs

| Choice | You gain | You pay |
|---|---|---|
| `fsync` on every transaction | No acknowledged data lost in a crash | Latency and lower throughput |
| Group commit | Far fewer flushes per transaction | A little extra latency while batching |
| Replication instead of local `fsync` | Speed, survives one machine failing | Loses data if all replicas fail together, such as a shared power cut |
| ext4 | Mature, simple, can be shrunk offline | Fixed inode count |
| XFS | Handles large files and parallel writes well, dynamic inodes | Cannot be shrunk in the usual way |
| Network or cloud volume | Survives the host, easy to resize | Network latency and provider limits |

### What to measure and alert on

- Space and inodes, both as percentages, and how quickly they are filling. "Full in four hours" is a better page than "85% used".
- I/O latency (`await` or the provider's equivalent) and I/O pressure, rather than `%util` alone.
- Provisioned IOPS, throughput and burst balance on cloud volumes.
- Filesystem and device errors in kernel logs, and any filesystem remounted read-only.

### Kubernetes

Container writable layers, logs and disk-backed `emptyDir` volumes use the node's ephemeral storage. A node low on space or inodes comes under disk pressure, and the kubelet starts evicting pods. Set `ephemeral-storage` requests and limits for pods that write a lot, cap `emptyDir` with `sizeLimit`, and send data that must survive to a persistent volume.

### Questions a staff engineer asks

- Which of our components promise durability, and has anyone tested that promise by cutting power or injecting I/O errors?
- What happens to the service when the disk is full: does it fail loudly, or silently drop writes?
- Can one tenant or one runaway log fill a disk that others share?
- How long does recovery take if a volume is lost?

## Interview questions

Answer each out loud before reading the outlines.

### Basic

1. What is an inode, and what does it not contain?
   - Follow-up: what is the difference between a hard link and a symbolic link?
2. You delete a file but no space is freed. Why?
   - Follow-up: how do you get the space back without a restart?

### Intermediate

3. A write fails with `ENOSPC` while `df -h` shows 60% free. List the causes and how you would tell them apart.
   - Follow-up: why is this less common on XFS?
4. What happens between `write()` returning and the data being on disk?
   - Follow-up: what does `fsync` on the file not cover?
5. How do you replace a config file so readers never see half of it, even after a crash?
   - Follow-up: why must the temporary file be on the same filesystem?

### Senior and staff

6. Why is retrying a failed `fsync` unsafe, and what should a database do?
   - Follow-up: how would you test that your service behaves correctly?
7. `iostat` shows 100% `%util`. Is the disk saturated?
   - Follow-up: latency is high but the device limits are not reached. What next?
8. You are designing a message queue. When do you acknowledge a producer?
   - Follow-up: the business wants both low latency and no data loss. What do you offer?

### Live troubleshooting

9. You are paged: a host's root filesystem is 100% full and the application is failing writes. `du -xsh /` accounts for only half of it. Talk through your first ten minutes, including what you will not do.

## Answer outlines

### 1. Inodes and links

An inode holds type, owner, permissions, size, timestamps, link count and block locations. It does not hold the name. A hard link is another directory entry for the same inode, limited to one filesystem. A symbolic link is a separate file containing a path, which can cross filesystems and can dangle.

### 2. Deleted file, no space

`unlink` removes a name. The blocks stay until the link count is 0 and nothing holds the file open. Find it with `lsof +L1`, then truncate through `/proc/<pid>/fd/<fd>` or make the process reopen its log. Mention that truncating destroys data.

### 3. ENOSPC with free space

Check you are on the right mount (`findmnt -T`), then inodes (`df -i`), quotas and reserved blocks. XFS allocates inodes dynamically, though it can still hit its configured maximum.

### 4. From write to disk

Data is copied into the page cache and marked dirty, flushed later by age or volume, then passes through the filesystem, block layer and device cache. `fsync` forces this for the file. It does not necessarily persist the directory entry, so sync the directory too.

### 5. Atomic replacement

Write a temporary file in the same directory, `fsync` it, rename it over the target, `fsync` the directory. Rename is atomic only within one filesystem. Mention ownership and permissions of the new file.

### 6. Failed fsync

The error can be reported once and the pages marked clean, so a later success proves nothing. Stop, and rebuild from a write-ahead log or replica. Test with fault injection, such as a device-mapper error target in a disposable VM.

### 7. Utilisation of 100%

`%util` measures time with at least one request in flight. Parallel devices can do much more at 100%. Look at `await`, queue length, IOPS and throughput against limits, and I/O pressure. If limits are not reached, check request size, sync-heavy write patterns, the network path for remote volumes, and kernel logs for retries and errors.

### 8. Acknowledging a producer

State the failure you want to survive. Options: acknowledge after a memory write (fastest, can lose data), after local `fsync` (survives power loss on that node), or after several replicas have it (survives losing a node). Offer group commit with quorum replication, and let producers choose per message class.

### 9. The full disk page

Declare impact and check `findmnt -T`, `df -h`, `df -i`. Compare `du -x` with `df`, then run `lsof +L1` and look under mounts. Mitigate with the least destructive step: truncate a confirmed log descriptor, remove regenerable caches, or grow the volume. Do not delete unknown files, do not reboot before capturing evidence, and do not remove database files or write-ahead logs by hand. Afterwards, fix rotation and alerting.

## Quick recall

- File name to inode: directory entry. Inode to data: block mapping.
- Space is freed when the link count is 0 and nobody has the file open.
- Full can mean blocks, inodes, quota or reserved blocks.
- `df` asks the filesystem. `du` walks the names.
- `write` reaches memory. `fsync` reaches storage. New names need a directory `fsync`.
- Safe replace: write temporary file, sync, rename, sync directory.
- Failed `fsync`: do not trust a retry.
- On parallel devices, judge by latency and limits, not `%util`.

Review these after 1, 3, 7, 21 and 60 days:

1. Why can `df` and `du` disagree? Give two reasons.
2. Which command shows inode usage?
3. What two conditions must hold before a file's blocks are freed?
4. What does `dirty_ratio` do to a writing process?
5. What is the difference between `flush()` and `fsync()`?
6. Why sync the directory after a rename?
7. What does `+L1` mean in `lsof`?
8. Why is `D` state relevant to load average?

## Wrapping up and further reading

Most filesystem incidents come down to knowing what is actually being counted. Space is blocks, files are inodes, names are directory entries, and data you have written is in memory until writeback or `fsync` says otherwise. If you can draw the path from `write()` to the device and point to where each failure appears, you can handle both the 3 a.m. disk full page and the follow-up questions in an interview.

Further reading:

- [fsync(2) manual page](https://man7.org/linux/man-pages/man2/fsync.2.html)
- [rename(2) manual page](https://man7.org/linux/man-pages/man2/rename.2.html)
- [Linux kernel documentation: /proc/sys/vm settings](https://docs.kernel.org/admin-guide/sysctl/vm.html)
- [Linux kernel documentation: Overview of the Virtual File System](https://docs.kernel.org/filesystems/vfs.html)
- [Linux kernel documentation: Pressure Stall Information](https://docs.kernel.org/accounting/psi.html)
- [PostgreSQL wiki: Fsync Errors](https://wiki.postgresql.org/wiki/Fsync_Errors)
