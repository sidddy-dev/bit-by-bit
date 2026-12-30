---
title: "Container storage: layers, volumes and full disks"
date: 2026-12-29
tags: containers, storage, docker, volumes, interview
---

Your container restarts and the uploaded files are gone. A week later a node runs out of disk, although your application writes "almost nothing". Where does a container's data actually go?

The short answer is that everything a container writes lands in a temporary writable layer unless you mount something there. Volumes and bind mounts live outside that layer. Images, stopped containers, logs and build cache all take disk on the host.

## Why it matters

Stateful workloads, disk pressure evictions and "no space left on device" are common operational problems. Interviewers ask where data lives, what survives a restart and how you would free space safely.

This builds on [images and layers](Container-Images-and-Layers.md) and [filesystems and inodes](../../Linux/Filesystems-Inodes-and-the-Page-Cache.md).

## The pieces involved

```mermaid
flowchart TD
    C["Container view of /"] --> W["Writable layer: removed with the container"]
    C --> L["Image layers: read-only"]
    C -.->|mounted at a path| V["Volume: managed by Docker"]
    C -.->|mounted at a path| B["Bind mount: a host path"]
    C -.->|mounted at a path| T["tmpfs: in memory"]
```

| Storage | Where | Survives container removal | Use for |
|---|---|---|---|
| Writable layer | Host, managed by the storage driver | No | Disposable scratch data |
| Volume | Host, managed by Docker, or a driver | Yes | Databases and application data |
| Bind mount | Any host path you choose | Yes, it is the host's | Source code in development, specific host files |
| tmpfs | Host memory | No | Secrets and temporary files |

A container that stops and starts again keeps its writable layer. Removing it loses the layer. Orchestrators replace containers routinely, so treat the layer as temporary.

## The writable layer

With overlayfs, writing a file from the image first copies the whole file up. Heavy or random writes are better on a volume, which bypasses the layering.

`docker diff` lists what a container changed, and `docker ps -s` shows the size of its writable layer.

## Volumes

```bash
docker volume create appdata
docker run -v appdata:/var/lib/app myimage
```

- Docker manages the location. Do not edit it by hand.
- When an **empty** named volume is mounted over a directory that has files in the image, Docker copies those files into the volume first. A non-empty volume is used as it is, so a new image does not update it.
- Removing a container does not remove its named volume. Unused volumes accumulate.
- Volume drivers can put data on network storage.

## Bind mounts

```bash
docker run -v /srv/config:/etc/app:ro myimage
```

- The mount **hides** whatever the image had at that path. Nothing is copied.
- File ownership is by numeric user ID, so a non-root container may get "permission denied". Docker Desktop translates ownership, so behaviour differs from Linux servers.
- It gives the container access to the host. Use `:ro` where possible, and never mount the host root or the Docker socket casually.

## Read-only containers

```bash
docker run --read-only --tmpfs /tmp:size=64m myimage
```

The program can write only where you allow. This limits damage and shows exactly what it needs to write. A tmpfs has a size limit and counts against memory.

## Kubernetes

| Kubernetes | Similar to | Lifetime |
|---|---|---|
| Container filesystem | Writable layer | Container |
| `emptyDir` | A scratch volume | Pod |
| `hostPath` | Bind mount | Node; avoid for applications |
| PersistentVolumeClaim | Named volume on network or cloud storage | Independent of the pod |

`ephemeral-storage` requests and limits cover the writable layer, logs and `emptyDir`. A node under disk pressure evicts pods.

## Where the disk goes

| User | How to see it | How to control it |
|---|---|---|
| Images | `docker system df`, `docker images` | Remove unused, garbage collection |
| Stopped containers | `docker ps -a -s` | `--rm`, scheduled cleanup |
| Container logs | Log files on the host | Rotation |
| Volumes | `docker system df -v` | Delete deliberately |
| Build cache | `docker builder du` | `docker builder prune` with limits |

