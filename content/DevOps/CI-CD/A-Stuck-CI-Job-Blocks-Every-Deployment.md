---
title: "One job stuck in Terminating blocks every deployment"
date: 2027-01-02
tags: devops, ci-cd, sre, oauth, temporal, troubleshooting, interview
---

A team cannot run any pipeline job. One job has been showing `Terminating` for a long time, and while it does, nothing can be deployed to any environment. What do you check, what can you safely change, and how do you know it is really fixed?

The short answer: find out what is actually still running before you touch the job record. If the work has ended and only the record is stale, correct it with a guarded update. Then run a new job yourself, because the stuck record may not be the only fault.

## Why it matters

A deployment system that refuses new work also refuses urgent fixes. Interviewers use this question to see whether you check before you change production data, and whether you stop at the first fix or prove the whole path works.

This builds on [CI pipeline design](Designing-Fast-and-Reliable-CI-Pipelines.md), [queues and delivery semantics](../../Software%20Engineering/Distributed%20Systems/Queues-Streams-and-Delivery-Semantics.md) and [sessions and tokens](../../Security/Identity/Sessions-Tokens-OIDC-and-Access-Control.md).

## The pieces involved

```mermaid
flowchart LR
    U["User"] --> A["CI API"]
    A --> D[("Job database")]
    A --> W["Workflow engine"]
    W --> P["Runner pod"]
    W -->|final status| A
    A -->|refresh token, list branches| R["Repository host"]
```

The API records each job in a database. A workflow engine, such as Temporal, runs the steps and remembers where it got to. The runner pod does the work. At the end, the engine reports the final status back to the API.

Before starting a job, the API also asks the repository host for the branch list, using an OAuth access token. A refresh token is the longer-lived credential that gets a new access token when the old one expires.

`Terminating` here is a state in the application's own database. It is not the Kubernetes pod state with the same name, which has different causes.

## How it works

### How a record goes stale

```mermaid
sequenceDiagram
    participant U as User
    participant A as API and database
    participant W as Workflow engine
    participant P as Runner pod
    U->>A: Stop job
    A->>A: state = terminating
    A->>W: cancel
    W->>P: delete pod
    W--xA: final status is lost
    Note over A: still "terminating"
```

The work has ended, but the database never hears about it. If the system allows only one active job at a time, that single row now blocks everything.

### Check three places before changing anything

| Question | Where to look |
|---|---|
| What does the application believe? | The job row and its last update time |
| Has the workflow ended? | The workflow engine |
| Is anything still running? | The cluster |

```bash
temporal workflow describe --workflow-id <workflow-id>
temporal workflow list --query "WorkflowId = '<workflow-id>'"
temporal workflow show --workflow-id <workflow-id>

kubectl -n <namespace> get jobs,pods -l <job-label>=<job-id>
```

`describe` shows the latest run and its status, `list` shows whether there are other runs, and `show` prints the history, including which steps failed. Check for child workflows too. In the cluster, look for the Kubernetes Job as well as its pods, because a Job can create a new pod.

If anything is still running, the record is not stale. Marking it finished could let a second deployment start on top of the first.

### Correct the record safely

Use a supported action if there is one, such as an admin command or sending the final status again. A direct database edit skips whatever the application normally does when a job ends: releasing locks, updating summaries, sending notifications and clearing caches. That can leave the interface still saying a job is running.

If you must edit the row, follow your approval process, write down the old value and guard the update:

```sql
BEGIN;
SELECT id, state, updated_at FROM <jobs_table> WHERE id = <id> FOR UPDATE;
UPDATE <jobs_table> SET state = 'failed'
 WHERE id = <id> AND state = 'terminating';
-- Expect exactly one row. Otherwise, ROLLBACK.
COMMIT;
```

The names are placeholders. The condition on `state` stops you overwriting a status that changed while you were looking.

### Prove it end to end

Do not stop when the row looks right. Check that the branch list loads, start a job, watch it finish, then push a commit and see that a job is created by itself. If any of these fail, you have another fault.

### When starting a job still fails

Read the API log for the request that failed. A token problem looks like this:

```text
403 Forbidden  (bitbucket.org/site/oauth2/access_token)
error: unauthorized_client
error_description: refresh_token is invalid
```

The API cannot get an access token, so it cannot list branches, so no job can start. The standard OAuth error for a bad refresh token is `invalid_grant`, so read the description and not only the error code.

Reconnecting the repository authorisation gives you a new token. Before you call it fixed, find out why the old one stopped working. Bitbucket Cloud's documentation describes two common reasons:

- Refresh tokens rotate. Each time you use one, the response includes a new one, and the old one stops working shortly after. An application that does not save the new token will fail on a later refresh.
- A refresh token that is not used for three months expires.

Other causes are a user revoking access, and two processes refreshing the same token at once, so one of them holds a retired value.

If the application drops rotated tokens, reconnecting only works until the next refresh.

### Why was the final status lost?

A timeout tells you what happened, not why. With Temporal, check these:

