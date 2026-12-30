---
title: "Building good container images"
date: 2026-12-29
tags: containers, docker, dockerfile, buildkit, interview
---

Your image is half a gigabyte, takes eight minutes to build and, when Kubernetes stops it, it ignores the request and gets killed. All three problems come from a few lines in the Dockerfile. Which ones?

The short answer is to choose a small, trusted base, build in one stage and ship from another, order steps so that the cache works, run as a non-root user and start your program directly so that it receives signals.

## Why it matters

Small, predictable images pull faster, start faster and expose less to attack. Interviewers often hand you a poor Dockerfile and ask you to improve it, and why.

This builds on [images and layers](Container-Images-and-Layers.md). It starts from the multi-stage pattern and goes into the choices and their traps.

## The pieces involved

```mermaid
flowchart LR
    S["Source and .dockerignore"] --> B["Build stage: compiler and tools"]
    B -->|"copy the result only"| R["Runtime stage: small base"]
    R --> I["Image: scan, sign, push by digest"]
```

Docker's builder, **BuildKit**, reads the Dockerfile, builds independent stages in parallel and skips stages the final one does not need.

## Choosing a base image

| Base | Has | Good | Watch out |
|---|---|---|---|
| Full distribution | Shell, package manager, many tools | Easy to debug | Large, more to patch |
| Slim variant | A reduced distribution | A sensible default for interpreted languages | Still has a shell and packages |
| Alpine | Very small, with musl libc and BusyBox | Tiny | musl differs from glibc, so some software behaves or builds differently |
| Distroless | Runtime libraries, no shell or package manager | Small and little to attack | Harder to debug |
| `scratch` | Nothing | Smallest, for static binaries | No certificates, time zones or users unless you add them |

Pick an official or well maintained image, pin its version and decide how it will be updated. A pinned image that nobody updates collects vulnerabilities.

If a program from `scratch` makes HTTPS calls, copy the certificate bundle from the build stage, or it fails to verify anything.

## Instructions that catch people

### CMD and ENTRYPOINT

`ENTRYPOINT` is the program. `CMD` provides default arguments, or the whole command if there is no entry point. Arguments after the image name replace `CMD`.

### Exec form and shell form

```dockerfile
ENTRYPOINT ["/app", "--port", "8080"]   # exec form
ENTRYPOINT /app --port 8080             # shell form
```

The shell form runs `/bin/sh -c`. The shell can become process 1 and does not forward `SIGTERM`, so your program never hears the stop request and is killed after the grace period. Use the exec form. If a script must run first, end it with `exec "$@"`.

A program that runs as process 1 also gets no default action for signals, so it must handle `SIGTERM`. See [processes and signals](../../Linux/Process_And_Threads.md). An init such as `docker run --init` can forward signals and reap zombie processes.

### ARG and ENV

`ARG` exists during the build. `ENV` stays in the image. Neither is safe for secrets.

### COPY and ADD

Use `COPY`. `ADD` also unpacks archives and fetches URLs, which surprises people.

### RUN

Combine steps that create and remove files, so the files never enter a layer.

```dockerfile
RUN apt-get update \
 && apt-get install -y --no-install-recommends curl \
 && rm -rf /var/lib/apt/lists/*
```

## Making the cache work

```dockerfile
# syntax=docker/dockerfile:1
FROM golang:1.26-alpine AS build
WORKDIR /src
COPY go.mod ./
RUN go mod download
COPY . .
RUN --mount=type=cache,target=/root/.cache/go-build \
    CGO_ENABLED=0 go build -trimpath -ldflags="-s -w" -o /app .

FROM scratch
COPY --from=build /app /app
USER 65532:65532
ENTRYPOINT ["/app"]
```

- Dependencies are copied and downloaded before the source, so editing code does not repeat that step.
- A **cache mount** keeps the compiler cache between builds without putting it in the image.
- `.dockerignore` keeps unrelated files out of the build context, so they do not break the cache or leak.

CI runners often start empty. Export and import the cache through a registry or the CI cache.

## Running safely

- Set `USER` to a numeric non-root user. Kubernetes can then verify it.
- Make files read-only where possible and write only to volumes.
- Include nothing the program does not need.
- Do not bake in configuration that differs between environments, or secrets.

## Reproducible and traceable

