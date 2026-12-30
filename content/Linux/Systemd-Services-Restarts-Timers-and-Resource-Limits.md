---
title: "systemd and services: restarts, logs, timers and resource limits"
date: 2026-12-29
tags: linux, systemd, journald, services, timers, cgroups, interview
---

You deploy a new service, `systemctl start` reports success, and nothing is listening. Or a service crashed overnight and, although you set `Restart=on-failure`, it is still down in the morning. Or a nightly job silently did not run because the machine was off. What is systemd actually doing?

The short answer is that systemd is a manager that keeps a description of what should run, called a unit, and supervises the processes that result. It decides when to start them, what "started" means, whether to restart them, where their output goes and how much of the machine they may use. Each of those is a setting, and the defaults are not always what you would guess.

## Why it matters

Most Linux servers, including many Kubernetes nodes, run their essential processes under systemd: the SSH server, the container runtime, the kubelet and your own agents. When one of them fails, you debug it with systemd's tools. In interviews this shows up in troubleshooting rounds ("the service will not stay up") and in questions about reliability, such as how restarts can make an outage worse.

Read the PID 1 section of [how Linux boots](Boot_Process.md) first if the difference between `Requires=` and `After=` is new to you. This article builds on it, and on [processes and signals](Process_And_Threads.md).

## The pieces involved

```mermaid
flowchart TD
    U["Unit files and drop-ins on disk"] -->|daemon-reload| M["systemd, PID 1"]
    C["systemctl"] -->|"start, stop, status"| M
    T["Timer units"] -->|activate| M
    M -->|"start and supervise"| S["Service processes"]
    M -->|"one cgroup per service"| G["cgroups: limits and accounting"]
    S -->|"stdout, stderr, syslog"| J["systemd-journald"]
    Q["journalctl"] --> J
```

You write unit files. `systemctl daemon-reload` tells systemd to read them again. `systemctl` then asks systemd to act. systemd starts each service in its own cgroup (control group), which is the kernel feature for grouping processes, limiting them and measuring them. Whatever the service prints is collected by journald, and you read it with `journalctl`.

The cgroup is what makes the supervision reliable. A service may start many child processes, and systemd can still find and stop all of them, because a child cannot leave the group just by detaching from its parent.

## Units, files and overrides

A unit is one thing systemd manages. The file suffix says what kind.

| Unit type | Manages |
|---|---|
| `.service` | A process or group of processes |
| `.timer` | A schedule that activates another unit |
| `.socket` | A listening socket that starts a service on first use |
| `.mount` | A mounted filesystem |
| `.target` | A named group of units |
| `.slice` | A branch of the cgroup tree, to share limits |

### Where the files live

| Directory | Who writes it | Priority |
|---|---|---|
| `/etc/systemd/system/` | You, the administrator | Highest |
| `/run/systemd/system/` | Generated at run time, gone after reboot | Middle |
| `/usr/lib/systemd/system/` | Installed packages | Lowest |

Do not edit a packaged unit under `/usr/lib`, because the next upgrade overwrites it. Add a drop-in instead: a small file that changes only what you need.

```bash
sudo systemctl edit nginx
```

This creates `/etc/systemd/system/nginx.service.d/override.conf`. `systemctl cat` shows the unit with every drop-in applied. From a test run:

```console
$ systemctl cat demo
# /etc/systemd/system/demo.service
[Unit]
Description=Demo service that keeps crashing
StartLimitIntervalSec=60
StartLimitBurst=3

[Service]
ExecStart=/opt/demo/crash.sh
Restart=on-failure
RestartSec=1

# /etc/systemd/system/demo.service.d/override.conf
[Service]
Environment=MODE=debug
```

One catch: `ExecStart=` is a list. To replace it in a drop-in, clear it first with an empty line, or an ordinary service ends up with two commands and refuses to load.

```ini
[Service]
ExecStart=
ExecStart=/usr/local/bin/app --new-flag
```

After editing files by hand, run `systemctl daemon-reload` and then restart the service. `daemon-reload` alone does not restart anything. `systemd-analyze verify` finds mistakes, including misspelled settings, which systemd otherwise ignores with only a warning:

