---
title: "Go for infrastructure: errors, goroutines and context"
date: 2026-12-29
tags: go, concurrency, devops, cli, interview
---

Docker, Kubernetes, Terraform and Prometheus are written in Go. Sooner or later you will read their source, write a controller or be asked in an interview to check a thousand hosts concurrently. Would your code stop cleanly when told to?

The short answer is that Go is a small language with three habits to master for infrastructure work: handle every error as a value, run work in goroutines that you know will finish and pass a context so that it can all be cancelled.

## Why it matters

Platform and SRE roles often ask for Go or Python. Interviewers probe goroutine leaks, channel behaviour, data races and cancellation, because these are what break long running services.

If you know [Python concurrency](../Python/Python-Concurrency-Threads-Processes-and-Asyncio.md), compare as you read. Goroutines can run in parallel on several cores.

## The pieces involved

```mermaid
flowchart LR
    M["Module: go.mod"] --> P["Packages"]
    P --> T["Types and functions"]
    T --> B["One compiled binary"]
```

A module is a project with a version and dependencies. A package is a directory of Go files. Package `main` with a `main` function builds a program.

| Command | What it does |
|---|---|
| `go mod init name` | Start a module |
| `go run .` | Compile and run |
| `go build` | Produce a binary |
| `go test ./...` | Run all tests |
| `go vet ./...` | Report likely mistakes |
| `gofmt -l .` | List badly formatted files |

## Types worth knowing

```go
type Server struct {
    Name string
    Port int
}

func (s Server) Address() string {
    return fmt.Sprintf("%s:%d", s.Name, s.Port)
}
```

- Every variable starts with its **zero value**: `0`, `""`, `false` or `nil`.
- A **slice** is a view of an array. Two slices can share it, so changing one may change the other. `append` may or may not move to a new array.
- A **map** has no fixed iteration order. Writing to a `nil` map panics, and concurrent writes crash the program.
- A method with a pointer receiver, `func (s *Server)`, can change the value. A value receiver works on a copy.
- An **interface** is satisfied automatically by any type with its methods.

A common trap: an interface holding a `nil` pointer is not itself `nil`. Return a plain `nil` when there is no error.

## Errors are values

A function returns an error, and the caller decides what to do.

```go
file, err := os.Open(path)
if err != nil {
    return fmt.Errorf("read config %s: %w", path, err)
}
defer file.Close()
```

- `%w` wraps the cause, so it can still be inspected.
- `errors.Is(err, os.ErrNotExist)` asks whether a particular error is in the chain.
- `errors.As` extracts an error of a particular type.
- Add context that helps: what you were doing and to what.
- Handle an error once: log it or return it, not both.

`panic` is for programming mistakes and impossible states, not for a missing file. A panic in any goroutine that is not recovered there ends the whole program.

`defer` runs a call when the surrounding **function** returns, in reverse order. In a loop, deferred calls pile up until the function ends.

## Goroutines

`go f()` runs `f` concurrently. A goroutine is far cheaper than a thread, and the runtime schedules many onto a few threads.

Two rules:

1. When `main` returns, every goroutine stops, finished or not. So wait for them.
2. Never start one without knowing how it ends.

```go
var group sync.WaitGroup
for _, host := range hosts {
    group.Add(1)
    go func() {
        defer group.Done()
        check(host)
    }()
}
group.Wait()
```

Since Go 1.25, `group.Go(func() { check(host) })` does the `Add` and `Done` for you.

Since Go 1.22, each loop iteration has its own variable. In modules declaring an older version, all the closures could see the last value. Interviewers still ask.

## Channels

A channel passes values between goroutines and synchronises them.

```go
results := make(chan string)      // unbuffered: send waits for a receiver
queue := make(chan string, 10)    // buffered: send waits only when full
```

| Operation | Nil channel | Closed channel | Open channel |
|---|---|---|---|
| Send | Blocks forever | Panics | Sends or waits |
| Receive | Blocks forever | Returns remaining values, then zero values | Receives or waits |
| Close | Panics | Panics | Closes |

- Only the sender closes a channel, and only when no more will be sent.
- `for value := range channel` ends when it is closed and drained.
- `value, ok := <-channel` reports `ok` as false once closed and empty.
- `select` waits on several channel operations and takes one that is ready.

Use channels to hand work over, and a `sync.Mutex` to protect shared state. Neither is always better.

## Data races

A data race is two goroutines touching the same memory at once, with at least one writing and nothing to order them. The result is undefined.