- Is the status update an Activity? Temporal retries a failing Activity by default, until it succeeds or is cancelled. A retry policy or a short overall timeout can limit that.
- Is it run after cancellation? In the Go SDK, an Activity started on a cancelled context does not run, so cleanup needs `workflow.NewDisconnectedContext`.
- Was the error caught and ignored, so the workflow completed anyway?

## Common mistakes

| Wrong | Right | Why |
|---|---|---|
| Editing the row first | Check the workflow and the cluster first | Something may still be running |
| Updating without a condition on state | Guard the update | The state may have moved on |
| Deleting the job row | Close it with a failed state | You lose history and may break references |
| Saying it is fixed after the row changes | Run a job end to end | A second fault may be hiding |
| Treating one log error as the cause of every symptom | Check each symptom separately | Two faults can overlap |
| Only reconnecting after a token error | Find why the token died | It can happen again |

## Hands-on lab

Goal: reproduce a stuck job, fix it safely, then meet a second fault behind it.

You need Python 3, the `sqlite3` command and a shell. It is a small model in one file, not a real CI system or a real OAuth server. In it, a retired refresh token stops working at once. Use the same shell for every step.

### Set up

```bash
cd "$(mktemp -d)"
cat > ci.py <<'EOF'
import os, secrets, sqlite3, sys

db = sqlite3.connect("ci.db", isolation_level=None)

def value(sql):
    row = db.execute(sql).fetchone()
    return row[0] if row else None

def connect():
    token = secrets.token_hex(4)
    db.execute("UPDATE app SET refresh_token=?", (token,))
    db.execute("UPDATE provider SET refresh_token=?", (token,))
    print("repository connected")

def init():
    db.executescript("""
        CREATE TABLE jobs (id INTEGER PRIMARY KEY, state TEXT, workflow TEXT, pod TEXT);
        CREATE TABLE app (refresh_token TEXT);
        CREATE TABLE provider (refresh_token TEXT);
        INSERT INTO app VALUES (NULL);
        INSERT INTO provider VALUES (NULL);
    """)
    connect()

def list_branches():
    # The provider retires a refresh token once it is used.
    if value("SELECT refresh_token FROM app") != value("SELECT refresh_token FROM provider"):
        sys.exit("403 unauthorized_client: refresh_token is invalid")
    new = secrets.token_hex(4)
    db.execute("UPDATE provider SET refresh_token=?", (new,))
    if os.environ.get("SAVE_TOKEN") == "1":
        db.execute("UPDATE app SET refresh_token=?", (new,))

def start():
    blocker = value("SELECT id FROM jobs WHERE state IN ('running','terminating')")
    if blocker:
        sys.exit(f"refused: job {blocker} is still active")
    list_branches()
    job = db.execute("INSERT INTO jobs (state, workflow, pod) VALUES ('running','running','running')").lastrowid
    print(f"job {job} started")

def callback(job, result):
    changed = db.execute("UPDATE jobs SET state=? WHERE id=? AND state IN ('running','terminating')",
                         (result, job)).rowcount
    print(f"job {job} -> {result}" if changed else f"ignored: job {job} is already closed")

def stop(job):
    db.execute("UPDATE jobs SET state='terminating' WHERE id=?", (job,))
    db.execute("UPDATE jobs SET workflow='completed', pod='deleted' WHERE id=?", (job,))
    if os.environ.get("LOSE_CALLBACK") == "1":
        print("final status callback timed out")
    else:
        callback(job, "stopped")

def reconcile():
    for job, workflow, pod in db.execute("SELECT id, workflow, pod FROM jobs WHERE state='terminating'").fetchall():
        if workflow == "completed" and pod == "deleted":
            callback(job, "failed")
        else:
            print(f"leaving job {job}: still running")

def show():
    for row in db.execute("SELECT * FROM jobs"):
        print(row)

command, *args = sys.argv[1:]
globals()[command](*args)
EOF
python3 ci.py init
```

### Steps

1. Start a job, stop it while the final status is lost, and try to start another.

```bash
python3 ci.py start
LOSE_CALLBACK=1 python3 ci.py stop 1
python3 ci.py start
```

Expected: `refused: job 1 is still active`.

2. Compare what the application believes with what is running.

```bash
python3 ci.py show
```

Expected: the state is `terminating`, but the workflow is `completed` and the pod `deleted`.

3. Correct the record with a guarded update, then try again.

```bash
sqlite3 ci.db "UPDATE jobs SET state='failed' WHERE id=1 AND state='terminating' AND workflow='completed' AND pod='deleted'; SELECT changes();"
python3 ci.py start
```

Expected: `1` row changed, then `refresh_token is invalid`. The first fault hid a second one: job 1 used the token and the application did not save the new one.

4. Reconnect, and see that this is not a lasting fix.

```bash
python3 ci.py connect
python3 ci.py start
python3 ci.py stop 2
python3 ci.py start
```

Expected: one job starts, then the token is invalid again.

### Fix

Save the rotated token, reconnect once and run two jobs in a row:

```bash
export SAVE_TOKEN=1
python3 ci.py connect
python3 ci.py start
python3 ci.py stop 3
python3 ci.py start
```