```console
$ systemd-analyze verify /tmp/typo.service
/tmp/typo.service:2: Unknown key name 'ExecStar' in section 'Service', ignoring.
```

`start` and `enable` are different. `start` runs the unit now. `enable` links it so that it starts at boot. `systemctl enable --now` does both.

## Dependencies, ordering and readiness

Two separate questions matter. What must also be started (`Wants=`, `Requires=`), and in what order (`After=`, `Before=`). The [boot article](Boot_Process.md) covers that with a lab, so here is what it means for readiness.

`After=database.service` only waits until systemd considers the database started. What "started" means depends on `Type=`.

| Type | systemd considers it started when | Use for |
|---|---|---|
| `simple` (the usual default) | The process has been forked | Quick programs where start failures do not matter |
| `exec` | The program has actually been executed | A better choice for most simple daemons |
| `notify` | The service sends a ready message | Services that need time to initialise and support it |
| `forking` | The parent process exits | Old style daemons. Discouraged for new services |
| `oneshot` | The process has finished | Setup scripts and timer jobs |

The first row explains a common surprise. In a test with a program that did not exist, `systemctl start` returned success for the default type:

```console
$ systemctl start bad; echo "rc=$?"
rc=0
$ systemctl status bad
   Active: failed (Result: exit-code)
   Process: ExecStart=/opt/demo/missing (code=exited, status=203/EXEC)
```

The status output is trimmed. `203/EXEC` means systemd could not execute the program: check the path, permissions and the interpreter line. After adding `Type=exec`, the same command failed with a non-zero exit code, which is what a deploy script needs.

Even `exec` does not mean the application is ready to serve. Only the application knows that. Use `Type=notify` where it is supported, or socket activation, and make clients retry. Retrying is the part that also covers the database restarting later.

`Wants=` is usually the right default for optional dependencies. For network-dependent services, `After=network-online.target` together with `Wants=network-online.target` waits for the network to be configured, while `network.target` alone does not promise that.

## The service lifecycle and restarts

```mermaid
stateDiagram-v2
    [*] --> inactive
    inactive --> activating: start
    activating --> active: ready
    active --> deactivating: stop
    deactivating --> inactive
    active --> failed: crash
    failed --> activating: automatic restart
    failed --> [*]: start limit reached
```

The diagram is simplified. A unit is `inactive`, `activating`, `active`, `deactivating` or `failed`, and `systemctl status` also shows a more detailed substate.

### Restart policies

| `Restart=` | Restarts after |
|---|---|
| `no` (default) | Never |
| `on-failure` | Non-zero exit, being killed by a signal other than a normal stop signal, a timeout or a watchdog |
| `on-abnormal` | Signals, timeouts and watchdog, but not a non-zero exit code |
| `always` | Any exit, including a successful one |

None of them restarts a service that you stopped yourself with `systemctl stop`. For a long running server, `on-failure` or `always` is normal.

### The start limit

To stop a broken service restarting for ever, systemd limits how often it may start. By default that is 5 starts in 10 seconds. With the default `RestartSec` of 100 ms, a service that crashes at once uses them up in under two seconds, and then stays down. That is the "I set restart and it is still dead" case.

The test service below allows 3 starts in 60 seconds. It crashes two seconds after each start:

```console
demo.service: Main process exited, code=exited, status=1/FAILURE
demo.service: Failed with result 'exit-code'.
demo.service: Scheduled restart job, restart counter is at 3.
demo.service: Start request repeated too quickly.
```

After that, `systemctl start demo` also failed until the counter was cleared:

```bash
sudo systemctl reset-failed demo
sudo systemctl start demo
```

Note that the result still says `exit-code`. Read the journal to see that the start limit was the reason it stopped trying.

### Choosing restart settings

For a service that should recover from a dependency outage that lasts minutes, spread the attempts out and decide whether it should ever give up:

```ini
[Unit]
StartLimitIntervalSec=0

[Service]
Restart=on-failure
RestartSec=5
```