### Logs

Docker's default `json-file` driver does not rotate unless configured. A chatty container can fill the disk.

```bash
docker run --log-opt max-size=10m --log-opt max-file=3 myimage
```

Set the default in the daemon configuration, or use the `local` driver, which rotates by default. Kubernetes rotates container logs through kubelet settings.

### Cleaning up safely

`docker system prune` removes stopped containers, unused networks, dangling images and build cache. Adding `--volumes` or `-a` removes more, including data you may want. Look first with `docker system df -v`, and never run it blindly on a server.

### Two kinds of full

`No space left on device` can mean no blocks **or** no inodes. Check `df -h` and `df -i`. A deleted log still held open by a process also keeps its space.

## Common mistakes

### Keeping data in the container

It disappears on replacement.

### Expecting a new image to update a volume

The volume's old content wins.

### Unlimited logs

The disk fills slowly, then everything fails at once.

### Deleting files under Docker's directory

The daemon's records no longer match. Use its commands.

### Pruning volumes to free space

That is often the only copy of the data.

## Hands-on lab

Goal: see what survives, what a mount hides and how logs grow.

You need Docker. Step 4 uses a privileged container to read a log file's size, so use your own machine.

```bash
LAB=$(mktemp -d)
cd "$LAB"
```

### Step 1: what survives

```bash
docker run --name st1 ubuntu:24.04 bash -c 'echo saved > /data.txt'
docker rm st1
docker run --rm ubuntu:24.04 cat /data.txt
docker volume create labdata
docker run --rm -v labdata:/data ubuntu:24.04 bash -c 'echo saved > /data/x'
docker run --rm -v labdata:/data ubuntu:24.04 cat /data/x
```

Expected: the first file is gone; the one in the volume is still there.

### Step 2: filling and hiding

```bash
docker volume create labetc
docker run --rm -v labetc:/etc ubuntu:24.04 true
docker run --rm -v labetc:/v ubuntu:24.04 bash -c 'ls /v | wc -l'
mkdir bind && echo from-host > bind/note
docker run --rm -v "$LAB/bind:/etc/apt:ro" ubuntu:24.04 ls /etc/apt
```

Expected: the empty volume received the image's `/etc` files. The bind mount shows only `note`, hiding the image's `/etc/apt`.

### Step 3: read-only with a small tmpfs

```bash
docker run --rm --read-only --tmpfs /tmp:size=1m ubuntu:24.04 bash -c \
  'echo a > /etc/x; echo a > /tmp/x && echo tmp-ok; dd if=/dev/zero of=/tmp/big bs=1M count=2' || true
```

Expected: writing `/etc` fails as read-only, `/tmp` works and the large write stops with "No space left on device".

### Step 4: growth

```bash
CHATTY='i=0; while [ $i -lt 20000 ]; do echo "log line $i aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"; i=$((i+1)); done'
docker run -d --name st2 ubuntu:24.04 bash -c "dd if=/dev/zero of=/big bs=1M count=50; $CHATTY; sleep 60"
sleep 3
docker ps -s --filter name=st2 --format '{{.Names}} {{.Size}}'
docker diff st2
LOG=$(docker inspect st2 --format '{{.LogPath}}')
docker run --rm --privileged --pid=host ubuntu:24.04 stat -c 'log bytes: %s' "/proc/1/root$LOG"

docker run -d --name st3 --log-opt max-size=100k --log-opt max-file=2 ubuntu:24.04 bash -c "$CHATTY; sleep 30"
sleep 3
docker logs st3 | wc -l
```

Expected: `st2` reports about 52 MB written and a log of about 2.5 MB. `st3` keeps only a few hundred of its 20,000 lines.

### Break it

- Run two containers that append to the same file in one volume. What can go wrong?
- Mount an old volume under a "new version" of a file in the image and see which wins.
- Run a container as a non-root user with a bind mount owned by another user.

