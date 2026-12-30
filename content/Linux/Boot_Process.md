---
title: "How Linux boots, and how to tell where it stopped"
date: 2026-12-29
---

# How Linux boots, and how to tell where it stopped

You reboot a server and it doesn't come back. Or an autoscaler launches a new node, the cloud provider says the machine exists, and Kubernetes never sees it. In both cases the useful question is the same: how far did the boot get?

The short answer is that Linux boots in stages, each one loading the next. If you can tell which stage printed the last message, you have cut the list of suspects down a lot.

## The pieces involved

```mermaid
flowchart LR
    FW["Firmware<br/>UEFI or BIOS"] --> BL["Bootloader<br/>often GRUB"]
    BL --> K["Kernel"]
    BL -. "loads into memory" .-> IR["initramfs"]
    K --> IR
    IR --> ROOT["Real root filesystem"]
    ROOT --> P1["PID 1<br/>usually systemd"]
    P1 --> SVC["Mounts and services"]
```

## The boot chain, step by step

1. Firmware (UEFI or legacy BIOS) initialises the hardware and finds something to boot.
2. The bootloader loads the kernel and the initramfs into memory, and passes the kernel its command line.
3. The kernel sets up memory, the CPUs and its built-in drivers.
4. The initramfs, a small temporary filesystem in RAM, supplies the drivers and tools needed to find and mount the real root filesystem.
5. PID 1 takes over on the real root, then mounts filesystems and starts services.

You can see most of this on a running machine:

```bash
[ -d /sys/firmware/efi ] && echo UEFI || echo "Legacy BIOS"
cat /proc/cmdline        # what the bootloader told the kernel
ps -p 1 -o comm=         # who is PID 1
systemd-analyze          # time spent in each boot stage
```

## The handoff to the real root

The initramfs is a compressed archive that the kernel unpacks into RAM.

```mermaid
sequenceDiagram
    participant B as Bootloader
    participant K as Kernel
    participant I as /init in initramfs
    participant R as Real root
    B->>K: kernel, initramfs, command line
    K->>K: unpack initramfs into RAM
    K->>I: run /init as PID 1
    I->>I: load storage drivers, set up RAID, LVM or encryption
    I->>R: find the device named by root= and mount it
    I->>R: switch root and exec the real PID 1
```

The process keeps PID 1. Only the program changes.

This design means the kernel doesn't have to build in every storage driver and setup tool. A distribution can ship one generic kernel and generate an initramfs suited to each machine.

When you name the root disk, avoid device names, which can change between boots:

```bash
# Fragile
root=/dev/sdb2

# Stable: identifies the filesystem itself
root=UUID=<root-filesystem-uuid>
```

`root=UUID=` is resolved by tools in the initramfs. A kernel booting without one understands `PARTUUID=`, but not a filesystem UUID.

To compare what was asked for with what was mounted:

```bash
cat /proc/cmdline                        # find root=
findmnt -no SOURCE,UUID /                # what is really mounted at /

# List some drivers inside the initramfs
sudo lsinitramfs /boot/initrd.img-$(uname -r) | grep -E '\.ko' | head -20   # Debian, Ubuntu
sudo lsinitrd | head -40                 # RHEL, Fedora, Amazon Linux
```

`root=` and `findmnt` should point to the same filesystem, even if they name it differently.

## Keep an optional disk from blocking boot

A missing disk listed in `/etc/fstab` can drop the machine into emergency mode.

```bash
# Wrong for an optional disk
UUID=<data-uuid>  /data  ext4  defaults  0 2

# Right: wait briefly, then carry on booting
UUID=<data-uuid>  /data  ext4  defaults,nofail,x-systemd.device-timeout=10s  0 2
```

Use `nofail` only for disks the machine can live without. If a service needs `/data`, add `RequiresMountsFor=/data` to its unit, or it may start and write to the root disk instead.

## PID 1 and systemd

PID 1 is the first userspace process. systemd reads a set of units (services, mounts, timers), works out their dependencies and starts independent ones in parallel. PID 1 also adopts orphaned processes, unless a closer "subreaper" takes them, and reaps them when they exit.

A target is a named group of units. `multi-user.target` is the usual one for a server.

The idea that catches people out is that dependency and ordering are separate settings.

| Setting | Meaning |
|---|---|
| `Wants=B` | Start B too, and carry on if it fails |
| `Requires=B` | Start B too, as a hard dependency |
| `After=B` | If both are starting, start this one after B |

```ini
# Wrong: the API may start alongside the database, and nothing restarts it
[Unit]
Requires=postgresql.service

[Service]
ExecStart=/usr/local/bin/orders-api
```

```ini
# Right
[Unit]
Requires=postgresql.service
After=postgresql.service

[Service]
ExecStart=/usr/local/bin/orders-api
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
```

"Started" doesn't always mean "ready". `Type=notify` lets a service that supports it say when it is ready, and your application should still retry its database connection.

When a unit fails:

```bash
systemctl --failed
systemctl status orders-api
journalctl -u orders-api -b               # logs from this boot
systemctl list-dependencies orders-api
systemd-analyze verify ./orders-api.service
systemd-analyze critical-chain            # what slowed userspace boot
```

In production, watch for restart loops that hit systemd's start limit, and for services that start before the network or a mount is ready.

## A real incident: the node that never joined

An engineer needed a new kind of worker node for a test workload: an ARM64 (Graviton) instance running Bottlerocket. The existing x86 (amd64) nodes were healthy. After the autoscaler was configured to launch the new type:

- The test pod stayed `Pending`.
- The NodeClaim (the autoscaler's request for a node) reported that the instance had launched.
- Its `Ready` status stayed `Unknown`, and no node was associated with it.

AWS had created a machine, but Kubernetes never got a usable node from it. `kubectl logs` and `kubectl debug` are no help for a node that never registered, so the evidence came from the NodeClaim status and the instance's boot console:

```bash
kubectl describe nodeclaim <nodeclaim-name>
aws ec2 get-console-output --instance-id <instance-id> --latest --output text
```

The console showed this:

```
exec ./setup-raid.sh: exec format error
[FAILED] Failed to start bootstrap container setup-raid.
[DEPEND] Dependency failed for Bottlerocket final configuration complete.
```

So the kernel and systemd were running, and the failure was in a boot-time service. The bootstrap container images weren't published for ARM64. `exec format error` here means the kernel was asked to run a program it couldn't execute on that CPU. Because `setup-raid` was marked essential, its failure stopped the node from finishing its boot.

The fix was to build multi-architecture images and roll the new versions into the node configuration.

Closing the ticket wasn't the end. About twelve days later, a cluster still failed because it hadn't received the update. And once nodes did boot, some DaemonSets still lacked working ARM images.

Three things worth doing as a result:

- Check in CI that every boot-time and DaemonSet image exists for each architecture you run.
- Alert on nodes that launch but never register.
- Verify a fix in each cluster before calling it done.

## Try it yourself

Use a disposable Linux VM that runs systemd. Don't do this on a server you care about.

### 1. See that Requires= does not order anything

Create a slow "database" and an "API" that requires it:

```bash
sudo tee /etc/systemd/system/demo-db.service >/dev/null <<'EOF'
[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/bin/sh -c 'sleep 5; echo db ready'
EOF

sudo tee /etc/systemd/system/demo-api.service >/dev/null <<'EOF'
[Unit]
Requires=demo-db.service

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/bin/echo api started
EOF

sudo systemctl daemon-reload
sudo systemctl start demo-api
sleep 6
journalctl -u demo-db -u demo-api -b -o short-precise
```

You should see `api started` about five seconds before `db ready`.

Now add the ordering and run it again:

```bash
sudo systemctl stop demo-api demo-db
sudo sed -i '/^Requires=/a After=demo-db.service' /etc/systemd/system/demo-api.service
sudo systemctl daemon-reload
sudo systemctl start demo-api
journalctl -u demo-db -u demo-api -b -o short-precise
```

In the newest entries, `db ready` now comes before `api started`.

Clean up:

```bash
sudo systemctl stop demo-api demo-db
sudo rm /etc/systemd/system/demo-api.service /etc/systemd/system/demo-db.service
sudo systemctl daemon-reload
```

### 2. Reproduce the architecture mismatch

On a sandbox machine with Docker:

```bash
uname -m
docker buildx imagetools inspect alpine:latest            # which platforms exist?
docker run --rm --platform linux/arm64 alpine uname -m    # on an ARM machine, use linux/amd64
```

The last command either fails with `exec format error` or, if emulation is set up, prints the other architecture.

## Troubleshooting

```mermaid
flowchart TD
    A["Machine did not come up"] --> B{"Any kernel messages?"}
    B -- No --> C["Check firmware boot order and bootloader"]
    B -- Yes --> D{"Did systemd start?"}
    D -- No --> E["Check initramfs, root= and storage drivers"]
    D -- Yes --> F["Check failed units and fstab"]
```

No messages on your screen can also mean the console is pointed somewhere else, so check the `console=` setting before you conclude the kernel never ran.

| Error or symptom | Likely cause | What to check |
|---|---|---|
| `VFS: Unable to mount root fs` | Initramfs missing or not loaded, or wrong `root=` | Bootloader entry, files in `/boot`, `root=` |
| Stuck in an initramfs or dracut shell | Root device not found | `root=` UUID, storage drivers, RAID or LVM |
| Emergency mode | A required mount or filesystem check failed | `journalctl -xb`, `/etc/fstab` |
| Service works by hand but fails at boot | Different user, environment or working directory, or a dependency not ready | `journalctl -u <unit> -b`, `After=`, `Environment=` |
| `exec format error` | Binary or image built for another CPU architecture, or a script with a bad first line | `uname -m`, image platforms, the shebang |
| Node launched but never registered | Boot or bootstrap failure | NodeClaim status, instance console output |

## Check your understanding

1. Server A panics with `VFS: Unable to mount root fs`. Server B stops in emergency mode. Which got further, and what would you check first?
2. After a kernel update, a server can't find its root disk, but the previous kernel boots fine. How would you confirm the cause?
3. Why doesn't `Requires=` alone guarantee start order?
4. What is the difference between `network.target` and `network-online.target`?

Answers:

1. Server B got further. A stopped while the kernel was trying to mount root, so check the initramfs and `root=`. B has systemd running from the real root, so check `journalctl -xb` and `/etc/fstab`.
2. Suspect the new initramfs, either missing or lacking a storage driver. From the old kernel, check that the file exists in `/boot`, list its contents with `lsinitramfs` or `lsinitrd` against the new version, and compare the two bootloader entries.
3. It only says the other unit must be started too. Ordering comes from `After=` or `Before=`.
4. `network.target` says little about whether the network is usable. `network-online.target` waits until the network manager reports it is configured. To use it, set both `Wants=` and `After=network-online.target`.

## Closing

The next time a machine doesn't come back, find the last stage that said something and start there. It is a much smaller problem than "the server is down".