`StartLimitIntervalSec=0` disables the limit, so only do this with a delay, and alert on repeated restarts. Note that the start limit settings belong in `[Unit]`, not `[Service]`. Newer versions (254 and later) can also lengthen the delay step by step with `RestartSteps=` and `RestartMaxDelaySec=`.

### Stopping

On `stop`, systemd sends `SIGTERM` to the processes in the service's cgroup, waits up to `TimeoutStopSec` (90 seconds by default) and then sends `SIGKILL`. If stops or shutdowns take exactly 90 seconds, something is ignoring `SIGTERM`. `ExecReload=` defines how to re-read configuration without a restart.

## Logs with journald

journald collects what services write to standard output and standard error, along with syslog messages and kernel messages. Each entry carries structured fields such as the unit name, process ID and priority.

```bash
journalctl -u demo                      # one unit
journalctl -u demo -f                   # follow new entries
journalctl -u demo --since "1 hour ago"
journalctl -b                           # this boot
journalctl -b -1                        # previous boot
journalctl -p err -b                    # errors and worse
journalctl -k                           # kernel messages
journalctl -u demo -o json-pretty -n 1  # all fields of one entry
journalctl --disk-usage
```

`-b -1` is how you find out why a machine rebooted, but it only works if logs survive a reboot. With the default `Storage=auto`, the journal is persistent when `/var/log/journal` exists, and otherwise lives in `/run` and is lost on reboot.

Things that lose or hide logs:

- Size limits such as `SystemMaxUse=` remove the oldest entries.
- Rate limiting drops messages from a very noisy service. Look for "Suppressed" messages, and see `RateLimitIntervalSec=` and `RateLimitBurst=`.
- A program that buffers its output shows nothing until the buffer fills or the program exits. For Python, set `PYTHONUNBUFFERED=1`.

A journal on one machine is not a logging system. Ship important logs elsewhere, because the machine you want to investigate may be the one that is gone.

## Timers

A timer is systemd's alternative to cron. It is a pair of units with the same base name: the timer says when, and the service says what.

`/etc/systemd/system/backup.service`:

```ini
[Unit]
Description=Nightly backup

[Service]
Type=oneshot
ExecStart=/usr/local/bin/backup.sh
```

`/etc/systemd/system/backup.timer`:

```ini
[Unit]
Description=Run the backup every night

[Timer]
OnCalendar=*-*-* 02:30:00
Persistent=true
RandomizedDelaySec=10min

[Install]
WantedBy=timers.target
```

Enable the timer, not the service:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now backup.timer
systemctl list-timers
```

- `Persistent=true` runs a missed calendar job soon after the machine comes back.
- `RandomizedDelaySec=` stops a whole fleet hitting the same server at the same second.
- `AccuracySec=` is one minute by default, so do not expect to-the-second precision.
- If the service is still running when the timer fires, systemd does not start a second copy. This prevents overlapping runs on one machine, though not across machines.

Check a schedule before trusting it:

```console
$ systemd-analyze calendar 'Mon..Fri 02:30'
  Original form: Mon..Fri 02:30
Normalized form: Mon..Fri *-*-* 02:30:00
    Next elapse: Wed 2026-12-30 02:30:00 UTC
