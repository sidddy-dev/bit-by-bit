---
title: "Linux permissions: why you get Permission denied, from users and modes to sudo and capabilities"
date: 2026-12-29
tags: linux, permissions, security, sudo, capabilities, interview
---

Your application worked yesterday. After a deploy it logs `Permission denied` on a file that `ls -l` shows as readable by everyone. Or you add yourself to the `docker` group and nothing changes. Or a service cannot listen on port 80 unless it runs as root. Why?

The short answer is that Linux does not check permissions against you. It checks them against a running process, which carries a user ID, a list of group IDs and sometimes extra privileges called capabilities. To open a file, that process must be allowed through every directory in the path and then by the file itself. Most surprises come from forgetting one of those facts.

## Why it matters

In production, permissions decide what a compromised service can reach, whether a deploy can read its own config, whether a container can write to its volume and who can become root. In interviews, they appear as troubleshooting tasks ("this user cannot read this file"), security questions ("what is setuid and why is it risky?") and design follow-ups about least privilege, which means giving each program only the access it needs.

It builds on [processes and threads](Process_And_Threads.md), because every check is made for a process, and on [filesystems and inodes](Filesystems-Inodes-and-the-Page-Cache.md), because owner and mode are stored in the inode.

## The pieces involved

```mermaid
flowchart LR
    DB["Account files: passwd, group, shadow"] -->|"read at login"| P["Process credentials: UIDs, GIDs, groups, capabilities"]
    P -->|"open, exec, bind, kill"| K["Kernel permission checks"]
    I["Inode: owner, group, mode, ACL"] --> K
    M["Mount options: ro, nosuid, noexec"] --> K
    L["Security modules: SELinux, AppArmor"] --> K
    K -->|allowed| OK["Operation runs"]
    K -->|refused| E["EACCES or EPERM"]
```

The account files describe who exists. When you log in, a program reads them once and gives your shell its credentials. Every program you start inherits a copy. From then on the kernel looks at those numbers, not at the files.

On the other side is the thing you want to touch. A file's inode stores its owner, group, mode and optionally an access control list (ACL). The filesystem may be mounted with restrictions, and a Linux Security Module may apply its own policy. All of them must agree before the operation runs.

Think of an office building. Your badge (process credentials) is printed when you arrive. Each door (directory) checks it. Changing the staff list at reception does not reprint a badge you are already wearing.

## Users, groups and process identity

To the kernel, a user is a number (UID) and a group is a number (GID). Names exist for humans. Run `id` to see what you are:

```console
$ id alice
uid=1001(alice) gid=1001(alice) groups=1001(alice),1003(app)
```

`gid` is the primary group, which new files normally get. The others in `groups` are supplementary groups. UID 0 is root.

Local accounts live in three files:

- `/etc/passwd` holds name, UID, primary GID, home directory and login shell. It is world-readable.
- `/etc/shadow` holds password hashes and is readable only by privileged users.
- `/etc/group` holds groups and their members.

In larger companies, accounts often come from a directory service such as LDAP. `getent passwd alice` asks every configured source, so prefer it to reading the file.

### The identities a process carries

| Identity | What it is for |
|---|---|
| Real UID | Who started the process |
| Effective UID | Used for most permission checks |
| Saved UID | Lets a program drop privilege temporarily and take it back |
| Filesystem UID | Linux-specific, used for file access, normally equal to the effective UID |

Group IDs follow the same pattern, plus the supplementary group list. For most programs the real and effective IDs are the same. They differ for setuid programs, covered below. You can see all of them in `/proc/<pid>/status`, on the `Uid`, `Gid` and `Groups` lines.

### Group changes do not reach running processes

This is real output from a test container. A process printed its groups, `alice` was added to a new group while it slept, and it printed them again. The third line is from a new session.

```console
alice app
alice app
alice app late
```

The running process kept its old list. After `usermod -aG`, log in again, or restart the service. `newgrp` gives you a new shell with the group, but does nothing for processes that are already running.

### Numbers travel, names do not

