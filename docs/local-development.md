# Local development

## Prerequisites

Use the devcontainer, or install Python 3.11, uv, Docker, Node.js 22 and Terraform.

## Setup

```bash
make setup
cp .env.example .env
export $(grep -v '^#' .env | xargs)
make source-up
uv run odcs-control scenarios reset
uv run odcs-control doctor
```

The sandbox and some remote filesystems do not support virtual-environment symlinks. If necessary, place `UV_PROJECT_ENVIRONMENT` on a filesystem that supports them.

## Checks

```bash
make check
make test
make test-integration
```

## Demonstrations

```bash
uv run odcs-control scenarios run additive-attribute --policy controlled
uv run odcs-control scenarios run additive-attribute --policy strict
uv run odcs-control scenarios run incompatible-type --policy controlled
uv run odcs-control scenarios run business-key-change --policy controlled
```

Every scenario reverts its SQL change after an automated run. Scenario commands are disabled in the `dev` environment.