```

| Question | cron | systemd timer |
|---|---|---|
| Logs | Mail or redirection you set up | In the journal per unit |
| Missed run | Lost with classic cron | Can catch up with `Persistent=true` |
| Overlap | You add locking | No second copy of the same service |
| Limits and sandboxing | Not built in | Same settings as any service |
| Effort | One line | Two files |

## Resource limits and sandboxing

Because each service has its own cgroup, limits are one line each.

| Setting | Effect |
|---|---|
| `MemoryHigh=` | Above this, the service is throttled and its memory reclaimed |
| `MemoryMax=` | Hard limit. Going over it can get processes killed |
| `CPUQuota=` | Hard cap. 100% means one CPU, 200% means two |
| `CPUWeight=` | Relative share, which only matters when CPUs are busy |
| `TasksMax=` | Maximum processes and threads, which contains fork bombs |
| `IOWeight=` | Relative share of disk I/O, where the kernel setup supports it |

In a test, a program that allocated 300 MB in a service with `MemoryMax=50M` and no swap ended like this:

```console
hog.service: A process of this unit has been killed by the OOM killer.
hog.service: Main process exited, code=killed, status=9/KILL
hog.service: Failed with result 'oom-kill'.
```

A busy loop with `CPUQuota=20%` showed `20000 100000` in `cpu.max`, meaning 20 ms of CPU in every 100 ms, and was throttled in every period. [CFS throttling](../Kubernetes/Scaling/Why_HPA_Miss_CFS_Throttling.md) explains why that hurts latency, and [memory under pressure](Linux_memory_under_pressure.md) covers the OOM killer.

You can also try a limit without writing a file:

```bash
sudo systemd-run --unit=adhoc -p MemoryMax=100M sleep 30
```

### Sandboxing

systemd can take access away from a service with a few lines:

```ini
[Service]
DynamicUser=true
StateDirectory=app
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=true
PrivateTmp=true
PrivateDevices=true
CapabilityBoundingSet=
```

`DynamicUser=` runs the service as a temporary unprivileged user. `ProtectSystem=strict` makes the filesystem read-only for the service, apart from a few API filesystems. `StateDirectory=app` creates `/var/lib/app` and keeps it writable. [Permissions and capabilities](Permissions-Users-Sudo-and-Capabilities.md) explains the ideas behind these.

`systemd-analyze security <unit>` scores how exposed a unit is, from 0 to 10, where lower is better. In a test, a unit with no hardening scored 9.6 and one with a set of these options scored 4.9. The score is a checklist, not proof of safety, so test that the service still works.

## Common mistakes

### Running a shell trick in ExecStart

Wrong, because `ExecStart=` is not a shell and pipes, redirects and `&&` are not interpreted:

```ini
ExecStart=/usr/local/bin/app >> /var/log/app.log 2>&1
```

Right: let output go to the journal, and call a shell explicitly only when you truly need one.

```ini
ExecStart=/usr/local/bin/app
```

### Letting the program put itself in the background

Wrong: starting a daemon with its "background" option under `Type=simple` or `Type=exec`. The main process exits, and systemd thinks the service finished. Right: run it in the foreground.

### Using nohup or a shell loop instead of a unit

Wrong: `nohup ./app &`. Nothing restarts it, limits it or starts it at boot. Right: write a small unit.

### Setting Restart=always with no delay and no alert

A crash loop can flood logs and hammer a struggling dependency. Add `RestartSec=`, and watch the restart count:

```bash
systemctl show demo -p NRestarts
```

### Expecting your shell environment

A service does not read your shell profile, and its `PATH` is minimal. Use full paths, `Environment=` or `EnvironmentFile=`. Do not put secrets in `Environment=`, because other local users can read unit properties. Look at `LoadCredential=` or a secrets manager.

### Forgetting daemon-reload

The old definition stays in memory until you reload. `systemctl status` warns when the file on disk has changed.

## Hands-on lab

Goal: cause a restart loop, hit the start limit, contain a memory hog, and debug a sandboxing failure.

Use a disposable Linux VM that runs systemd, which is the safest choice. These commands create units and need root, so never run them on a server you care about.

If you only have Docker, you can boot systemd in a privileged container. A privileged container has broad access to the Docker host or its virtual machine, so use it only on your own machine and remove it afterwards:

```bash
docker run -d --name systemd-lab --privileged --cgroupns=private --tmpfs /run --tmpfs /run/lock ubuntu:24.04 bash -c 'apt-get update && apt-get install -y systemd python3 && exec env container=docker /usr/lib/systemd/systemd'
docker logs -f systemd-lab     # wait for the install to finish, then press Ctrl-C
docker exec -it systemd-lab bash
```

In the container you are already root.

### Part 1: a crash loop and the start limit

```bash
mkdir -p /opt/demo
printf '#!/bin/sh\necho starting\nsleep 2\necho crashing\nexit 1\n' > /opt/demo/crash.sh
chmod 755 /opt/demo/crash.sh
cat > /etc/systemd/system/demo.service <<'EOF'
[Unit]
StartLimitIntervalSec=60
StartLimitBurst=3

