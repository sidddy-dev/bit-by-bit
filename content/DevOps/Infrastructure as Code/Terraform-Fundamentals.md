---
title: "Terraform fundamentals"
date: 2026-12-29
tags: terraform, iac, devops, interview
---

Someone built the production network by clicking through a console. Now you need an identical one for testing, and nobody remembers the settings. And when you change one value, how do you know in advance whether a resource will be edited or destroyed and recreated?

The short answer: with **Terraform** you describe the resources you want in files, **plan** shows what would change and **apply** makes it so. Terraform works out the order from how resources refer to each other.

## Why it matters

Terraform is the most common infrastructure as code tool in platform interviews. Expect questions about the plan, dependencies, state and destructive changes.

For state in particular, see [state, drift and import](State-Drift-Import-and-Refactoring.md).

## The pieces involved

```mermaid
flowchart LR
    C["Configuration"] --> T["Terraform"]
    S[("State")] --> T
    T -->|provider| A["Real APIs"]
```

| Piece | Meaning |
|---|---|
| Provider | Plugin that talks to an API, such as AWS or Kubernetes |
| Resource | Something Terraform creates and manages |
| Data source | Something Terraform only reads |
| Variable, output | Inputs and results |
| State | Terraform's record of what it manages |

## The workflow

1. `init` downloads providers and sets up the backend.
2. `plan` compares configuration, state and reality.
3. `apply` carries out the plan.
4. `destroy` removes what is managed.

Save the plan with `-out` and apply that file, so what was reviewed is what runs.

### Reading a plan

| Symbol | Meaning |
|---|---|
| `+` | Create |
| `~` | Change in place |
| `-` | Destroy |
| `-/+` | Replace: destroy then create |

Look for `forces replacement`. Replacing a database means losing it unless you have a plan for the data.

### Dependencies

Referring to `aws_vpc.main.id` in a subnet creates a dependency. Terraform builds a **graph** and works on independent resources in parallel. Use `depends_on` only for hidden dependencies that no reference expresses.

### Repeating resources

`count` numbers copies, so removing one from the middle shifts the rest. `for_each` uses keys, which stay stable. Prefer `for_each`.

### Guarding resources

```hcl
lifecycle {
  prevent_destroy       = true
  create_before_destroy = true
  ignore_changes        = [tags]
}
```

Use these deliberately; `ignore_changes` can hide real drift.

Pin provider versions and commit `.terraform.lock.hcl`, so everyone uses the same builds.

## Hands-on lab

Goal: read create, change and replace in real plans.

You need Terraform and internet access to download one provider. It only writes local files.

```bash
LAB=$(mktemp -d)
cd "$LAB"
cat > main.tf <<'EOF'
terraform {
  required_providers {
    local = {
      source  = "hashicorp/local"
      version = "~> 2.5"
    }
  }
}

variable "greeting" {
  type    = string
  default = "hello"
}

variable "owner" {
  type    = string
  default = "team-a"
}

resource "terraform_data" "settings" {
  input = var.owner
}

resource "local_file" "site" {
  for_each = toset(["blog", "docs"])
  filename = "${path.module}/out/${each.key}.txt"
  content  = "${var.greeting} from ${each.key}\n"
}

resource "local_file" "index" {
  filename = "${path.module}/out/index.txt"
  content  = join("\n", sort([for f in local_file.site : f.filename]))
}
EOF
terraform init -input=false > /dev/null
echo "--- first plan"
terraform plan -no-color | grep -E '^ +# |^Plan:'
terraform apply -auto-approve -no-color | grep '^Apply'
echo "--- nothing changed"
terraform plan -no-color | grep 'No changes'
echo "--- change the owner"
terraform plan -no-color -var owner=team-b | grep -E '^ +# |^Plan:'
echo "--- change the greeting"
terraform plan -no-color -var greeting=hi | grep -E '^ +# |^Plan:|forces replacement'
echo "--- someone edits a file by hand"
echo "edited" > out/blog.txt
terraform plan -no-color | grep -E '^ +# |^Plan:'
echo "--- dependency graph"
terraform graph | grep -- '->'
```

Expected: the first plan creates four resources. Changing the owner updates one in place. Changing the greeting replaces both site files, because their content cannot be edited in place. After the manual edit, Terraform proposes to create the file again: the provider treats a changed file as gone. The graph shows `index` depending on `site`.

### Break it

- Switch `for_each` to `count` over a list, remove the first item and read the plan.
- Add `prevent_destroy` to the sites and try changing the greeting.
- Delete `terraform.tfstate` and plan again.

### Clean up

```bash
terraform destroy -auto-approve -no-color | grep '^Destroy'
cd /
rm -rf "$LAB"
```

## Troubleshooting

| Symptom | Likely cause | Check |
|---|---|---|
| `Cycle` error | Resources depend on each other | `terraform graph` |
| Unexpected replacement | An argument that cannot change in place | Line marked in the plan |
| Invalid `for_each` | Keys unknown until apply | Use values known at plan time |
| Changes on every plan | Provider normalises a value | Match the API's form |
| Lock file errors | Different platform or version | `terraform providers lock` |

## Production notes

- Run plan on every pull request and apply from a pipeline.
- Keep state remote, locked and encrypted.
- Keep secrets out of code, and remember that state may hold them.
- Split large configurations to limit the effect of a mistake.
- Give the pipeline only the permissions it needs.

## Interview questions

### Basic

1. What does `plan` do?
2. Resource or data source?

### Intermediate

3. How does Terraform order operations?
4. `count` or `for_each`?

### Senior and staff

5. How do you stop an apply from destroying a database?
6. How would you structure Terraform for 20 teams?

### Scenario

7. A plan wants to replace a resource you did not change. Why?

## Answer outlines

### 1. Plan

Shows the actions needed to make reality match the configuration.

### 2. Difference

Managed against only read.

### 3. Order

A dependency graph built from references.

### 4. Repetition

`for_each` for stable identity.

### 5. Protection

`prevent_destroy`, deletion protection in the cloud, policy checks on plans, review and backups.

### 6. Twenty teams

Versioned modules, separate state per team and environment, shared pipeline with policy, clear ownership and least privilege.

### 7. Replacement

A provider upgrade, drift, a changed data source value or computed input. Read the marked attribute before applying.

## Quick recall

- Init, plan, apply.
- References make the graph.
- `-/+` is destructive.
- `for_each` over `count`.
- Pin versions.

Review these after 1, 3, 7, 21 and 60 days:

1. What are the plan symbols?
2. When do you need `depends_on`?
3. What goes wrong with `count`?
4. What does the lock file pin?
5. Why save the plan?

## Wrapping up and further reading

Read every plan as if it could delete something, because one day it will try.

Further reading:

- [Terraform: how Terraform works](https://developer.hashicorp.com/terraform/intro)
- [Terraform: the plan command](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [Terraform: for_each](https://developer.hashicorp.com/terraform/language/meta-arguments/for_each)
- [Terraform: dependency lock file](https://developer.hashicorp.com/terraform/language/files/dependency-lock)