```go
var mutex sync.Mutex
mutex.Lock()
counts[host]++
mutex.Unlock()
```

Run tests with `go test -race`. It finds races that actually happen during the run, so it cannot prove there are none.

## Context

A `context.Context` carries cancellation and deadlines through a call chain.

```go
ctx, cancel := context.WithTimeout(ctx, 2*time.Second)
defer cancel()

request, err := http.NewRequestWithContext(ctx, http.MethodGet, url, nil)
```

- Pass it as the first parameter, named `ctx`. Do not store it in a struct.
- Always call `cancel`, usually with `defer`.
- A child context ends when its parent does.
- Cancellation is cooperative: code must use `ctx`, or check `ctx.Done()`.
- Use `exec.CommandContext` to stop a subprocess.

A goroutine that waits should also watch for cancellation:

```go
select {
case results <- value:
case <-ctx.Done():
    return ctx.Err()
}
```

### Goroutine leaks

A leaked goroutine waits forever: sending with no receiver, receiving from a channel never closed or calling something with no timeout. Each holds memory, and a long running service slowly grows until it fails.

## Building a command line tool

- Parse flags with the `flag` package.
- Put the work in `run(ctx, args, stdout, stderr) int`, which a test can call.
- Catch `SIGINT` and `SIGTERM` with `signal.NotifyContext`, so cancellation flows through `ctx`.
- Exit 0 on success, non-zero on failure, with diagnostics on standard error.
- `os.Exit` skips deferred calls, so call it only at the very end of `main`.
- Cross-compile with `GOOS` and `GOARCH`. With `CGO_ENABLED=0` you get a static binary that suits small containers.

The lab builds such a tool.

## Common mistakes

### Ignoring an error with `_`

The failure appears later, far from its cause.

### Starting goroutines without limit

Use a fixed number of workers.

### Forgetting to wait

The program exits before the work is done.

### Closing from the receiving side

A later send panics.

### Using `context.Background()` deep in the code

It cuts the chain, so the caller can no longer cancel.

### `defer` inside a long loop

Files and connections stay open. Move the body into a function.

## Hands-on lab

Goal: build a concurrent port checker, test it, find a race and see a goroutine leak.

You need Go 1.22 or later. The race detector also needs a C compiler on most systems.

```bash
LAB=$(mktemp -d)
cd "$LAB"
go mod init portcheck
```

### Step 1: the tool

```bash
cat > main.go <<'EOF'
package main

import (
	"context"
	"flag"
	"fmt"
	"io"
	"net"
	"os"
	"os/signal"
	"sync"
	"syscall"
	"time"
)

type Result struct {
	Address string
	Err     error
}

func check(ctx context.Context, address string, timeout time.Duration) error {
	ctx, cancel := context.WithTimeout(ctx, timeout)
	defer cancel()

	var dialer net.Dialer
	conn, err := dialer.DialContext(ctx, "tcp", address)
	if err != nil {
		return fmt.Errorf("check %s: %w", address, err)
	}
	return conn.Close()
}

func checkAll(ctx context.Context, addresses []string, workers int, timeout time.Duration) []Result {
	results := make([]Result, len(addresses))
	jobs := make(chan int)
	var group sync.WaitGroup

	for range workers {
		group.Add(1)
		go func() {
			defer group.Done()
			for i := range jobs {
				// each worker writes only its own element
				results[i] = Result{addresses[i], check(ctx, addresses[i], timeout)}
			}
		}()
	}
	for i := range addresses {
		jobs <- i
	}
	close(jobs)
	group.Wait()
	return results
}

func run(ctx context.Context, args []string, stdout, stderr io.Writer) int {
	flags := flag.NewFlagSet("portcheck", flag.ContinueOnError)
	flags.SetOutput(stderr)
	timeout := flags.Duration("timeout", 2*time.Second, "time allowed for each address")
	workers := flags.Int("workers", 10, "how many checks at once")
	if err := flags.Parse(args); err != nil {
		return 2
	}
	if flags.NArg() == 0 || *workers < 1 || *timeout <= 0 {
		fmt.Fprintln(stderr, "usage: portcheck [-timeout 2s] [-workers 10] host:port ...")
		return 2
	}

	code := 0
	for _, result := range checkAll(ctx, flags.Args(), *workers, *timeout) {
		if result.Err != nil {
			fmt.Fprintf(stdout, "FAIL %v\n", result.Err)
			code = 1
			continue
		}
		fmt.Fprintf(stdout, "OK   %s\n", result.Address)
	}
	return code
}

func main() {
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	code := run(ctx, os.Args[1:], os.Stdout, os.Stderr)
	stop()
	os.Exit(code)
}
EOF
```