### Clean up

```bash
docker rm -f st2 st3
docker volume rm labdata labetc
cd /
rm -rf "$LAB"
```

## A lab scenario: the node that filled with logs

This is hypothetical. A service starts logging an error on every request after a dependency fails. Logs are not rotated. Within hours the node's disk is full, unrelated containers fail to start and the database on the same disk stops accepting writes.

The repair is to stop the noisy source, truncate the log with the runtime's tools in mind, add rotation and then fix the alerting. Prevention is rotation by default, a separate disk for container storage and data, alerts on disk growth rate and rate limiting of repeated log messages.

## Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| Data vanished after deployment | Written to the writable layer | Mounts in the definition |
| Permission denied on a mount | User ID mismatch or security module | Ownership and `ls -ln`, SELinux labels |
| New defaults not appearing | Old volume content | The volume |
| No space left | Images, logs, volumes, inodes or deleted open files | `df -h`, `df -i`, `docker system df`, `lsof` |
| Pod evicted for ephemeral storage | Logs or `emptyDir` growth | Pod events and usage |
| Slow database in a container | Data on the writable layer or slow volume | Mount and storage class |

## At scale

- Keep state out of containers, or use an operator or managed service that handles replication and backup.
- Back up volumes and test restores.
- Set ephemeral storage limits.
- Configure log rotation and image garbage collection on every node.
- Alert on space and inodes with a prediction of time to full.

## Interview questions

Answer each aloud before reading the outlines.

### Core

1. What happens to files written in a container?
2. Volume or bind mount?
3. What is `emptyDir`?

### Deeper

4. Why is writing to the image layers slow?
5. A node's disk is full. What uses it?
6. Why did a volume not pick up new files from the image?

### Senior and staff

7. Would you run a database in containers?
8. How would you prevent disk exhaustion across a fleet?

### Live

9. "`df` shows the disk full but `du` cannot find the files."

## Answer outlines

### 1. Writes

They go to the writable layer and are lost when the container is removed.

### 2. Volume or bind

Volumes are managed and portable; bind mounts expose a chosen host path.

### 3. emptyDir

Scratch space that lives as long as the pod and is shared by its containers.

### 4. Slow writes

Copy up copies whole files, and the layered filesystem adds overhead.

### 5. Full disk

Images, containers, logs, volumes, build cache and inodes. Measure each before deleting.

### 6. Stale volume

Content is copied only into an empty volume. Migrate data explicitly.

### 7. Database

Possible with stable identity, fast persistent volumes, replication, backups, anti-affinity and operational skill. A managed service may be better.

### 8. Fleet

Rotation, garbage collection, limits, separate disks, alerts on trend and automated, safe cleanup.

### 9. Missing space

A deleted file is still open. Find it with `lsof +L1` and restart or signal the process. Also check files hidden under a mount point.

## Quick recall

- The writable layer is temporary.
- Volumes for data.
- Bind mounts hide image content.
- Empty volumes are filled once.
- Rotate logs.
- Check inodes too.
- Look before pruning.

Review these after 1, 3, 7, 21 and 60 days:

1. What survives `docker stop` and `docker rm`?
2. When is image content copied into a volume?
3. What does `--read-only` change?
4. Name five users of disk on a node.
5. What does `lsof +L1` find?

## Wrapping up and further reading

For every path a program writes, decide whether the data should outlive the container and how large it may grow. Run the lab, then look at `docker system df` on your machine.

Further reading:

- [Docker: storage](https://docs.docker.com/engine/storage/)
- [Docker: volumes](https://docs.docker.com/engine/storage/volumes/)
- [Docker: configure logging drivers](https://docs.docker.com/engine/logging/configure/)
- [Docker: prune unused objects](https://docs.docker.com/engine/manage-resources/pruning/)
- [Kubernetes: ephemeral storage](https://kubernetes.io/docs/concepts/storage/ephemeral-storage/)