A file stores the number, not the name. On an NFS share or a container volume, UID 1001 on one machine may be a different person, or nobody, on another. This is behind many container volume errors: the image runs as one UID and the files on the volume belong to another.

## Modes and how the kernel decides

```console
$ ls -ld /srv/lab/private
drwxr-x--- 2 alice app 4096 Dec 29 09:51 /srv/lab/private
```

The first character is the type (`d` for directory). Then come three groups of three: owner (`rwx`), group (`r-x`) and others (`---`). This directory belongs to user `alice` and group `app`.

In numbers, read is 4, write is 2 and execute is 1. So `rwx` is 7, `r-x` is 5, and this mode is `750`.

The same letters mean different things on files and directories:

| Bit | On a file | On a directory |
|---|---|---|
| `r` | Read the contents | List the names |
| `w` | Change the contents | Create, delete and rename entries (needs `x` too) |
| `x` | Run it as a program | Enter it and reach things inside |

### Only one class applies

The kernel picks one set of bits and stops. It does not add them up.

```mermaid
flowchart TD
    S["Process asks to open a path"] --> D{"Search permission on every parent directory?"}
    D -->|No| X["Denied"]
    D -->|Yes| O{"Process UID is the file owner?"}
    O -->|Yes| OB["Use owner bits only"]
    O -->|No| G{"A process group matches the file group?"}
    G -->|Yes| GB["Use group bits only"]
    G -->|No| OT["Use other bits"]
```

The diagram shows plain mode bits. ACLs add entries to the middle steps, and a privileged process can override the result.

In a test run, a file owned by `alice` was given mode `044`. Alice, the owner, was refused. Bob, a stranger, could read it. The owner can still fix this with `chmod`, because changing the mode depends on owning the file, not on the bits.

### The whole path matters

In the lab, `report.txt` had mode `644`, readable by everyone, but Bob got `Permission denied`. `namei -l` shows each step:

```console
$ namei -l /srv/lab/private/report.txt
f: /srv/lab/private/report.txt
drwxr-xr-x root  root /
drwxr-xr-x root  root srv
drwxr-xr-x root  root lab
drwxr-x--- alice app  private
-rw-r--r-- alice app  report.txt
```

`private` gives nothing to others, so Bob never reaches the file.

### Deleting depends on the directory

Removing a file changes the directory, not the file. In a test run, Bob deleted a read-only file belonging to root because it sat in a directory Bob owned. `rm` asks for confirmation on a write-protected file, but that is politeness from the tool, not a kernel rule, and `-f` skips it.

## Special bits, umask and ACLs

### Setuid, setgid and sticky

A fourth octal digit holds three special bits.

| Bit | Number | Effect | How it looks |
|---|---|---|---|
| setuid | 4000 | A program runs with the file owner's effective UID | `s` in the owner execute place |
| setgid | 2000 | A program runs with the file's group. On a directory, new files inherit its group | `s` in the group execute place |
| sticky | 1000 | In a directory, only the file's owner, the directory's owner or root can delete or rename it | `t` at the end |

`passwd` is the classic setuid program. You must be able to change your password, but must not be able to edit `/etc/shadow` directly:

```console
$ ls -l /usr/bin/passwd
-rwsr-xr-x 1 root root 72056 May 30  2024 /usr/bin/passwd
```

It runs as root, so the program itself must check carefully what you are allowed to do. A bug in a setuid root program can hand root to any local user. Linux ignores setuid on scripts, and ignores it everywhere on filesystems mounted `nosuid`.

`/tmp` shows the sticky bit (`drwxrwxrwt`): everyone can create files there, but you cannot delete someone else's.

A shared team directory uses setgid:

```bash
chgrp app /srv/lab/shared
chmod 2770 /srv/lab/shared
```

### Umask

The umask is a per-process mask of permissions to remove from new files. Programs usually ask for `666` for files and `777` for directories, and the umask takes bits away.

In the lab, the same user created two files in the setgid directory:

```console
-rw-r--r-- 1 alice app 0 Dec 29 09:51 a
-rw-r----- 1 alice app 0 Dec 29 09:51 b
```

