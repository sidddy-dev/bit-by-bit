---
title: "Artifacts, versioning and promotion"
date: 2026-12-29
tags: ci-cd, devops, versioning, artifacts, interview
---

Staging passed. Production was built again from the same commit an hour later, and behaves differently. A library had released a new version in between. What rule would have prevented it?

The short answer: **build once**, give the artifact an identity that never changes, and **promote that exact artifact** through environments, changing only configuration.

## Why it matters

This is the backbone of reliable delivery and rollback. Interviewers ask how you know what is running and how you get back to the last good version.

This builds on [pipeline design](Designing-Fast-and-Reliable-CI-Pipelines.md) and [images and layers](../Containers/Container-Images-and-Layers.md).

## The pieces involved

```mermaid
flowchart LR
    C["Commit"] --> B["Build once"]
    B --> R[("Registry")]
    R --> D["Deploy to dev"]
    R --> S["Same artifact to staging"]
    R --> P["Same artifact to production"]
```

| Term | Meaning |
|---|---|
| Artifact | A built output: image, package, binary, archive |
| Registry or repository | Where artifacts are stored |
| Immutable | A name that can never point elsewhere |
| Promotion | Marking an artifact as fit for the next stage |
| Provenance | A record of how and from what it was built |

## Versioning

**Semantic versioning** is `MAJOR.MINOR.PATCH`: breaking changes, new compatible features and fixes. A suffix such as `-rc.1` marks a pre-release that comes **before** the final version.

It suits libraries with consumers. For services deployed many times a day, a build number or commit ID is often enough. Either way, record the commit.

Compare versions as numbers: as text, `1.10.0` sorts before `1.9.0`.

## Immutability and dependencies

- Refuse to overwrite a published version.
- Deploy containers by digest.
- Pin dependencies with a **lock file** including hashes.
- Proxy public registries, so an outage or removal does not stop builds.

A **reproducible build** gives identical output from identical input. Timestamps, file order and unpinned tools are common obstacles.

## Configuration and promotion

Keep environment differences **outside** the artifact. Promote by recording approval or moving the reference in a deployment repository, not by rebuilding.

Retain what is running and what you might roll back to; delete the rest by policy.

## Hands-on lab

Goal: see why two builds of the same source differ, then make them match.

You need Python 3.

```bash
LAB=$(mktemp -d)
cd "$LAB"
mkdir src
echo "print('hello')" > src/app.py
echo "name=demo" > src/app.conf
cat > build.py <<'EOF'
import gzip, hashlib, io, os, tarfile, time

def build(reproducible):
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w") as tar:
        for name in sorted(os.listdir("src")):
            info = tar.gettarinfo(os.path.join("src", name), arcname=name)
            if reproducible:
                info.mtime, info.uid, info.gid, info.uname, info.gname = 0, 0, 0, "", ""
                info.mode = 0o644
            with open(os.path.join("src", name), "rb") as handle:
                tar.addfile(info, handle)
    packed = gzip.compress(raw.getvalue(), mtime=0 if reproducible else time.time())
    return hashlib.sha256(packed).hexdigest()[:16]

for reproducible in (False, True):
    first = build(reproducible)
    time.sleep(1.1)
    os.utime("src/app.py")
    second = build(reproducible)
    print(f"reproducible={reproducible!s:5}: {first} {second} same={first == second}")

versions = ["1.9.0", "1.10.0", "1.2.3"]
print("as text:   ", sorted(versions))
print("as numbers:", sorted(versions, key=lambda v: tuple(map(int, v.split(".")))))
EOF
python3 build.py
```

Expected: the ordinary builds have different checksums although no content changed. With timestamps and ownership fixed, they match. Text sorting puts `1.10.0` first.

### Break it

- Change one character of `app.conf` and confirm the reproducible checksum changes.
- Add pre-release versions to the sort and handle them correctly.
- Remove the `sorted` call and think about when order could differ.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Works in staging, not production | Rebuilt, or configuration differs | Promote the artifact, compare configuration |
| Rollback fails | Old artifact deleted | Retention rules |
| Wrong version running | Mutable tag | Digests |
| Build breaks overnight | Unpinned dependency | Lock files |
| Two releases with one number | Overwrite allowed | Immutability |

## Production notes

- Show the running version in logs, metrics and a status page.
- Sign artifacts and verify before deploying.
- Keep provenance and a list of components.
- Separate who can publish from who can deploy.

## Interview questions

### Basic

1. Why build once?
2. What do the three version numbers mean?

### Intermediate

3. How do you promote between environments?
4. What breaks reproducibility?

### Senior and staff

5. Design artifact management for many teams.
6. How do you find every service using a vulnerable library?

### Scenario

7. You need to roll back and the old image is gone. What now, and what do you change?

## Answer outlines

### 1. Once

So that what was tested is what runs.

### 2. Numbers

Incompatible, compatible additions and fixes.

### 3. Promote

The same digest, with approval recorded and environment configuration applied.

### 4. Reproducibility

Time, ordering, paths, unpinned tools and network access.

### 5. Many teams

One registry service, naming rules, immutability, scanning, signing, retention and access control.

### 6. Vulnerable library

Component lists generated at build, stored and searchable, linked to what is deployed.

### 7. Gone

Rebuild from the tagged commit with locked dependencies and test it, then fix retention so deployed artifacts cannot be removed.

## Quick recall

- Build once, promote.
- Never overwrite.
- Pin with hashes.
- Config outside.
- Keep rollback targets.

Review these after 1, 3, 7, 21 and 60 days:

1. Where does `-rc.1` sort?
2. Tag or digest?
3. Two causes of different checksums?
4. What is provenance?
5. What must retention keep?

## Wrapping up and further reading

For any running service you should be able to name the artifact, the commit and how to get the previous one back.

Further reading:

- [Semantic Versioning](https://semver.org)
- [Reproducible Builds](https://reproducible-builds.org/docs/)
- [The Twelve-Factor App: build, release, run](https://12factor.net/build-release-run)
- [SLSA: provenance](https://slsa.dev/spec/v1.0/provenance)