[Service]
ExecStart=/opt/demo/crash.sh
Restart=on-failure
RestartSec=1
EOF
systemctl daemon-reload
systemctl start demo
sleep 15
systemctl status demo --no-pager
journalctl -u demo --no-pager | tail -n 12
systemctl show demo -p NRestarts -p ActiveState
```

Expected: the unit is `failed`, and the journal says `Start request repeated too quickly`. Then run `systemctl start demo` to see it refused, and `systemctl reset-failed demo` to clear it.

### Part 2: success that is not success

```bash
printf '[Service]\nExecStart=/opt/demo/missing\n' > /etc/systemd/system/bad.service
systemctl daemon-reload
systemctl start bad; echo "rc=$?"
systemctl status bad --no-pager
sed -i 's/^\[Service\]/[Service]\nType=exec/' /etc/systemd/system/bad.service
systemctl daemon-reload
systemctl reset-failed bad
systemctl start bad; echo "rc=$?"
```

Expected: `rc=0` with a failed unit first, then `rc=1`.

### Part 3: a memory limit

```bash
cat > /etc/systemd/system/hog.service <<'EOF'
[Service]
ExecStart=/usr/bin/python3 -c "x = bytearray(300*1024*1024); import time; time.sleep(30)"
MemoryMax=50M
MemorySwapMax=0
EOF
systemctl daemon-reload
systemctl start hog
sleep 4
systemctl show hog -p Result -p ActiveState
journalctl -u hog --no-pager | tail -n 4
```

Expected: `Result=oom-kill`.

### Break it

This job should append a line to a file, and it fails:

```bash
cat > /etc/systemd/system/writer.service <<'EOF'
[Service]
Type=oneshot
ExecStart=/bin/sh -c 'date >> /var/lib/demo-writer/out.log'
ProtectSystem=strict
EOF
mkdir -p /var/lib/demo-writer
systemctl daemon-reload
systemctl start writer
```

The directory exists and the job runs as root. Find the reason in the journal, fix it with one added line without removing the protection, and explain why checking file permissions would not have helped.

### Cleanup

In a VM, remove the units and reload:

```bash
rm /etc/systemd/system/demo.service /etc/systemd/system/bad.service
rm /etc/systemd/system/hog.service /etc/systemd/system/writer.service
rm -r /opt/demo /var/lib/demo-writer
systemctl daemon-reload
systemctl reset-failed
```

For the container, exit and run `docker rm -f systemd-lab`.

## A real incident: Datadog and an automatic systemd update

This comes from Datadog's public report on its March 2023 outage.

Symptom: from 06:03 UTC on 8 March 2023, users of several Datadog regions could not reach the platform, monitors were not alerting and data ingestion was affected.

Detection: internal monitoring alerted three minutes after the first faulty upgrade.

Root cause: at 06:00 UTC a security update to systemd was applied automatically to many virtual machines running Ubuntu 22.04. The update restarted `systemd-networkd`, the service that configures networking. On restart it deleted network routes that had been added by Cilium, the software providing container networking. The affected nodes went offline.

```mermaid
sequenceDiagram
    participant U as Automatic update
    participant N as systemd-networkd
    participant C as Routes added by Cilium
    U->>N: upgrade and restart
    N->>C: delete routes it did not create
    Note over N,C: the node loses container connectivity