- Pin base images by digest, and dependencies with a lock file.
- Do not depend on "latest" downloads during the build.
- Label the image with the source commit.
- Generate a software bill of materials and provenance, sign the image and scan it in the pipeline.
- Lint the Dockerfile, for example with `hadolint`.

## Common mistakes

### Shipping the build tools

A compiler in production is wasted space and a gift to an attacker.

### `COPY . .` first

Every change rebuilds everything.

### Shell form entry points

Deployments hang for the full grace period.

### Running as root

A break out or a mistake has more power.

### One huge image for every job

Separate test, debug and runtime targets.

## Hands-on lab

Goal: compare image sizes, watch the cache and see how the entry point form changes shutdown.

You need Docker with BuildKit. It downloads a Go builder image of a few hundred megabytes.

```bash
LAB=$(mktemp -d)
cd "$LAB"
mkdir app && cd app
```

### Step 1: a small web server

```bash
cat > main.go <<'EOF'
package main

import (
	"context"
	"fmt"
	"net/http"
	"os/signal"
	"syscall"
	"time"
)

func main() {
	server := &http.Server{Addr: ":8080", Handler: http.HandlerFunc(
		func(w http.ResponseWriter, r *http.Request) { fmt.Fprintln(w, "ok") })}
	ctx, stop := signal.NotifyContext(context.Background(), syscall.SIGTERM)
	defer stop()
	go server.ListenAndServe()
	<-ctx.Done()
	shutdown, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	server.Shutdown(shutdown)
	fmt.Println("stopped cleanly")
}
EOF
printf 'module demo\n\ngo 1.24\n' > go.mod
printf '.git\n*.md\nDockerfile*\n' > .dockerignore
```

### Step 2: one stage against two

```bash
cat > Dockerfile.big <<'EOF'
FROM golang:1.26-alpine
WORKDIR /src
COPY . .
RUN go build -o /app .
ENTRYPOINT ["/app"]
EOF
cat > Dockerfile <<'EOF'
# syntax=docker/dockerfile:1
FROM golang:1.26-alpine AS build
WORKDIR /src
COPY go.mod ./
RUN go mod download
COPY . .
RUN --mount=type=cache,target=/root/.cache/go-build \
    CGO_ENABLED=0 go build -trimpath -ldflags="-s -w" -o /app .

FROM scratch
COPY --from=build /app /app
USER 65532:65532
ENTRYPOINT ["/app"]
EOF
docker build -q -f Dockerfile.big -t build-lab:big .
docker build -q -t build-lab:small .
docker images build-lab --format '{{.Tag}} {{.Size}}'
```

One run showed `big 481MB` and `small 7.63MB`.

### Step 3: the cache

```bash
echo '// a change' >> main.go
docker build -t build-lab:small . 2>&1 | grep -E 'CACHED|go mod|go build'
```

Expected: the dependency step is cached and only the compile runs.

### Step 4: stopping

```bash
docker run -d --name lab-exec build-lab:small
sleep 1
time docker stop -t 10 lab-exec
docker inspect lab-exec --format 'exit {{.State.ExitCode}}'
docker logs lab-exec

cat > Dockerfile.shell <<'EOF'
FROM build-lab:small AS app
FROM alpine:3.22
COPY --from=app /app /app
ENTRYPOINT /app && echo finished
EOF
docker build -q -f Dockerfile.shell -t build-lab:shell .
docker run -d --name lab-shell build-lab:shell
sleep 1
docker top lab-shell -o pid,args
time docker stop -t 10 lab-shell
docker inspect lab-shell --format 'exit {{.State.ExitCode}}'
```

Expected: the exec form stops at once, exits 0 and logs "stopped cleanly". The shell form shows `/bin/sh` as the parent, waits the full 10 seconds and exits 137, which means it was killed.

### Step 5: no shell

```bash
docker run --rm --entrypoint sh build-lab:small -c true || true
```

It fails: `scratch` has no shell. To debug such a container, attach a temporary one that shares its namespaces, for example with `kubectl debug` in Kubernetes.

### Break it

- Put `COPY . .` before `go mod download`, change `main.go` and watch what reruns.
- Make the program call an HTTPS address from `scratch` and fix the error.
- Fix the shell form in two different ways.

### Clean up

```bash
docker rm -f lab-exec lab-shell
docker image rm build-lab:big build-lab:small build-lab:shell
cd /
rm -rf "$LAB"
```

