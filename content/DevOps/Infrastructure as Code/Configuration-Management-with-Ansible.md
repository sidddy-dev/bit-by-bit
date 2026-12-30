---
title: "Configuration management and Ansible"
date: 2026-12-29
tags: ansible, iac, configuration-management, interview
---

Fifty servers were set up at different times by different people. One rejects connections, and nobody can say how it differs from the others. How do you make machines match a written description and stay that way?

The short answer: **configuration management** describes the desired state of a machine and applies it repeatedly without side effects. The alternative, **immutable infrastructure**, never changes a running machine: it builds a new image and replaces it.

## Why it matters

Interviewers compare these approaches and probe idempotency. Plenty of real estates still use both.

This builds on [Terraform fundamentals](Terraform-Fundamentals.md), which creates the machines that configuration tools then set up.

## The pieces involved

```mermaid
flowchart LR
    R["Repository: playbooks"] --> C["Control machine"]
    I["Inventory"] --> C
    C -->|SSH, no agent| S1["Server"]
    C -->|SSH, no agent| S2["Server"]
```

| Ansible piece | Meaning |
|---|---|
| Inventory | The hosts and their groups |
| Module | A unit of work, such as install or copy |
| Task | One module call |
| Playbook | Tasks applied to hosts |
| Role | Reusable bundle of tasks, files and defaults |
| Handler | Runs only when notified of a change |

### Idempotency

Running the same playbook twice should change nothing the second time. Modules check the current state first. `shell` and `command` do not, so guard them with `creates`, `removes` or `changed_when`.

`--check` previews changes and `--diff` shows them, though not every module supports it fully.

### Push or pull

Ansible usually **pushes** from a control machine. Puppet and Chef run agents that **pull** on a schedule and so correct drift continuously.

## Mutable or immutable

| | Mutable | Immutable |
|---|---|---|
| Change | Update in place | Build an image, replace |
| Drift | Accumulates | Very little |
| Rollback | Reverse the change | Deploy the previous image |
| Speed of a small fix | Fast | Build and roll out |
| Suits | Long lived servers, devices | Cloud fleets and containers |

Many teams use configuration tools **to build images**, then deploy them immutably.

Keep secrets encrypted, for example with Ansible Vault or an external store.

## Hands-on lab

Goal: see idempotency, a handler and the problem with shell commands.

You need Python 3 and access to install packages. Ansible runs against your own machine and writes only inside a temporary directory.

```bash
LAB=$(mktemp -d)
cd "$LAB"
python3 -m venv venv
./venv/bin/pip install -q ansible-core
cat > site.yml <<'EOF'
- hosts: localhost
  connection: local
  gather_facts: false
  vars:
    app_port: 8080
  tasks:
    - name: config directory exists
      ansible.builtin.file:
        path: "{{ playbook_dir }}/etc"
        state: directory
        mode: "0755"

    - name: config file has the port
      ansible.builtin.copy:
        dest: "{{ playbook_dir }}/etc/app.conf"
        content: "port={{ app_port }}\n"
        mode: "0644"
      notify: restart app

    - name: a shell command that is not idempotent
      ansible.builtin.shell: echo started >> "{{ playbook_dir }}/etc/history.log"

  handlers:
    - name: restart app
      ansible.builtin.debug:
        msg: restarting because the config changed
EOF
export PYTHONWARNINGS=ignore ANSIBLE_PYTHON_INTERPRETER=auto_silent
run() { ./venv/bin/ansible-playbook -i localhost, site.yml "$@" | grep -E '^(TASK|RUNNING|changed|ok:|[-+]port)|restarting|ok=' ; }
echo "=== first run"; run
echo "=== second run"; run
echo "=== preview a new port"; run --check --diff -e app_port=9090
echo "history lines: $(wc -l < etc/history.log | tr -d ' ')"
```

Expected: the first run changes three things and runs the handler. The second run leaves the directory and file alone and does not run the handler, but the shell task reports a change again and `history.log` now has two lines. The preview shows `port=8080` becoming `port=9090` without writing it, and skips the shell task.

### Break it

- Add `args: {creates: "{{ playbook_dir }}/etc/history.log"}` to the shell task and run twice.
- Edit `etc/app.conf` by hand and run the playbook again.
- Put an invalid value in the file and add a `validate` step to the copy task.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Troubleshooting

| Symptom | Likely cause | Check |
|---|---|---|
| Unreachable host | SSH, user or inventory | `ansible -m ping`, `-vvv` |
| Always "changed" | Command or generated content | Make the task conditional |
| Handler did not run | No change, or an earlier failure | Task results |
| Wrong variable value | Precedence | Where each value is defined |
| Slow runs | Many hosts, facts, few forks | Disable facts, raise forks |

## Production notes

- Roll out in batches with `serial` and stop on failure.
- Test roles before use.
- Pin collection and tool versions.
- Limit who can run against production.
- Log every run.

## Interview questions

### Basic

1. What does idempotent mean?
2. Agent or agentless?

### Intermediate

3. What is a handler?
4. Terraform or Ansible?

### Senior and staff

5. Mutable or immutable for a large fleet?
6. How do you patch 5,000 servers for a critical flaw?

### Scenario

7. A playbook run broke half the fleet. What do you change?

## Answer outlines

### 1. Idempotent

Applying it again leaves the same result.

### 2. Model

Agentless is simple to start; agents enforce continuously.

### 3. Handler

A task triggered once by changes, such as a service restart.

### 4. Tools

Terraform for provisioning resources through APIs; Ansible for configuring what runs inside machines. They overlap.

### 5. Choice

Immutable where replacement is easy, mutable where state or hardware makes it hard, with clear reasons.

### 6. Patching

Inventory, prioritise exposed systems, test, roll in batches with health checks, verify the version and track exceptions.

### 7. Blast radius

Batches, a failure threshold, canary hosts, check mode, review and a way to roll back.

## Quick recall

- Desired state, applied repeatedly.
- Modules check; shell does not.
- Handlers run on change.
- Immutable replaces.
- Roll out in batches.

Review these after 1, 3, 7, 21 and 60 days:

1. How do you make a shell task idempotent?
2. When do handlers run?
3. What does `--check` not guarantee?
4. Two benefits of immutable servers?
5. How do you limit a bad run?

## Wrapping up and further reading

Run it twice. If the second run changes something, find out why before trusting it.

Further reading:

- [Ansible: getting started](https://docs.ansible.com/ansible/latest/getting_started/index.html)
- [Ansible: playbooks](https://docs.ansible.com/ansible/latest/playbook_guide/playbooks_intro.html)
- [Ansible: check mode and diff mode](https://docs.ansible.com/ansible/latest/playbook_guide/playbooks_checkmode.html)
- [HashiCorp Packer documentation](https://developer.hashicorp.com/packer/docs)