Expected: both jobs start. Now lose a callback again and let a reconciler, a task that compares records with reality, repair it:

```bash
LOSE_CALLBACK=1 python3 ci.py stop 4
python3 ci.py reconcile
```

Expected: `job 4 -> failed`.

### Break it

Send a late success for a closed job. Then ask the reconciler to handle a job whose pod is still running:

```bash
python3 ci.py callback 4 succeeded
python3 ci.py start
sqlite3 ci.db "UPDATE jobs SET state='terminating' WHERE id=5"
python3 ci.py reconcile
```

Expected: the late callback is ignored, and the reconciler leaves job 5 alone. Remove the state condition in `callback` and repeat, to see a late message rewrite history.

### Clean up

```bash
rm -f ci.py ci.db
unset SAVE_TOKEN
```

## A practice scenario

This story is built for practice, and its ending is made up.

A team stops a job, and it stays in `Terminating`. No new job can be created. You find that the workflow has completed and the pod is gone, so you correct the record.

The clue that you are not finished is that starting a job still fails. The API log shows that the repository host rejects the refresh token.

The fix has two parts: reconnect the authorisation, and make sure every new refresh token is saved. You then start a job and push a commit to prove both paths work, and add a reconciler so that one lost message cannot block the team again.

The lesson is that a fixed record is not a fixed service.

## Troubleshooting

| Symptom | Likely cause | What to check |
|---|---|---|
| Job stays `terminating`, nothing running | Lost final status | Workflow history, API logs |
| Job stays `terminating`, pod still there | Cancellation not finished | Pod events, finalizers, node health |
| Start button disabled | Branch list cannot load | API log for the branch request |
| `refresh_token is invalid` | Rotated, expired or revoked token | Whether new tokens are saved, last successful refresh |
| Interface shows running after the fix | Cache, second record or skipped clean-up | What else the application updates when a job ends |
| Push creates no job | Webhook, token or the active-job lock | Webhook delivery history, API logs |

## At scale

- Make the final status update safe to repeat, and retry it until it arrives.
- Run a reconciler that closes jobs only when the workflow has ended and nothing is running.
- Alert when a job stays in a passing state, such as `terminating`, for too long.
- Give the active-job lock an owner and a way to expire safely.
- Save rotated tokens in one place, and let only one process refresh at a time.
- Alert on failed refreshes and show the user "reconnect your repository" instead of "unknown error".

The trade-off: a reconciler that acts too eagerly can allow two deployments at once. Make it require positive proof that the work ended, and report what it cannot decide.

## Interview questions

### Core

1. What is the difference between stored state and real state in a job system?
2. What is a refresh token?

### Intermediate

3. Why should a status update be safe to repeat?
4. What does refresh token rotation change for a client?

### Senior

5. A pipeline job is stuck in `Terminating` and blocks every deployment, and there is more than one fault. What do you check, what do you change, why is it safe and what would you do differently?
6. Would you edit the production database? Under what conditions?
7. Design the reconciler.

Follow-ups: How do you know nothing is still running? What if the update changes no rows? How would you detect this before a user does?

## Answer outlines

### 1. Stored and real state

The database is the application's belief. The engine and the cluster show what is happening.

### 2. Refresh token

A longer-lived credential that obtains new access tokens without asking the user again.

### 3. Repeatable updates

Messages get lost and resent. A repeat or a late message must not change a finished job.

### 4. Rotation

Every refresh returns a new refresh token. Store it before the old one stops working, and do not refresh in parallel.

### 5. The incident

Check the record, workflow and cluster. Correct only a proven stale record, with a guard. Test start and push. If it fails, read the logs for that request and fix the second fault. Then add retries, a reconciler and alerts.

### 6. Editing production

Only when no supported path exists, after proof that nothing is running, with approval, a record of the old value, a guarded transaction and an end-to-end check.

### 7. Reconciler

Find jobs in a passing state beyond a limit, ask the engine and cluster, close only on proof, make the update conditional and alert on anything unclear.

## Quick recall

- Prove it has stopped before you mark it stopped.
- Guard every state change.
- A database edit skips application logic.
- Test the whole path.
- Rotated tokens must be saved.

Review after 1, 3, 7, 21 and 60 days:

1. Which three places do you check?
2. Why add `AND state = 'terminating'`?
3. What can a direct edit skip?
4. Why can reconnecting be only a temporary fix?
5. When must a reconciler do nothing?

## Wrapping up and further reading

Check before you change, change as little as you can, and do not believe a fix until the thing the user wanted to do works.

Further reading:

- [Bitbucket Cloud: OAuth 2.0 and refresh tokens](https://developer.atlassian.com/cloud/bitbucket/rest/intro/)
- [Temporal: retry policies](https://docs.temporal.io/encyclopedia/retry-policies)
- [Temporal: cancellation in the Go SDK](https://docs.temporal.io/develop/go/workflows/cancellation)
- [Temporal CLI: workflow commands](https://docs.temporal.io/cli/workflow)
- [RFC 6749: OAuth 2.0 error codes](https://www.rfc-editor.org/rfc/rfc6749#section-5.2)