## A real incident: left-pad, March 2016

npm [reported](https://blog.npmjs.org/post/141577284765/kik-left-pad-and-npm) that an author unpublished 273 packages during a dispute over a package name. One, `left-pad`, was a tiny dependency of many projects, directly or indirectly, and their installs began to fail. npm restored the version from a backup, and the disruption lasted about 2.5 hours.

For your builds, the lesson is that a build which downloads dependencies every time relies on others keeping them there. Use lock files, cache or mirror dependencies in a registry you control and keep built images, so that you can redeploy without rebuilding.

## Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| `no such file or directory` for a binary that exists | Built for glibc and run on musl, or missing loader | Static linking or matching base |
| `x509: certificate signed by unknown authority` from scratch | No certificate bundle | Copy it in, or use a base that has it |
| Container exits at once | The command finishes or runs in the background | Keep the program in the foreground |
| Takes the full grace period to stop | Shell form or unhandled signal | Process 1 and its signal handling |
| `permission denied` as non-root | Files owned by root, or a port below 1024 | Ownership with `COPY --chown`, higher port |
| Cache never hits in CI | Fresh runners | Export and import the cache |

## At scale

- Publish a few maintained base images, so that teams get fixes in one place.
- Rebuild and redeploy automatically when a base changes.
- Enforce rules in the pipeline and at admission: non-root, signed, approved base and no critical vulnerabilities without an exception.
- Measure image size, build time and pull time.
- Mirror external dependencies and base images.

## Interview questions

Answer each aloud before reading the outlines.

### Core

1. Why use a multi-stage build?
2. `CMD` or `ENTRYPOINT`?
3. Why run as a non-root user?

### Deeper

4. Why does the shell form affect shutdown?
5. How would you speed up a slow build?
6. Alpine, distroless or slim?

### Senior and staff

7. How would you standardise images across 200 services?
8. How do you make builds reproducible and verifiable?

### Live

9. "Improve this: `FROM ubuntu`, `COPY . /app`, `RUN apt-get update && apt-get install -y python3 pip`, `RUN pip install -r requirements.txt`, `CMD python3 app.py`."

## Answer outlines

### 1. Multi-stage

Keep build tools out of the shipped image, for size and safety.

### 2. CMD and ENTRYPOINT

Program and default arguments, with the exec form for both.

### 3. Non-root

Limits damage from a compromise and satisfies cluster policy.

### 4. Signals

The shell is process 1 and does not pass `SIGTERM` on, so the program is killed after the timeout.

### 5. Slow build

Time each step, order by change frequency, shrink the context, cache mounts, remote cache in CI and parallel stages.

### 6. Base

Choose by runtime needs: slim for compatibility, distroless for a small attack surface, Alpine if musl is fine. State how you would debug.

### 7. Standardise

Shared bases and templates, automated updates, pipeline checks, admission policy, metrics and a way to get exceptions.

### 8. Reproducible

Pinned digests and lock files, mirrored inputs, the commit recorded, SBOM, provenance and signatures verified at deployment.

### 9. Review

Use a pinned slim Python base, copy requirements and install first without caching downloads, then copy the source with a `.dockerignore`, use a build stage if compilers are needed, add a non-root user and use the exec form `CMD`.

## Quick recall

- Small pinned base.
- Build in one stage, ship from another.
- Dependencies before source.
- Exec form.
- Handle `SIGTERM`.
- Non-root.
- No secrets.

Review these after 1, 3, 7, 21 and 60 days:

1. What does `scratch` not include?
2. What does a cache mount do?
3. What exit code means killed?
4. Why is `ADD` risky?
5. Write the two-stage Dockerfile from memory.
6. What broke builds in the left-pad incident?

## Wrapping up and further reading

A good Dockerfile is short and boring: a known base, a cached dependency step, a copied result, a non-root user and the program started directly. Take one Dockerfile you use and check those five.

Further reading:

- [Docker: build best practices](https://docs.docker.com/build/building/best-practices/)
- [Dockerfile reference](https://docs.docker.com/reference/dockerfile/)
- [Docker: cache backends](https://docs.docker.com/build/cache/backends/)
- [Distroless images](https://github.com/GoogleContainerTools/distroless)
- [npm: kik, left-pad and npm](https://blog.npmjs.org/post/141577284765/kik-left-pad-and-npm)
