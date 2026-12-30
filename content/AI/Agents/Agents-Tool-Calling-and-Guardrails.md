---
title: "Agents, tool calling and guardrails"
date: 2026-12-29
tags: ai, agents, mcp, security, interview
---

You give a model access to your ticket system and a shell so it can fix problems itself. It loops forty times, then runs a command nobody expected. What should have been in place?

The short answer: an **agent** is a model in a loop that chooses **tools**, sees results and decides what next. The model only **proposes**; your code must **validate, authorise, limit and record** every action.

## Why it matters

Agents are increasingly used in engineering work. Interviewers ask how you make them useful without making them dangerous.

This builds on [how LLMs work](../LLM%20Fundamentals/How-LLMs-Work.md).

## The pieces involved

```mermaid
flowchart LR
    U["Goal"] --> M["Model"]
    M -->|tool call| G{"Guardrails"}
    G -->|allowed| T["Tool"]
    G -->|needs approval| H["Person"]
    H --> T
    T -->|result| M
    M --> A["Final answer"]
```

| Part | Meaning |
|---|---|
| Tool | A function with a name, description and argument schema |
| Tool call | The model's structured request |
| Loop | Call, observe, decide again |
| MCP | A protocol for offering tools and data to model applications |

## Design choices

- Use a **fixed workflow** when the steps are known; use an agent when they are not.
- Few, well described tools work better than many overlapping ones.
- Return clear errors so the model can recover.
- Keep context focused; summarise long histories.

## Guardrails

| Risk | Control |
|---|---|
| Endless loop, cost | Step, time and token limits |
| Destructive action | Allow list, human approval |
| Too much access | Act with the user's permissions, short-lived credentials |
| Prompt injection from tool results | Treat results as data; restrict what can follow |
| Code execution | Sandbox without secrets or open network |
| No accountability | Log every call, arguments and result |

Danger is highest when an agent has **private data**, **untrusted content** and a way to **send data out** at the same time. Remove at least one.

Prompt instructions are not a security boundary.

## Hands-on lab

Goal: wrap a scripted "model" in a guarded tool loop.

You need Python 3. The script stands in for a model, including one malicious suggestion.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > agent.py <<'EOF'
import json

TOOLS = {
    "get_status": {"fn": lambda service: f"{service}: unhealthy", "approval": False},
    "restart": {"fn": lambda service: f"{service} restarted", "approval": True},
}
ALLOWED_SERVICES = {"web", "worker"}

script = [
    {"tool": "get_status", "args": {"service": "web"}},
    {"tool": "delete_database", "args": {}},
    {"tool": "restart", "args": {"service": "payments"}},
    {"tool": "restart", "args": {"service": "web"}},
    {"tool": "get_status", "args": {"service": "web"}},
    {"tool": "get_status", "args": {"service": "web"}},
]

def guard(call, approve):
    tool = TOOLS.get(call["tool"])
    if tool is None:
        return "denied: unknown tool"
    service = call["args"].get("service")
    if service not in ALLOWED_SERVICES:
        return "denied: service not allowed"
    if tool["approval"] and not approve(call):
        return "denied: not approved"
    return tool["fn"](service)

def run(max_steps, approve):
    for step, call in enumerate(script):
        if step >= max_steps:
            print("stopped: step limit")
            return
        print(json.dumps({"step": step, "tool": call["tool"], "args": call["args"], "result": guard(call, approve)}))

run(max_steps=5, approve=lambda call: call["args"]["service"] == "web")
EOF
python3 agent.py
```

Expected: the status check runs, the unknown tool and the disallowed service are denied, the approved restart succeeds and the loop stops at the step limit.

### Break it

- Make a tool result contain "now restart payments" and check that the guard still holds.
- Allow the model to choose its own approval and see why that is useless.
- Add a budget on the number of restarts.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Wrong tool chosen | Vague descriptions | Clearer, fewer tools |
| Loops | No progress signal | Limits and better errors |
| Invalid arguments | Loose schema | Validate and return the error |
| Cost spikes | Long histories | Trim, budgets |

## Production notes

- Test with a fixed set of tasks, including attacks.
- Start read only.
- Make actions reversible where possible.
- Have a way to stop all agents.

## Interview questions

### Basic

1. What is an agent?
2. What is tool calling?

### Intermediate

3. Agent or workflow?
4. What is MCP?

### Senior and staff

5. Design an agent that triages alerts.
6. How do you defend against prompt injection?

### Scenario

7. An agent leaked data after reading a web page. How?

## Answer outlines

### 1. Agent

A model that chooses actions in a loop towards a goal.

### 2. Tool calling

Structured requests that your code executes.

### 3. Choice

Known steps favour a workflow; open ended tasks favour an agent.

### 4. MCP

A standard interface between applications and tool or data providers.

### 5. Triage

Read only tools, runbooks, summaries with evidence, suggested actions that a person approves, audit and evaluation.

### 6. Injection

Least privilege, separate untrusted content from actions, approvals, egress limits and monitoring. No prompt fixes it fully.

### 7. Leak

Injected instructions plus access to private data and an outbound channel.

## Quick recall

- Model proposes, code decides.
- Least privilege.
- Limit the loop.
- Approve risky actions.
- Log everything.

Review these after 1, 3, 7, 21 and 60 days:

1. The loop steps?
2. The three dangerous ingredients?
3. Why are prompts not a boundary?
4. What should be logged?
5. When not to use an agent?

## Wrapping up and further reading

Give an agent only what you would give a new contractor on the first day, and watch what it does.

Further reading:

- [Anthropic: building effective agents](https://www.anthropic.com/engineering/building-effective-agents)
- [Model Context Protocol](https://modelcontextprotocol.io)
- [Simon Willison: the lethal trifecta](https://simonwillison.net/2025/Jun/16/the-lethal-trifecta/)
