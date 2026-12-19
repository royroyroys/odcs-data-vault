# Local development

## Prerequisites

Use the devcontainer, or install Python 3.15.2, uv 0.14.0 or a later 0.14 release, Docker, Node.js 22.12 or newer and Terraform. Python dependencies, the build backend, Ruff and ty are managed through uv.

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

For the headless core alone, use `uv sync --no-dev`. The CLI itself uses `argparse`; Pydantic and PyYAML are the only direct runtime libraries. Install the `pipeline` or `ui` extra only when needed. Development adds only pytest, Ruff and ty. The UI extra requires NiceGUI 4.2 or later within 4.x.

`make setup` also installs Dataform CLI 3.2.1 and datacontract-cli 1.3.x. The datacontract CLI runs in an isolated Python 3.14 uv tool environment because its latest release declares Python 3.10 to 3.14 support. This keeps the application and its other integrations on Python 3.15 without relying on an unsupported datacontract installation.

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
