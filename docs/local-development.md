# Local development

## Prerequisites

Use the devcontainer, or install:

- Python 3.12 to 3.15. Python 3.15.2 is the tested baseline, and the unit suite also passes on 3.12.
- uv 0.14.x, Docker, Node.js 26.15.1 LTS and OpenTofu 1.13.12.

## Toolchain baseline

| Component | Current baseline |
| --- | --- |
| Application Python | 3.15.2; supported range 3.12 to 3.15 |
| uv and uv_build | 0.14.x |
| Ruff | 0.17.8 |
| ty | 1.5.0 |
| NiceGUI | 4.2.x |
| Dataform CLI and core | 3.2.1 |
| Node.js | 26.15.1 LTS |
| OpenTofu | 1.13.12 |
| datacontract-cli | 1.3.0 in an isolated Python 3.15 compatibility-test environment |

Constraints live in `pyproject.toml`, `package.json` and `tooling/requirements.txt`. Fully resolved Python and npm lockfiles are not yet committed.

OpenTofu consumes the Terraform-compatible HCL and state format, so the `terraform/` path, `.tf` files and `terraform` blocks remain. Use the `tofu` CLI and the committed OpenTofu provider lockfiles.

## Setup

```bash
make setup
cp .env.example .env
set -a; . ./.env; set +a
make source-up
uv run odcs-control scenarios reset
uv run odcs-control doctor
```

If the filesystem does not support virtual-environment symlinks, place `UV_PROJECT_ENVIRONMENT` on one that does.

For the headless core, use `uv sync --no-dev`. Its direct runtime libraries are Pydantic, PyYAML and the official `open-data-contract-standard` model; the CLI uses standard-library `argparse`. Install the `pipeline` or `ui` extra only when needed. Development adds pytest, Ruff and ty.

`make setup` also installs the repository-local Dataform CLI through npm and datacontract-cli as an isolated uv tool. Keeping npm dependencies outside `dataform/` preserves Dataform's isolated-core layout. The pinned datacontract-cli 1.3.0 release declares Python 3.10 to 3.14 support, so Python 3.15 is an intentional compatibility test. Contract lint and same-revision compatibility checks run offline; source and BigQuery contract tests require configured services.

## Dependency security

The pipeline extra temporarily routes dlt's `orjson` imports to `meteorjson` and excludes the vulnerable `orjson` package, following the [upstream migration guidance](https://blog.trailofbits.com/2026/12/10/unpatched-critical-vulnerabilities-in-orjson/). Retest this compatibility path on dlt updates and reassess it before the fork's stated support ends on 31 May 2027.

Dataform 3.2.1 currently resolves to five moderate transitive npm findings. The offered `npm audit fix --force` downgrades Dataform to 3.0.70 and is intentionally not used.

## Dependency updates

Dependabot checks every Monday at 06:00 UTC for:

- Python application dependencies and the isolated datacontract-cli requirement.
- The Dataform npm manifest.
- GitHub Actions, the OpenTofu bootstrap and environment roots, the development Dockerfile and devcontainer features.

It opens pull requests for review and never merges or deploys them. Run `make check` and integration checks relevant to the changed dependency before merging. See [automation](automation.md).

## Checks

```bash
make check             # Offline static checks, unit tests and compilation
make test              # Unit tests only
make test-integration  # Tests against the local PostgreSQL fixture
```

## Demonstrations

```bash
uv run odcs-control scenarios run additive-attribute --policy controlled
uv run odcs-control scenarios run additive-attribute --policy strict
uv run odcs-control scenarios run incompatible-type --policy controlled
uv run odcs-control scenarios run business-key-change --policy controlled
```

Automated scenario runs always revert their SQL change. Scenario execution requires `allow_scenarios: true`; it is enabled for `local` and `ci`, and disabled for `dev`.
