# Local development

## Prerequisites

Use the devcontainer, or install Python 3.12 or later (3.15.2 is the tested baseline; unit tests also pass on 3.12), uv 0.14.0 or a later 0.14 release, Docker, Node.js 26.15.1 LTS and OpenTofu 1.13.12. Python dependencies, the build backend, Ruff and ty are managed through uv.

## Toolchain baseline

| Component | Current baseline |
| --- | --- |
| Application Python | 3.15.2 |
| uv and uv_build | 0.14.x |
| Ruff | 0.17.8 |
| ty | 1.5.0 |
| NiceGUI | 4.2.x |
| Dataform CLI and core | 3.2.1 |
| Node.js | 26.15.1 LTS |
| OpenTofu | 1.13.12 |
| datacontract-cli | 1.3.0 in an isolated Python 3.15 compatibility-test environment |

Version constraints live in `pyproject.toml`, `package.json` and `tooling/requirements.txt`. Node 27 is still prerelease and is not used by the showcase. Committing fully resolved Python and npm lockfiles remains a separate Phase 1 task, so this documentation does not assume that those files exist locally.

OpenTofu consumes the existing Terraform-compatible HCL and state format. The `terraform/` path, `.tf` files and `terraform` blocks therefore remain, while the CLI is `tofu`. Provider lockfiles are committed and pin providers from the OpenTofu registry.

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

`make setup` runs `npm install --no-package-lock` for the repository-local Dataform CLI and installs datacontract-cli through uv using `tooling/requirements.txt` as a constraint. The datacontract CLI runs in an isolated Python 3.15 environment to keep its dependency set separate from the application. Upstream currently declares Python 3.10 to 3.14 support, so Python 3.15 is an intentional compatibility test, not a claim of official support. Installation, both ODCS lint checks and same-revision `changelog` and `breaking` smoke checks passed under Python 3.15.2; live PostgreSQL and BigQuery contract tests remain unverified. Dataform's npm dependencies remain outside `dataform/`, preserving its isolated-core layout.

## Dependency updates

`.github/dependabot.yml` schedules checks every Monday at 06:00 UTC for:

- Python application dependencies declared in `pyproject.toml`.
- The isolated datacontract-cli requirement.
- Dataform's npm manifest.
- GitHub Actions, all OpenTofu provider roots, the development Dockerfile and devcontainer features.

Dependabot opens pull requests for review; it does not merge them or deploy changes. Run `make check` and `make test`, plus integration checks relevant to the changed dependency, before merging. The expanded configuration starts scheduling updates when it reaches the default branch.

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