`a` was created with umask `022` and `b` with `027`. Both got group `app` from the directory. Notice that neither is group-writable: setgid sets the group, not the write bit. For a directory the team edits together, use umask `002` or a default ACL.

A service does not read your shell profile. Set its umask with `UMask=` in the systemd unit.

### Access control lists

Mode bits allow one owner and one group. An ACL adds named users and groups.

```console
$ setfacl -m u:bob:rx /srv/lab/private
$ ls -ld /srv/lab/private
drwxr-x---+ 2 alice app 4096 Dec 29 09:51 /srv/lab/private
$ getfacl -p /srv/lab/private
# file: /srv/lab/private
# owner: alice
# group: app
user::rwx
user:bob:r-x
group::r-x
mask::r-x
other::---
```

The `+` in `ls` tells you an ACL exists. Bob could now read the report.

The mask is the upper limit for named users and all groups. When a file has an ACL, the group bits shown by `ls` are the mask, so `chmod` on the group bits changes it. In the lab, after `chmod g-x`:

```console
user:bob:r-x	#effective:r--
group::r-x	#effective:r--
mask::r--
```

Bob was refused again, although his entry still says `r-x`. Read the `effective` comments.

A default ACL (`setfacl -d`) on a directory is copied to new files and subdirectories. It also takes the place of the umask for them.

## Root, sudo and capabilities

### sudo

`su` switches to another user and needs that user's password. `sudo` runs a command as another user, usually root, according to rules in `/etc/sudoers` and `/etc/sudoers.d/`, and it logs what was run.

```text
bob ALL=(root) NOPASSWD: /usr/bin/id
```

Read it as: user `bob`, on any host, may run `/usr/bin/id` as `root` without a password. In a test container with that rule, `sudo /usr/bin/id` printed `uid=0(root)`, while `sudo /usr/bin/cat /etc/shadow` was refused. `sudo -l` shows what you are allowed to run.

Always edit these files with `visudo`, which checks the syntax first. A broken sudoers file can lock everyone out of `sudo`.

Be careful what you allow. Editors, pagers, `find`, `tar` and interpreters can all start other commands, so allowing them as root is close to allowing everything. The same applies to a script the user can edit, and to broad wildcards in arguments.

### Capabilities

Traditionally, a process was either root and could do almost anything, or it was not. Capabilities split root's power into separate pieces.

| Capability | Allows |
|---|---|
| `CAP_NET_BIND_SERVICE` | Listen on privileged ports, by default those below 1024 |
| `CAP_NET_ADMIN` | Change interfaces, routes and firewall rules |
| `CAP_DAC_OVERRIDE` | Skip file permission checks (executing still needs at least one `x` bit) |
| `CAP_CHOWN` | Change file ownership |
| `CAP_SYS_PTRACE` | Inspect and control other processes |
| `CAP_SYS_ADMIN` | A very wide set, including mounting. Treat it as nearly root |

A binary can be given a capability, so that whoever runs it gets that one power. From the lab, with the privileged port boundary at 1024:

```console
$ su bob -c '/srv/lab/py /srv/lab/bind.py'
PermissionError: [Errno 13] Permission denied
$ setcap cap_net_bind_service=+ep /srv/lab/py
$ getcap /srv/lab/py
/srv/lab/py cap_net_bind_service=ep
$ su bob -c '/srv/lab/py /srv/lab/bind.py'
bound
```

The lab uses a copy of Python only to show the effect. Never give capabilities to a general-purpose interpreter on a real system, because every script it runs gets them.

### How a process holds capabilities

Each thread has several sets. The ones you will meet:

| Set | Meaning |
|---|---|
| Effective | What the kernel checks right now |
| Permitted | What the thread may switch on |
| Inheritable and ambient | What can carry over to a new program. Ambient is how a non-root process keeps a capability across `exec` |
| Bounding | The ceiling on what can ever be gained through `exec` |

You can read them in `/proc/<pid>/status`, and `capsh --decode=<hex>` turns the hex into names. In a test container, root had `CapEff: 00000000a80425fb`, a limited set rather than everything, while `bob` had all zeros. Root inside a container is not the same as root on a host.

