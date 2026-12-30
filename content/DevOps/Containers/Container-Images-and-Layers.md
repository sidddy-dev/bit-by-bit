---
title: "Container images and layers"
date: 2026-12-29
tags: containers, docker, oci, overlayfs, registries, interview
---

You add a password file to an image, use it during the build and delete it in the next line. The file is gone when you run the container. Is the password safe? No. Anyone with the image can read it.

The short answer is that an image is a stack of read-only layers plus a small configuration, each identified by a hash of its content. Later layers can hide files from earlier ones, but cannot remove them.

## Why it matters

Images are how software ships. Interviewers ask why pulls are slow, why an image is large, what a tag guarantees and how secrets leak. All of these follow from how layers work.

This builds on [namespaces and cgroups](../../Linux/Namespaces-and-Cgroups-How-Containers-Work.md). Building smaller images is [the next topic](Building-Good-Container-Images.md).

## The pieces involved

The Open Container Initiative (OCI) defines the image format, so that images work across tools.

```mermaid
flowchart TD
    I["Image index: one entry per platform"] --> M["Manifest"]
    M --> C["Config: command, environment, layer list"]
    M --> L1["Layer 1: base filesystem"]
    M --> L2["Layer 2: your files"]
    M --> L3["Layer 3: more changes"]
```

| Part | What it holds |
|---|---|
| Layer | A compressed archive of files added, changed or deleted |
| Config | Default command, user, environment, working directory and the layers' uncompressed hashes |
| Manifest | The config and the layers of one platform, by digest |
| Index | Several manifests, one per operating system and processor |

A **digest** is a hash of the content, written `sha256:...`. If one byte changes, the digest changes. This is why a registry can check what it received and store each layer only once.

## How layers are made

In a Dockerfile, instructions that change files, such as `COPY` and `RUN`, each create a layer. Others, such as `ENV` and `CMD`, only change the configuration.

```dockerfile
FROM alpine:3.20
COPY secret.txt /tmp/secret.txt
RUN rm /tmp/secret.txt
RUN echo hello > /hello.txt
```

The `rm` adds a new layer containing a marker that says "this file is deleted". In the OCI format that marker is a **whiteout** file, here `tmp/.wh.secret.txt`. The earlier layer still contains the whole file.

The same applies to size: deleting a 500 MB download in a later instruction saves nothing. Create and remove it within one `RUN`, or use a multi-stage build and copy only the result.

### Build cache

Docker reuses a layer if the instruction and its inputs are unchanged. After the first change, every later step is rebuilt. So order instructions from least to most frequently changed:

```dockerfile
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
```

Now a source change does not reinstall dependencies.

A `RUN` step is cached by its command text, not by what it would download today. `apt-get update` in its own step can leave a stale package list, so combine it with the install.

## How layers become a filesystem

At run time, **overlayfs** stacks the directories. The image layers are read-only **lower** directories, and each container gets its own writable **upper** directory. The container sees the merged view.

```mermaid
flowchart BT
    L1["lower: base layer, read-only"] --> M["merged view in the container"]
    L2["lower: app layer, read-only"] --> M
    U["upper: this container's changes"] --> M
```

- Reading a file finds the highest layer that has it.
- Changing a file first copies it to the upper directory, called **copy up**. Changing one byte of a large file copies the whole file.
- Deleting a file creates a whiteout in the upper directory.
- Many containers share the lower layers, so they use little extra disk.

The writable layer disappears with the container. Put data that must survive, or is written heavily, in a volume.

Snapshotters and storage drivers can work in other ways, but overlayfs is the usual one on Linux.

## Registries: push and pull

A registry stores manifests and blobs (layers and configs) by digest.

```mermaid
sequenceDiagram
    participant C as Client
    participant R as Registry
    C->>R: get manifest for repo:tag
    R->>C: manifest or index
    C->>C: pick the platform
    C->>R: get the blobs not already present
    R->>C: layers and config
    C->>C: verify digests and unpack
```

Pushing works the other way, and layers the registry already has are skipped. That is why a small change to a well ordered image pushes and pulls quickly.

## Tags and digests

| Reference | Example | Can it change? |
|---|---|---|
| Tag | `nginx:1.27` | Yes, whenever someone pushes to it |
| Digest | `nginx@sha256:...` | No |

