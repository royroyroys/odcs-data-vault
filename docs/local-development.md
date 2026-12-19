# Local development

## Prerequisites

Use the devcontainer, or install Python 3.15.2, uv 0.13.13 or a later 0.13 release, Docker, Node.js 22.12 or newer and Terraform. Python dependencies, the build backend, Ruff and ty are managed through uv.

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

The full setup installs every showcase integration. For the headless core alone, use `uv sync --no-dev`. The CLI itself uses `argparse`; Pydantic and PyYAML are the only direct runtime libraries. Install `pipeline`, `contracts` or `ui` extras only when those integrations are needed. Development adds only pytest, Ruff and ty.

## Checks

```bash
make check
make test
make test-integration
make performance
```

The performance command uses only the standard library for timing and memory sampling. It writes `performance.json` to a new run directory under `.artifacts/runs`. See `docs/operations.md` for the local baseline and measurement limits.

## Demonstrations

```bash
uv run odcs-control scenarios run additive-attribute --policy controlled
uv run odcs-control scenarios run additive-attribute --policy strict
uv run odcs-control scenarios run incompatible-type --policy controlled
uv run odcs-control scenarios run business-key-change --policy controlled
```

Every scenario reverts its SQL change after an automated run. Scenario commands are disabled in the `dev` environment.
