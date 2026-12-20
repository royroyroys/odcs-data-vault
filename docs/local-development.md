# Local development

## Prerequisites

Use the devcontainer for the full toolchain, or install only what you need:

| Task | Tools |
| --- | --- |
| [Local samples](../README.md#try-it-locally) | Make and uv 0.14.x. uv can fetch the Python version in `.python-version` (supported: 3.12–3.15). |
| [Source changes](demo-guide.md) | Also Docker with Compose v2 |
| Full development | Also Node.js 26.15.1 and OpenTofu 1.13.12 |

## Full setup

```bash
make setup  # Automatic in the devcontainer
uv run odcs-control doctor
```

`make setup` installs all Python extras, the repository-local Dataform CLI and an isolated `datacontract` executable. Ensure `uv tool dir --bin` is on `PATH`. The pinned datacontract-cli 1.3.0 declares support through Python 3.14; using 3.15 here is a compatibility test.

For the headless core alone use `uv sync --no-dev`. If symlinks are unavailable, set `UV_PROJECT_ENVIRONMENT` to a path on a filesystem that supports them.

## Checks

```bash
make test              # Unit tests
make check             # Ruff, ty, unit tests, ODCS, Dataform and OpenTofu
make test-integration  # Only against the disposable PostgreSQL fixture
```

`make check` needs no cloud credentials. For integration tests, [start the source](demo-guide.md#start-the-disposable-source) first. **The tests and `make source-reset` drop and recreate the `retail` schema.** Scenarios are enabled only for `local` and `ci`.

## Dependency security

The pipeline extra temporarily routes dlt's `orjson` imports to `meteorjson` and excludes the vulnerable `orjson` package, following the [upstream migration guidance](https://blog.trailofbits.com/2026/12/10/unpatched-critical-vulnerabilities-in-orjson/). Retest this compatibility path on dlt updates and reassess it before the fork's stated support ends on 31 May 2027.

Dataform 3.2.1 currently resolves to five moderate transitive npm findings. The offered `npm audit fix --force` downgrades Dataform to 3.0.70 and is intentionally not used.

See [dependency updates](automation.md#dependency-updates) for review and scheduling.