### Step 2: tests

```bash
cat > main_test.go <<'EOF'
package main

import (
	"context"
	"errors"
	"io"
	"net"
	"syscall"
	"testing"
	"time"
)

func addresses(t *testing.T) (open, closed string) {
	t.Helper()
	listener, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { listener.Close() })
	other, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	other.Close()
	return listener.Addr().String(), other.Addr().String()
}

func TestCheckAllKeepsOrderAndReportsCause(t *testing.T) {
	open, closed := addresses(t)
	results := checkAll(context.Background(), []string{open, closed}, 2, time.Second)
	if results[0].Err != nil {
		t.Errorf("open port: %v", results[0].Err)
	}
	if !errors.Is(results[1].Err, syscall.ECONNREFUSED) {
		t.Errorf("closed port: got %v", results[1].Err)
	}
}

func TestExitCodes(t *testing.T) {
	open, closed := addresses(t)
	tests := []struct {
		name string
		args []string
		want int
	}{
		{"all open", []string{open}, 0},
		{"one closed", []string{open, closed}, 1},
		{"no addresses", nil, 2},
		{"no workers", []string{"-workers", "0", open}, 2},
	}
	for _, test := range tests {
		t.Run(test.name, func(t *testing.T) {
			got := run(context.Background(), test.args, io.Discard, io.Discard)
			if got != test.want {
				t.Errorf("got %d, want %d", got, test.want)
			}
		})
	}
}

func TestCancelledContextStopsChecks(t *testing.T) {
	open, _ := addresses(t)
	ctx, cancel := context.WithCancel(context.Background())
	cancel()
	results := checkAll(ctx, []string{open}, 1, time.Second)
	if !errors.Is(results[0].Err, context.Canceled) {
		t.Errorf("got %v", results[0].Err)
	}
}
EOF
go vet ./...
go test -race ./...
go build -o portcheck .
./portcheck 127.0.0.1:1
echo "exit $?"
```

Expected: the tests pass, the check fails with "connection refused" and the exit code is 1.

### Step 3: a data race

```bash
mkdir race
cat > race/main.go <<'EOF'
package main

import (
	"fmt"
	"sync"
)

func main() {
	var group sync.WaitGroup
	count := 0
	for range 1000 {
		group.Add(1)
		go func() {
			defer group.Done()
			count++
		}()
	}
	group.Wait()
	fmt.Println(count)
}
EOF
go run ./race
go run -race ./race
```

Expected: the plain run may print less than 1000, or exactly 1000 by luck. The second run reports `WARNING: DATA RACE` with both lines and exits with a failure. Fix it with a mutex or `atomic.Int64`, and run again.

### Step 4: a goroutine leak

```bash
mkdir leak
cat > leak/main.go <<'EOF'
package main

import (
	"fmt"
	"runtime"
	"time"
)

// first returns whichever answer arrives first.
func first(buffer int) int {
	answers := make(chan int, buffer)
	for i := range 10 {
		go func() { answers <- i }()
	}
	return <-answers
}

func main() {
	for _, buffer := range []int{10, 0} {
		for range 100 {
			first(buffer)
		}
		time.Sleep(100 * time.Millisecond)
		fmt.Printf("buffer %2d: %d goroutines\n", buffer, runtime.NumGoroutine())
	}
}
EOF
go run ./leak
```

Expected: 1 goroutine with a buffer of 10, and 901 without. Nine senders in each call wait forever for a receiver that has gone.

### Step 5: a binary for Linux

```bash
CGO_ENABLED=0 GOOS=linux GOARCH=amd64 go build -o portcheck-linux .
file portcheck-linux
```

### Break it

- Run `./portcheck -timeout 30s 10.255.255.1:80` and press Ctrl-C. Where does the cancellation travel?
- Close `jobs` before sending to it, and read the panic.
- Change `checkAll` to use `append` on a shared slice, then run the tests with `-race` and more addresses.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## A real study: data races at Uber