A process can set the `no_new_privs` flag, after which `exec` can no longer grant privileges through setuid bits or file capabilities.

### Other gates after the mode bits

Correct modes are not always enough:

- SELinux and AppArmor apply mandatory policy. Look in `dmesg` or the audit log for denials.
- A read-only mount gives `Read-only file system`, whatever the mode says.
- A `noexec` mount stops programs on it from being executed directly.
- The immutable attribute (`chattr +i`) stops even root from changing a file until the attribute is removed. Check with `lsattr`.

Read the error message closely. `EACCES` prints as `Permission denied` and usually means a permission check on a path failed. `EPERM` prints as `Operation not permitted` and usually means the operation needs ownership or a capability you lack.

## Common mistakes

### chmod 777

Wrong:

```bash
chmod -R 777 /var/www/app
```

Now any local user or compromised service can change your code. Right: give ownership or a group to the one account that needs write access, and keep the rest read-only.

```bash
chown -R root:app /var/www/app
chmod -R u=rwX,g=rX,o= /var/www/app
```

The capital `X` adds execute only to directories and to files that already have an execute bit, so your data files do not become executable.

### Redirecting with sudo

Wrong, because your own shell opens the file before `sudo` starts:

```bash
sudo echo "net.ipv4.ip_forward=1" > /etc/sysctl.d/99-forward.conf
```

Right:

```bash
echo "net.ipv4.ip_forward=1" | sudo tee /etc/sysctl.d/99-forward.conf
```

### Forgetting -a with usermod

Wrong, because it replaces all supplementary groups with just this one:

```bash
sudo usermod -G docker alice
```

Right:

```bash
sudo usermod -aG docker alice
```

Also know what you are granting. Membership of the `docker` group is effectively root, because it lets you start containers that mount the host's filesystem.

### Running a service as root for one port

Wrong: run the whole web service as root so it can listen on port 80.

Better: listen on a high port behind a proxy or load balancer, or grant only the one capability in the systemd unit:

```ini
[Service]
User=app
AmbientCapabilities=CAP_NET_BIND_SERVICE
CapabilityBoundingSet=CAP_NET_BIND_SERVICE
NoNewPrivileges=true
```

### Loosening a private key

SSH refuses a private key that other users can read. Keep keys at `600` and `~/.ssh` at `700`, and fix the mode rather than looking for a way to disable the check.

## Hands-on lab

Goal: cause and fix a permission failure at each layer: path, ACL, group membership and capability.

You need Docker. Everything happens in a disposable container, with no privileged mode. The `--sysctl` option makes ports below 1024 privileged inside the container, because Docker normally lets any user bind them.

```bash
docker run --rm -it --sysctl net.ipv4.ip_unprivileged_port_start=1024 ubuntu:24.04 bash
```

Inside the container:

```bash
apt-get update && apt-get install -y acl libcap2-bin python3 sudo
useradd -m alice; useradd -m bob; groupadd app; usermod -aG app alice
```

### Part 1: the path blocks a readable file

```bash
mkdir -p /srv/lab/private && echo secret > /srv/lab/private/report.txt
chown -R alice:app /srv/lab/private
chmod 750 /srv/lab/private; chmod 644 /srv/lab/private/report.txt
su bob -c 'cat /srv/lab/private/report.txt'
namei -l /srv/lab/private/report.txt
```

Expected: `Permission denied`, and `namei` shows that `private` gives others nothing.

### Part 2: grant one user with an ACL, then break it with the mask

```bash
setfacl -m u:bob:rx /srv/lab/private
su bob -c 'cat /srv/lab/private/report.txt'
chmod g-x /srv/lab/private
getfacl -p /srv/lab/private
su bob -c 'cat /srv/lab/private/report.txt'
chmod g+x /srv/lab/private
```

Expected: `secret`, then an `#effective:r--` comment and `Permission denied`.

### Part 3: shared directory and umask

```bash
mkdir /srv/lab/shared; chgrp app /srv/lab/shared; chmod 2770 /srv/lab/shared
su alice -c 'umask 022; touch /srv/lab/shared/a; umask 027; touch /srv/lab/shared/b'
ls -l /srv/lab/shared
```

