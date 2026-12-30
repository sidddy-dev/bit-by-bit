---
title: "Terraform state: drift, import and safe refactoring"
date: 2026-12-29
tags: terraform, iac, state, interview
---

You rename a resource block to something clearer. The plan proposes to destroy the database and create a new one. Nothing about the real database changed, so why?

The short answer: Terraform matches code to real resources by **address**, recorded in state. Change the address without telling it, and it sees one resource gone and another new. `moved`, `import` and `removed` blocks change the mapping without touching the infrastructure.

## Why it matters

State problems are the most dangerous part of Terraform. Interviewers ask about locking, drift, adopting existing resources and splitting a large state.

Start with [the fundamentals](Terraform-Fundamentals.md) for plans.

## The pieces involved

```mermaid
flowchart LR
    C["Code: address"] <--> S[("State: address to real ID")]
    S <--> R["Real resource"]
```

| Situation | Meaning |
|---|---|
| Drift | Reality changed outside Terraform |
| Import | A real resource gets an address |
| Move | An address changes, the resource does not |
| Remove | Terraform forgets a resource without destroying it |

## Remote backends and locking

By default state is a local file, which a team cannot share safely. A **backend** keeps it in shared storage, such as S3, Google Cloud Storage, Azure Storage or HCP Terraform.

```hcl
terraform {
  backend "s3" {
    bucket       = "example-tfstate"
    key          = "prod/network/terraform.tfstate"
    region       = "ap-south-1"
    encrypt      = true
    use_lockfile = true
  }
}
```

**Locking** lets only one run change the state at a time. `use_lockfile` locks in S3 itself in current Terraform versions; older setups use a DynamoDB table. Run `terraform init -migrate-state` to move existing state into a new backend.

## Drift

`plan` refreshes and shows differences. `plan -refresh-only` shows only what changed in reality, and applying it updates state without changing resources. Then decide: put reality back to the code, or update the code to match. Run scheduled plans to find drift early.

## Import

```hcl
import {
  to = aws_s3_bucket.assets
  id = "my-existing-bucket"
}
```

Write the matching resource block, plan and adjust until the plan shows no unwanted changes. `terraform plan -generate-config-out=generated.tf` can draft the block for review.

## Moving and removing

```hcl
moved {
  from = aws_db_instance.db
  to   = aws_db_instance.orders
}

removed {
  from = aws_instance.old
  lifecycle {
    destroy = false
  }
}
```

These blocks are reviewed in pull requests and apply to every environment, which is safer than running `terraform state mv` by hand.

## Splitting and recovering state

- Split by environment and by how risky a change is: network, data, applications.
- Share values between states through outputs or a parameter store.
- Keep **versioning** on the state bucket so you can recover an earlier copy.
- Use `force-unlock` only after confirming that no run is active.

## Secrets

State can hold passwords and keys in plain text, even when a value is marked sensitive, which only hides it from output. Restrict and encrypt it. Newer Terraform versions offer **ephemeral** values that are not stored, where the provider supports them.

## Hands-on lab

Goal: rename safely, forget without destroying and see what state holds.

You need Terraform 1.7 or newer. It uses only the built-in `terraform_data` resource.

```bash
LAB=$(mktemp -d)
cd "$LAB"
write() { cat > main.tf; }
plan() { terraform plan -no-color | grep -E '^ +# |^Plan:|^No changes'; }

write <<'EOF'
resource "terraform_data" "db" {
  input = sensitive("s3cr3t-password")
}
EOF
terraform init -input=false > /dev/null
terraform apply -auto-approve -no-color | grep '^Apply'
echo "--- the secret is in the state file"
grep -c 's3cr3t-password' terraform.tfstate

write <<'EOF'
resource "terraform_data" "orders_db" {
  input = sensitive("s3cr3t-password")
}
EOF
echo "--- rename without a moved block"
plan

cat >> main.tf <<'EOF'
moved {
  from = terraform_data.db
  to   = terraform_data.orders_db
}
EOF
echo "--- rename with a moved block"
plan
terraform apply -auto-approve -no-color | grep '^Apply'

write <<'EOF'
removed {
  from = terraform_data.orders_db
  lifecycle {
    destroy = false
  }
}
EOF
echo "--- forget it, keep the resource"
plan
terraform apply -auto-approve -no-color | grep '^Apply'
echo "resources left in state: $(terraform state list | wc -l | tr -d ' ')"
```

Expected: the secret appears in the state file. Without `moved`, the plan destroys one and adds one. With it, there is nothing to add or destroy. The `removed` block drops the resource from state without destroying anything.

### Break it

- Delete the state file and plan, and explain what Terraform now believes.
- Use `terraform import` to bring a `terraform_data` resource back.
- Point the `moved` block at the wrong address and read the result.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Error acquiring the state lock | Another run, or one that crashed | Check, then `force-unlock` |
| Resource already exists | Created outside this state | `import` |
| Planned destroy after refactor | Address changed | `moved` block |
| Changes reverted by every apply | Someone edits by hand | Fix the process |
| State lost | No versioning | Restore, or import everything again |

## Production notes

- Only the pipeline applies to production.
- Back up and version state; limit who can read it.
- Review every destroy and replacement.
- Keep states small enough to plan quickly.

## Interview questions

### Basic

1. Why does Terraform need state?
2. What is drift?

### Intermediate

3. How do you adopt an existing resource?
4. How do you rename without recreating?

### Senior and staff

5. How would you split one huge state?
6. How do you protect secrets in state?

### Scenario

7. The state file was deleted. What now?

## Answer outlines

### 1. State

To map configuration to real resources and track what it manages.

### 2. Drift

Real infrastructure no longer matching what Terraform recorded or the code says.

### 3. Adopt

Write the block, import and reconcile until the plan is clean.

### 4. Rename

A `moved` block.

### 5. Split

Choose boundaries, freeze changes, move resources with `removed` and `import` blocks, verify empty plans and connect through outputs.

### 6. Secrets

Encrypted backend, strict access, avoid putting secrets in resources where possible and use ephemeral values.

### 7. Deleted

Stop applies, restore a previous version from the backend; if none, import resources one by one and verify.

## Quick recall

- Address maps code to reality.
- `moved` renames.
- `import` adopts.
- `removed` forgets.
- State holds secrets.

Review these after 1, 3, 7, 21 and 60 days:

1. What does `-refresh-only` do?
2. Why did the rename plan a destroy?
3. Does `sensitive` encrypt state?
4. When is `force-unlock` safe?
5. Why split state?

## Wrapping up and further reading

Before any refactor, the goal is a plan with nothing to destroy. Do not apply until you have it.

Further reading:

- [Terraform: import blocks](https://developer.hashicorp.com/terraform/language/import)
- [Terraform: moved blocks](https://developer.hashicorp.com/terraform/language/modules/develop/refactoring)
- [Terraform: removing resources](https://developer.hashicorp.com/terraform/language/resources/syntax#removing-resources)
- [Terraform: sensitive data in state](https://developer.hashicorp.com/terraform/language/state/sensitive-data)