`latest` is only a default tag name. It does not mean newest.

For deployments, record the digest. Then every node runs the same bytes, a rollback is exact and a changed tag cannot surprise you. The cost is that you must update digests deliberately to receive fixes, usually with automation.

## Multiple platforms

An index lets one name serve both `amd64` and `arm64`. The client picks its platform. If an image was built only for another processor, you see an error such as `exec format error`, or it runs slowly under emulation.

## Common mistakes

### Deleting a secret in a later step

It is still in the image. Use build secrets, which are mounted for one step and not saved:

```dockerfile
RUN --mount=type=secret,id=token sh -c 'TOKEN=$(cat /run/secrets/token) ./fetch.sh'
```

```text
docker build --secret id=token,src=./token.txt .
```

Do not let the step write the secret to a file or print it.

### Passing secrets as build arguments or ENV

They can be read from the image configuration or history.

### Deploying a moving tag

Two nodes may run different code under one name.

### Copying everything

Without a `.dockerignore` file, local credentials and large folders enter the image.

### Writing heavily inside the container

Copy up and the writable layer are slow and temporary.

## Hands-on lab

Goal: find a "deleted" secret, watch a tag move and see overlayfs work.

You need Docker 25 or later. The last step runs a privileged container, so use your own machine.

```bash
LAB=$(mktemp -d)
cd "$LAB"
```

### Step 1: build with a mistake

```bash
echo "s3cr3t-token-123" > secret.txt
cat > Dockerfile <<'EOF'
FROM alpine:3.20
COPY secret.txt /tmp/secret.txt
RUN rm /tmp/secret.txt
RUN echo hello > /hello.txt
EOF
docker build -q -t layers-lab .
docker history layers-lab
docker run --rm layers-lab ls -A /tmp
```

Expected: the history shows each step, and `/tmp` is empty in the container.

### Step 2: read the secret anyway

```bash
mkdir out && docker save layers-lab | tar -x -C out
ls out out/blobs/sha256
for blob in out/blobs/sha256/*; do
  if tar -tf "$blob" 2>/dev/null | grep -qx 'tmp/secret.txt'; then
    echo "found in $blob"; tar -xOf "$blob" tmp/secret.txt
  fi
done
for blob in out/blobs/sha256/*; do tar -tf "$blob" 2>/dev/null | grep -F '.wh.'; done
```

One run printed the secret from one layer, and found `tmp/.wh.secret.txt`, the whiteout, in another.

### Step 3: a tag moves

```bash
docker tag layers-lab layers-lab:v1
docker image inspect layers-lab:v1 --format '{{.Id}}'
echo 'RUN echo changed > /changed.txt' >> Dockerfile
docker build -t layers-lab:v1 . 2>&1 | grep -E 'CACHED|RUN'
docker image inspect layers-lab:v1 --format '{{.Id}}'
```

Expected: the same tag now names a different image. The earlier steps show `CACHED`.

### Step 4: overlayfs by hand

```bash
docker run --rm --privileged alpine:3.20 sh -c '
mount -t tmpfs tmpfs /mnt && cd /mnt && mkdir lower upper work merged
echo original > lower/config
echo delete-me > lower/old
mount -t overlay overlay -o lowerdir=lower,upperdir=upper,workdir=work merged
echo changed > merged/config
rm merged/old
echo "lower config: $(cat lower/config)"
echo "merged config: $(cat merged/config)"
ls merged
ls -l upper'
```

Expected: the lower file still says `original` and the merged one `changed`. In `upper`, `old` appears as a character device numbered `0, 0`, which is how overlayfs records a deletion on disk.

### Break it

- Rewrite the Dockerfile to use a secret mount, and show that the search finds nothing.
- Move the `echo hello` line above the `COPY` and change the secret. Which steps are rebuilt?
- Add a large file and delete it in the next step. Compare the image size with doing both in one step.

### Clean up

```bash
docker image rm layers-lab layers-lab:v1
cd /
rm -rf "$LAB"
```

## A real incident: Codecov, 2021