Expected: both files have group `app`, with modes `644` and `640`.

### Part 4: one capability instead of root

```bash
cp /usr/bin/python3 /srv/lab/py; chmod 755 /srv/lab /srv/lab/py
echo 'import socket; s = socket.socket(); s.bind(("0.0.0.0", 80)); print("bound")' > /srv/lab/bind.py
su bob -c '/srv/lab/py /srv/lab/bind.py'
setcap cap_net_bind_service=+ep /srv/lab/py
getcap /srv/lab/py
su bob -c '/srv/lab/py /srv/lab/bind.py'
```

Expected: a `PermissionError` first, then `bound`.

### Break it

```bash
mkdir /srv/app && echo "port=8080" > /srv/app/config
chown -R alice:app /srv/app
chmod 640 /srv/app/config; chmod 700 /srv/app
usermod -aG app bob
su bob -c 'cat /srv/app/config'
```

Bob is in the right group and the file is group-readable, yet he is refused. Find the reason using only `id` and `namei -l`, fix it with the smallest change, and explain why `chmod 777` would be the wrong answer.

### Cleanup

Type `exit`. The container and everything in it is removed.

## A real incident: PwnKit, a bug in a setuid program

This is a publicly disclosed vulnerability rather than a production outage. Qualys published it on 25 January 2022 as CVE-2021-4034.

What it was: `pkexec`, part of polkit, runs commands as another user, a bit like `sudo`. It is installed setuid root. Qualys reported that any unprivileged local user could use it to become root, that it had been vulnerable since it was added in May 2009, and that the polkit daemon did not need to be running.

Root cause: `pkexec` assumed it always receives at least one argument, the program name. A caller can start a program with an empty argument list. `pkexec` then read and wrote past the end of the arguments, into the environment variables that sit next to them in memory. That let an attacker put back a dangerous environment variable that Linux normally strips from setuid programs.

```mermaid
flowchart LR
    U["Unprivileged user"] -->|"starts with empty argument list"| P["pkexec, setuid root"]
    P -->|"reads and writes past the arguments"| E["Environment is altered"]
    E --> R["Attacker's code runs as root"]
```

Detection: according to the advisory, the published technique leaves messages in the logs, such as a complaint that the `SHELL` value was not found in `/etc/shells`, but the flaw can also be exploited without leaving any. So quiet logs prove nothing.

Fix and mitigation: install the patched polkit package. Where no patch was available, Qualys suggested removing the setuid bit:

```bash
sudo chmod 0755 /usr/bin/pkexec
```

After that, `pkexec` can no longer raise privilege, so anything that relies on it stops working.

Lessons:

- Every setuid root program is part of your attack surface. Keep a list, and remove the bit or the package where you do not need it.
- A program that crosses a privilege boundary cannot trust anything its caller controls, including an argument count you thought was guaranteed.
- "Only local users" still matters, because a compromised web application is a local user.

You can list setuid and setgid files on a system with:

```bash
sudo find / -xdev -type f -perm /6000 -ls
```