Engineers at Uber [published a study](https://arxiv.org/abs/2204.00764) of running Go's race detector across 46 million lines of code and 2,100 services.

- They found over 2,000 data races.
- Over 1,000 were fixed in six months, by 210 developers.
- They concluded that heavy use of concurrency, together with some language idioms, makes Go programs prone to races.
- Running a dynamic detector at that scale involved trade-offs, because it can be flaky and costly.

The lesson: easy concurrency is also easy to get wrong. Run `-race` in your tests from the start.

## Troubleshooting

| Symptom | Likely cause | What to do |
|---|---|---|
| "all goroutines are asleep - deadlock!" | Everyone is waiting on a channel or lock | Check who sends, receives and closes |
| "concurrent map writes" | Unprotected map | Add a mutex |
| Memory and goroutine count rise | A leak | Take a goroutine profile |
| "send on closed channel" | Receiver or a second sender closed it | One owner closes, after all sends |
| Nil pointer panic | Error not checked | Check before using the result |
| "context deadline exceeded" | The deadline passed somewhere | Find which layer set it |

## At scale

- Expose `net/http/pprof` on a private port only. It gives CPU, memory and goroutine profiles.
- Watch goroutine count, garbage collection and latency.
- Since Go 1.25, the default `GOMAXPROCS` takes a container's CPU limit into account, on Linux. Older versions used the machine's CPUs, which could cause throttling. See [namespaces and cgroups](../../Linux/Namespaces-and-Cgroups-How-Containers-Work.md).
- `GOMEMLIMIT` sets a soft memory limit that makes the garbage collector work harder as it nears.
- On `SIGTERM`, stop taking work, finish what is in flight within a deadline and exit.
- The default `http.Client` has no timeout. Set one.

## Interview questions

Answer each aloud before reading the outlines.

### Core

1. What is a goroutine, and how does it differ from a thread?
2. Buffered and unbuffered channels: what differs?
3. How does Go handle errors?

### Deeper

4. What is a goroutine leak, and how do you find one?
5. When would you use a mutex instead of a channel?
6. What is `context` for?

### Senior and staff

7. A Go service's memory grows for days. How do you investigate?
8. How do you shut down a service without losing requests?

### Live

9. "Check 10,000 addresses with at most 100 at a time, and stop on Ctrl-C."

## Answer outlines

### 1. Goroutine

A function run concurrently, scheduled by the Go runtime onto threads, starting with a small stack that grows. Cheap, not free.

### 2. Buffering

Unbuffered sends wait for a receiver. Buffered sends wait only when full. A buffer is not a fix for missing coordination.

### 3. Errors

Returned values, checked at each step, wrapped with context using `%w` and inspected with `errors.Is` and `errors.As`.

### 4. Leak

A goroutine that can never finish. Watch the count, read the goroutine profile to see where they wait, then add cancellation, buffering or closing.

### 5. Mutex or channel

Mutex for guarding shared state. Channel for passing ownership of work or signalling.

### 6. Context

Cancellation, deadlines and request values across calls. It stops work that nobody wants any more.

### 7. Memory growth

Compare heap and goroutine profiles over time. Look for leaked goroutines, unbounded maps or caches, slices keeping large arrays alive and unclosed response bodies. Set a memory limit, but fix the cause.

### 8. Shutdown

Catch the signal, fail readiness, call the HTTP server's `Shutdown` with a deadline, cancel background work, wait for it, then close connections.

### 9. Live

A fixed number of workers reading a channel, `signal.NotifyContext`, a per-address timeout, results by index or through a channel and an exit code. Explain what happens to the remaining jobs after cancellation.

## Quick recall

- Check and wrap errors.
- Know how every goroutine ends.
- The sender closes.
- Context first, always cancel.
- Run tests with `-race`.
- Bound concurrency.
- Set client timeouts.

Review these after 1, 3, 7, 21 and 60 days:

1. What happens on a send to a closed channel?
2. Why is a `nil` pointer in an interface not `nil`?
3. When does `defer` run?
4. Write a worker pool from memory.
5. How did loop variables change in Go 1.22?
6. What did Uber find?

## Wrapping up and further reading

Good Go for operations is plain: visible errors, bounded workers, a context that reaches every blocking call and tests run with the race detector. Do steps 2 to 4 of the lab, then rewrite `checkAll` without looking.

Further reading:

- [Effective Go](https://go.dev/doc/effective_go)
- [Go blog: contexts](https://go.dev/blog/context)
- [Go blog: pipelines and cancellation](https://go.dev/blog/pipelines)
- [Go blog: working with errors](https://go.dev/blog/go1.13-errors)
- [Go data race detector](https://go.dev/doc/articles/race_detector)
- [A Study of Real-World Data Races in Golang](https://arxiv.org/abs/2204.00764)