Codecov [disclosed](https://about.codecov.io/security-update/) that an attacker had altered its Bash Uploader script, which many build pipelines downloaded and ran. The company said the attacker got in because of an error in its Docker image creation process, which allowed them to extract the credential needed to change the script.

- The alterations began on 31 January 2021, and Codecov learned of them on 1 April.
- The changed script could send information from customers' build environments, such as environment variables, elsewhere.

Lessons: treat anything that entered an image as published, verify downloaded scripts against a checksum and give build environments only the credentials they need.

If a secret has been in an image, revoke it. Deleting the tag does not call back copies.

## Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| Image much larger than expected | Files added then removed in later layers | `docker history`, or a layer browser |
| Every build reinstalls dependencies | Source copied before the dependency step | Instruction order |
| Different behaviour between nodes | A moving tag | The running image digest |
| `ImagePullBackOff` | Wrong name, missing credentials or rate limit | The pull error message |
| `exec format error` | Wrong processor architecture, or a script without a shebang | Image platform and entry point |
| Node disk full | Unused images and writable layers | `docker system df`, garbage collection |
| Slow first start | Large layers or a distant registry | Image size and a nearby mirror |

## At scale

- Share base layers across services, so that nodes already have most of each image.
- Run a registry or cache near the clusters, and plan for it being unavailable.
- Set retention rules, but never delete digests still deployed.
- Scan images and rebuild them regularly, since a fixed image gathers known vulnerabilities.
- Sign images and verify signatures before running them.
- Very large images, such as machine learning ones, may need lazy pulling or preloading on nodes.

## Interview questions

Answer each aloud before reading the outlines.

### Core

1. What is an image made of?
2. What is the difference between an image and a container?
3. Tag or digest?

### Deeper

4. Why does deleting a file not shrink an image?
5. What happens when a container changes a file from the image?
6. How does the build cache decide what to reuse?

### Senior and staff

7. Pods take five minutes to start because of image pulls. What do you do?
8. A credential was found in a published image. What now?

### Live

9. "Our image grew from 200 MB to 2 GB. Find out why."

## Answer outlines

### 1. Image

Read-only layers, a config and a manifest, all addressed by digest, possibly behind a multi-platform index.

### 2. Image and container

An image is a fixed template. A container is a running process with its own writable layer on top.

### 3. Tag or digest

Tags are readable and movable. Digests are exact. Deploy by digest.

### 4. Deletion

Layers are immutable. A later whiteout only hides the file.

### 5. Copy up

The file is copied into the writable layer and changed there. The image is untouched.

### 6. Cache

The instruction and its inputs, such as file contents for `COPY`. Everything after a miss is rebuilt.

### 7. Slow pulls

Measure size and pull time. Shrink and share layers, use a registry mirror near the nodes, preload common images, consider lazy loading and check disk speed during unpacking.

### 8. Leaked credential

Revoke and rotate first, check for use, remove the images, rebuild with secret mounts, scan in the pipeline and tell those affected.

### 9. Growth

Compare `docker history` of both versions, look for new packages, build tools, caches, copied folders and deleted-later files. Fix with `.dockerignore`, multi-stage builds and a smaller base, then add a size check to the pipeline.

## Quick recall

- Layers are immutable and named by digest.
- Deletion only hides.
- Order instructions by how often they change.
- overlayfs: lower read-only, upper writable.
- Copy up copies the whole file.
- Tags move; digests do not.
- Revoke any secret that entered an image.

Review these after 1, 3, 7, 21 and 60 days:

1. What is in a manifest?
2. What is a whiteout?
3. Why is `latest` risky?
4. How do you pass a secret to a build step?
5. Why put heavy writes in a volume?
6. What did the Codecov attacker extract from an image?

## Wrapping up and further reading

Once you picture an image as a stack of hashed, unchangeable layers, size, speed, caching and leaks all make sense. Run steps 1 and 2 once: seeing a deleted secret come back is hard to forget.

Further reading:

- [OCI image format specification](https://github.com/opencontainers/image-spec/blob/main/spec.md)
- [Linux kernel: overlayfs](https://docs.kernel.org/filesystems/overlayfs.html)
- [Docker: build secrets](https://docs.docker.com/build/building/secrets/)
- [Docker: build cache](https://docs.docker.com/build/cache/)
- [Codecov: Bash Uploader security update](https://about.codecov.io/security-update/)