Source: [Qualys security advisory: pwnkit (CVE-2021-4034)](https://www.qualys.com/2022/01/25/cve-2021-4034/pwnkit.txt).

## Troubleshooting

Start with three questions: who is the process, what is the whole path, and what is the exact error?

```bash
grep -E '^(Uid|Gid|Groups|CapEff)' /proc/<pid>/status
namei -l /path/to/file
getfacl -p /path/to/file
findmnt -T /path/to/file
```

Check the running process, not your own shell. Then reproduce as that user with `sudo -u <user> cat /path/to/file`.

| Symptom | Likely cause | What to check |
|---|---|---|
| `Permission denied` on a readable file | A parent directory lacks search permission | `namei -l` |
| Added to a group, nothing changed | The process started before the change | `Groups` in `/proc/<pid>/status`, restart or log in again |
| ACL says `r-x` but access fails | The mask limits it | `getfacl`, `effective` comments |
| New files in a shared directory are not writable by the team | Umask removes group write | `umask`, default ACL, `UMask=` in the unit |
| `Read-only file system` | Read-only mount | `findmnt -T`, kernel log |
| Executable script will not run | `noexec` mount, or a bad interpreter line | `findmnt -T`, first line of the script |
| Modes look right, still denied | SELinux, AppArmor or a seccomp profile | `dmesg`, audit log |
| `Operation not permitted` as root | Missing capability, immutable file or container restriction | `CapEff`, `lsattr` |
| Service cannot bind port 80 | Missing `CAP_NET_BIND_SERVICE` | `ip_unprivileged_port_start`, `getcap`, the unit file |
| Container cannot write to a volume | UID or GID mismatch | `id` inside the container, `ls -ln` on the volume |

## At scale

### Containers and Kubernetes

A container process is an ordinary Linux process with a UID. The same rules apply, plus some settings of its own:

```yaml
securityContext:
  runAsNonRoot: true
  runAsUser: 10001
  runAsGroup: 10001
  allowPrivilegeEscalation: false
  readOnlyRootFilesystem: true
  capabilities:
    drop: ["ALL"]
```

This fragment belongs under a container. Each line removes something an attacker could use. `allowPrivilegeEscalation: false` sets `no_new_privs`, so setuid bits and file capabilities cannot add privilege.

Some things that surprise people:

- Adding a capability for a non-root container does not necessarily make it effective, because the process may not receive it across `exec`. Test it, or listen on a high port and let the Service map port 80 to it.
- Without a user namespace, root in a container is root to the host kernel, held back by capabilities and other restrictions. User namespaces map container root to an unprivileged host user.
- `fsGroup`, a pod-level field, gives the pod a shared group for supported volumes. By default ownership is changed recursively, which can slow startup on large volumes. `fsGroupChangePolicy: OnRootMismatch` avoids repeating the work when the top of the volume already matches.
- Group memberships defined in the image's `/etc/group` are merged into the process by default, so a pod can have groups its manifest never mentions.

### Trade-offs

| Choice | You gain | You pay |
|---|---|---|
| Groups and modes | Simple, visible with `ls` | Only one group per file |
| ACLs | Fine-grained access | Harder to see and audit, easy to forget |
| sudo rules | Named, logged, narrow commands | Rules drift, and some commands allow escape |
| File capabilities | No full root for one task | Hidden from `ls`, lost when the file is replaced |
| Short-lived access through a central identity system | Easy removal and audit | Depends on that system, so you need a tested emergency path |

### What a staff engineer watches

- Who can become root, directly or indirectly, including through `sudo`, the `docker` group and deploy pipelines.
- New setuid files and file capabilities, compared against a known baseline.
- Changes to `/etc/sudoers`, account files and SSH keys, collected off the host.
- How quickly access is removed when someone leaves, and whether long-running processes keep it.
- Whether policy such as running as non-root is enforced at admission, not only written in a document.

## Interview questions

Answer each out loud before reading the outlines.

### Basic

1. What does `750` mean on a directory?
   - Follow-up: what is the difference between `r` and `x` on a directory?
2. Who can delete a read-only file?
   - Follow-up: how does the sticky bit change that?

### Intermediate

3. A file is mode `644` but a user gets `Permission denied`. List the possible causes.
   - Follow-up: the modes on the whole path are fine. What next?
4. What is a setuid program, and why does `passwd` need to be one?
   - Follow-up: why does Linux ignore setuid on scripts?
5. You add a service account to a group but the service still cannot read the file. Why?
   - Follow-up: how would you prove it without restarting anything?

### Senior and staff

6. How can a non-root service listen on port 443? Give several options and their trade-offs.
   - Follow-up: why might adding the capability in Kubernetes not work?
7. What are Linux capabilities, and why is `CAP_SYS_ADMIN` a concern?
   - Follow-up: is root in a container the same as root on the host?
8. Design access to production hosts for a few hundred engineers.
   - Follow-up: the identity provider is down during an incident. Now what?

### Live troubleshooting

9. After a deploy, an application cannot write to its shared upload directory. It worked for files created before. Talk through how you find the cause and fix it without using `777`.

## Answer outlines

### 1. Mode 750 on a directory

Owner can list, create, delete and enter. Group can list and enter. Others get nothing. `r` lists names, `x` allows reaching what is inside. With `x` but no `r`, you can open a file if you already know its name.

### 2. Deleting

Anyone with write and search permission on the directory, whatever the file's mode. With the sticky bit, only the file's owner, the directory's owner or a process with the right capability.

### 3. Denied on a 644 file

A parent directory without search permission, an ACL or its mask, a security module, or a network filesystem mapping identities differently. Check with `namei -l`, `getfacl`, `findmnt`, the audit log, and the process's real identity in `/proc/<pid>/status`.

### 4. Setuid

The program runs with its owner's effective UID. `passwd` must update a root-only file in a controlled way. Scripts are excluded because it is very hard to do safely: the interpreter opens the script separately from the check, and the environment can steer the interpreter.

### 5. Group added, no access

Credentials are set when the process starts. Compare the `Groups` line in `/proc/<pid>/status` with `id <user>`. Restart the service.

### 6. Port 443 without root

A proxy or load balancer in front of a high port, `AmbientCapabilities` in systemd, a file capability, socket activation, or lowering `ip_unprivileged_port_start`. Compare how widely each grants the power. In Kubernetes, an added capability may not be effective for a non-root user.

### 7. Capabilities

Separate units of root's power, held in per-thread sets. `CAP_SYS_ADMIN` covers so many operations that granting it gives little protection. Container root has fewer capabilities and more restrictions, but shares the host kernel unless a user namespace remaps it.

### 8. Access design

Central identity with multi-factor sign-in, groups mapped to roles, short-lived certificates instead of static keys, narrow `sudo`, time-limited elevation with approval, and logs shipped off the host. For outages, keep a sealed emergency account, alert on its use, and test it regularly.

### 9. Shared upload directory

Check the process identity and `namei -l`. Compare old and new files with `ls -l`: a difference in group or group write bit points to a missing setgid bit or a changed umask after the deploy. Fix the directory (`2770`), set `UMask=0002` or a default ACL, and correct the files already created. Add a check to the deploy so it does not recur.

## Quick recall

- Permissions are checked against a process's credentials.
- Every directory in the path needs search (`x`) permission.
- Owner, then group, then other. Only one class applies.
- Delete and rename depend on the directory.
- setuid runs as the file owner, setgid on a directory inherits the group, sticky protects others' files.
- Umask removes bits from new files.
- The ACL mask limits named users and groups.
- New groups need a new session or a restart.
- Capabilities split root's power.

Review these after 1, 3, 7, 21 and 60 days:

1. What does `x` mean on a directory?
2. Why can an owner be denied while a stranger is allowed?
3. What mode does a new file get with umask `027`?
4. What do `2770` and `1777` mean?
5. What does the `+` at the end of an `ls -l` mode mean?
6. Which flag stops `usermod` from replacing supplementary groups?
7. What is the difference between `EACCES` and `EPERM`?
8. Why is the `docker` group equivalent to root?

## Wrapping up and further reading

When something is denied, do not guess and do not reach for `777`. Find out which process is asking, walk the path one directory at a time, then check the layers beyond the mode bits: ACL, mount options, security modules and capabilities. That order solves most real cases and is also a clear way to answer the question in an interview.

Further reading:

- [path_resolution(7) manual page](https://man7.org/linux/man-pages/man7/path_resolution.7.html)
- [capabilities(7) manual page](https://man7.org/linux/man-pages/man7/capabilities.7.html)
- [acl(5) manual page](https://man7.org/linux/man-pages/man5/acl.5.html)
- [sudoers manual](https://www.sudo.ws/docs/man/sudoers.man/)
- [Kubernetes: configure a security context](https://kubernetes.io/docs/tasks/configure-pod-container/security-context/)
- [Docker: post-installation steps for Linux](https://docs.docker.com/engine/install/linux-postinstall/)
- [Qualys advisory: pwnkit](https://www.qualys.com/2022/01/25/cve-2021-4034/pwnkit.txt)
