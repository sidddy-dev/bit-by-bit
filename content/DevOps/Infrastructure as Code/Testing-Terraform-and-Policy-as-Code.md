---
title: "Testing Terraform and policy as code"
date: 2026-12-29
tags: terraform, iac, testing, policy, interview
---

A reviewer approves a change that opens a database to the internet. It was one line among three hundred in a plan. How do you catch that without relying on someone's attention?

The short answer: check in layers. **Format and validate** for syntax, **static scanners** for risky settings, **tests** for module behaviour and **policy as code** that evaluates the plan and blocks what your organisation forbids.

## Why it matters

Platform teams let many people change infrastructure. Interviewers ask how you make that safe without reviewing everything by hand.

This builds on [modules](Terraform-Modules-and-Environments.md) and [state and plans](State-Drift-Import-and-Refactoring.md).

## The pieces involved

```mermaid
flowchart LR
    A["fmt and validate"] --> B["Static scan"]
    B --> C["Tests"]
    C --> D["Plan"]
    D --> E["Policy on the plan"]
    E --> F["Review and apply"]
    F --> G["Drift and cloud checks"]
```

| Layer | Tools | Catches |
|---|---|---|
| Syntax | `terraform fmt`, `validate` | Mistakes in the language |
| Static | Checkov, Trivy, TFLint | Known risky settings, lint |
| Tests | `terraform test`, Terratest | Module behaving wrongly |
| Policy | OPA with Conftest, Sentinel | Breaking your rules |
| Runtime | Cloud configuration rules | Changes made outside code |

### Tests

`terraform test` runs `.tftest.hcl` files with assertions. A `run` block can use `command = plan` for fast checks, or apply real resources and destroy them after. Mock providers avoid real cloud calls. **Terratest** is a Go library that deploys and then probes the result.

### Policy on the plan

The plan can be exported as JSON with `terraform show -json`. It lists every change with its before and after values, so a rule can say "no public buckets" or "no database deletion" for any module.

Decide which rules **block** and which only **warn**, and have a reviewed way to grant exceptions.

## Hands-on lab

Goal: write a module test and a policy that blocks a destructive plan.

You need Terraform and Python 3. Real teams would write the policy in OPA or Sentinel; Python keeps the idea visible.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > main.tf <<'EOF'
variable "port" {
  type    = number
  default = 443
  validation {
    condition     = var.port != 22
    error_message = "Port 22 must not be opened."
  }
}

variable "databases" {
  type    = set(string)
  default = ["orders"]
}

resource "terraform_data" "database" {
  for_each = var.databases
  input    = each.key
}

output "rule" {
  value = "allow tcp/${var.port}"
}
EOF
cat > rules.tftest.hcl <<'EOF'
run "default_port_is_https" {
  command = plan
  assert {
    condition     = output.rule == "allow tcp/443"
    error_message = "the default rule must allow only 443"
  }
}

run "ssh_is_refused" {
  command = plan
  variables {
    port = 22
  }
  expect_failures = [var.port]
}
EOF
cat > policy.py <<'EOF'
import json, sys

bad = [c["address"] for c in json.load(sys.stdin).get("resource_changes", [])
       if "delete" in c["change"]["actions"]]
if bad:
    print("POLICY FAILED, would delete:", ", ".join(bad))
    sys.exit(1)
print("policy passed")
EOF

terraform init -input=false > /dev/null
terraform test -no-color

terraform apply -auto-approve -no-color | grep '^Apply'
check() {
  terraform plan -out=tfplan "$@" > /dev/null
  terraform show -json tfplan | python3 policy.py || echo "pipeline stops here"
}
echo "--- adding a database"
check -var 'databases=["orders","users"]'
echo "--- removing a database"
check -var 'databases=["users"]'
```

Expected: both tests pass, including the one that expects port 22 to be refused. Adding a database passes the policy. The plan that removes `orders` fails it.

### Break it

- Change the default port and watch the first test fail.
- Allow deletions only when an environment variable approves them, and think about who can set it.
- Extend the rule to block replacements, and check that `delete` already appears in their actions.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Too many scanner findings | Everything enabled at once | Start with severe ones, baseline the rest |
| Tests are slow and costly | Real resources everywhere | Plan tests and mocks, few real tests |
| Policy passes risky change | Values unknown at plan time | Fail closed or check after apply |
| Teams bypass checks | Slow or noisy rules | Clear messages, exceptions, ownership |

## Production notes

- Run the checks in the pipeline, not only on laptops.
- Apply exactly the plan that was checked.
- Protect the policy repository.
- Clean up test resources, and use a separate account for them.
- Measure how often rules are overridden.

## Interview questions

### Basic

1. What does `terraform validate` check?
2. What is policy as code?

### Intermediate

3. Unit or integration tests for infrastructure?
4. Why check the plan and not only the code?

### Senior and staff

5. Design guardrails for 200 engineers.
6. How do you roll out a new blocking rule?

### Scenario

7. A public resource reached production despite the checks. What do you do?

## Answer outlines

### 1. Validate

That the configuration is well formed and consistent, not that it is safe.

### 2. Policy

Rules written as code and enforced automatically.

### 3. Tests

Many fast plan tests and a few that build real things.

### 4. Plan

It shows real values and actions, including what modules produce and what will be destroyed.

### 5. Guardrails

Good modules by default, pipeline checks, organisation-level denies, least privilege, exceptions with expiry and drift detection.

### 6. Rollout

Warn first, fix existing cases, announce, then block.

### 7. Escape

Close the exposure, find which layer should have caught it, add a test case and a cloud-side control.

## Quick recall

- Layers, not one check.
- Test behaviour.
- Policy reads the plan.
- Warn before blocking.
- Guard at the cloud too.

Review these after 1, 3, 7, 21 and 60 days:

1. What does each layer catch?
2. What is `expect_failures` for?
3. How do you export a plan?
4. Why can policy miss unknown values?
5. Who can grant exceptions?

## Wrapping up and further reading

Automate the rules people would otherwise have to remember, and make the failure message say how to fix it.

Further reading:

- [Terraform: tests](https://developer.hashicorp.com/terraform/language/tests)
- [Terraform: JSON output format](https://developer.hashicorp.com/terraform/internals/json-format)
- [Open Policy Agent: Terraform](https://www.openpolicyagent.org/docs/terraform)
- [Checkov documentation](https://www.checkov.io/1.Welcome/What%20is%20Checkov.html)