```

Why it was so large: the report says tens of thousands of nodes were affected between 06:00 and 07:00. The base image still had an automatic security update channel enabled, outside the company's normal staged rollout. Its default time window was the same everywhere, so regions with no direct connection to each other failed at once.

Why testing had not found it: a new or rebooted node was fine, because `systemd-networkd` starts before the routes are installed. Only restarting it on a running node triggered the problem.

Fix and prevention: Datadog disabled that update channel, configured `systemd-networkd` to leave the routing table unchanged when it restarts, and audited for similar channels. The report says all services were operational again on 9 March at 08:58 UTC.

Lessons:

- An automatic package update is a deployment. Stage it like one.
- Test restarting a component on a live machine, not only a fresh boot.
- Shared schedules create coupling between systems that look independent.

Source: [Datadog: 2023-03-08 incident](https://www.datadoghq.com/blog/2023-03-08-multiregion-infrastructure-connectivity-issue/).

## Troubleshooting

Start in this order: `systemctl status <unit>`, then `journalctl -u <unit> -b`, then `systemctl cat <unit>`.

| Symptom | Likely cause | What to check |
|---|---|---|
| `status=203/EXEC` | Program cannot be executed | Path, execute bit, interpreter line, architecture |
| `status=217/USER` | The configured user does not exist | `User=`, `getent passwd` |
| `status=200/CHDIR` | Working directory missing or not accessible | `WorkingDirectory=` and its permissions |
| `Start request repeated too quickly` | Start limit reached after repeated crashes | Earlier journal entries, then `reset-failed` |
| Start times out | `Type=` does not match how the program behaves | Whether it forks or ever sends ready |
| Service "finishes" at once | Program moved itself to the background | Run it in the foreground |
| Change has no effect | Not reloaded, or a drop-in overrides it | `daemon-reload`, `systemctl cat` |
| `Read-only file system` | Sandboxing option such as `ProtectSystem=` | `StateDirectory=` or `ReadWritePaths=` |
| `Result=oom-kill` | Memory limit or host memory shortage | `MemoryMax=`, `journalctl -k` |
| Stop takes 90 seconds | `SIGTERM` ignored or not forwarded | Signal handling, wrapper scripts |
| Timer never runs | Timer not enabled or wrong schedule | `list-timers`, `systemd-analyze calendar` |

The status numbers above 199 come from systemd itself. Lower numbers are your program's exit code, even when systemd prints a generic label beside one.

## At scale

### Trade-offs

| Choice | You gain | You pay |
|---|---|---|
| Restart quickly and often | Fast recovery from brief faults | Hides bugs and can overload a dependency |
| Give up after a few restarts | A clear failed state to alert on | Needs someone or something to recover it |
| Automatic package updates | Fast security fixes | Unplanned restarts across the fleet |
| Replace whole images | Predictable, tested changes | Slower to patch, needs good rollout tooling |
| Strict resource limits | One service cannot starve others | Throttling or kills if sized badly |

### What to measure and alert on

- Units in the `failed` state, across the fleet.
- Restart counts, not only whether the service is up now.
- Timer jobs: alert when the last success is too old, so that a job that never runs is noticed.
- Unexpected restarts of system services, and which package changes happened just before.
- Nodes where logs are not persistent or are being rate limited.

### Questions a staff engineer asks

- What happens if every instance restarts at the same moment, after a shared failure or a scheduled update?
- Does anything update itself outside our deployment process?
- Do our limits on system services leave enough for the things that keep the node healthy, such as the kubelet and the container runtime?
- Is supervision doubled up? A container managed by Kubernetes should be restarted by Kubernetes, not by a second manager inside it.

## Interview questions

Answer each out loud before reading the outlines.

### Basic

1. What is the difference between `systemctl start` and `systemctl enable`?
   - Follow-up: what does `daemon-reload` do, and what does it not do?
2. How do you find out why a service failed?
   - Follow-up: the machine has since rebooted. Can you still see the logs?

### Intermediate

3. `systemctl start` succeeded but the service is not running. How can that happen?
   - Follow-up: how would you make a deploy script notice?
4. A service has `Restart=on-failure` but stays down. Why?
   - Follow-up: how would you configure it to ride out a ten minute database outage?
5. Cron or a systemd timer for a nightly job?
   - Follow-up: how do you know the job stopped running three weeks ago?

### Senior and staff

6. How do you stop one service from taking down a host?
   - Follow-up: what is the difference between `MemoryHigh=` and `MemoryMax=`?
7. How would you roll out operating system package updates across thousands of nodes?
   - Follow-up: a security fix is urgent. What changes?

### Live troubleshooting

8. Half of the nodes in a cluster went `NotReady` within the same hour, and no application was deployed. Talk through your investigation.

## Answer outlines

### 1. Start and enable

`start` acts now. `enable` creates the links that start the unit at boot. `daemon-reload` re-reads unit files and does not restart running services.

### 2. Why it failed

`systemctl status` for the state and exit status, `journalctl -u` for the output, `systemctl cat` for the real definition. After a reboot use `journalctl -b -1`, which needs a persistent journal or logs shipped elsewhere.

### 3. Success but not running

`Type=simple` reports success after forking, even if execution fails. A program can also crash just after starting, or move itself to the background. Use `Type=exec` or `notify`, then check `systemctl is-active` and a real health request.

### 4. Stays down

The start limit was reached, or the exit was clean, which `on-failure` ignores, or someone stopped it. For a long outage use a longer `RestartSec`, a start limit that fits or is disabled, retries inside the application and an alert on restarts.

### 5. Cron or timer

A timer gives per-unit logs, catch-up, no overlap on one host and limits. Cron is simpler. Either way, alert on the age of the last success, checked from outside the machine.

### 6. Containing a service

Set `MemoryMax`, `CPUQuota` or weights, and `TasksMax`, and isolate disks or quotas for logs. `MemoryHigh` slows and reclaims as a soft boundary, `MemoryMax` is the hard one. Size from measurements, and watch throttling and kills.

### 7. Rolling out updates

Build and test new images, or patch in waves: canary, one zone, then wider, with health checks that stop the rollout automatically. Disable uncontrolled automatic updates and do not give all regions the same window. For urgent fixes, shorten the waits but keep the stages.

### 8. Nodes not ready together

The shared timing is the clue. Compare what changed at that time: package update logs, scheduled jobs, certificate expiry, image or network changes. Get onto one bad node through the console, check `systemctl --failed`, `journalctl` for the kubelet and networking, and routes. Compare with a healthy node, stop further change, then recover in small steps.

## Quick recall

- Unit files describe; systemd supervises each service in its own cgroup.
- `/etc` overrides `/run`, which overrides `/usr/lib`. Use drop-ins.
- `start` is now, `enable` is at boot, `daemon-reload` re-reads files.
- `Type=simple` can report success for a program that never ran.
- The default start limit is 5 starts in 10 seconds.
- Stop means `SIGTERM`, then `SIGKILL` after the timeout.
- Persistent logs need somewhere persistent to live.
- `Persistent=true` catches up a missed calendar timer.

Review these after 1, 3, 7, 21 and 60 days:

1. Where do you put a change to a packaged unit?
2. How do you replace `ExecStart=` in a drop-in?
3. What does `203/EXEC` mean?
4. How do you clear a start limit failure?
5. Which section holds `StartLimitBurst=`?
6. How do you see the previous boot's logs?
7. What does `CPUQuota=150%` allow?
8. Why did a fresh node not show Datadog's problem?

## Wrapping up and further reading

When a service misbehaves, ask what systemd was told to do: what counts as started, when to restart, when to give up, and what the service is allowed to touch. The answers are all in the unit and the journal. In an interview, walking through those questions in order shows that you can operate a service, not only start one.

Further reading:

- [systemd.service(5) manual page](https://man7.org/linux/man-pages/man5/systemd.service.5.html)
- [systemd.unit(5) manual page](https://man7.org/linux/man-pages/man5/systemd.unit.5.html)
- [systemd.timer(5) manual page](https://man7.org/linux/man-pages/man5/systemd.timer.5.html)
- [systemd.exec(5) manual page](https://man7.org/linux/man-pages/man5/systemd.exec.5.html)
- [systemd.resource-control(5) manual page](https://man7.org/linux/man-pages/man5/systemd.resource-control.5.html)
- [journald.conf(5) manual page](https://man7.org/linux/man-pages/man5/journald.conf.5.html)
- [Datadog incident report, March 2023](https://www.datadoghq.com/blog/2023-03-08-multiregion-infrastructure-connectivity-issue/)
