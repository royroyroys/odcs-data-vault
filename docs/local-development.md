# Local development

## Prerequisites

Use the devcontainer for the full toolchain, or install only what you need:

| Task | Tools |
| --- | --- |
| [Local samples](../README.md#try-it-locally) | Make and uv 0.14.x. uv can fetch the Python version in `.python-version` (supported: 3.12–3.15). |
| [Source changes](demo-guide.md) | Also Docker with Compose v2 |
| Full development | Also OpenTofu 1.13.12 |

## Full setup

```bash
make setup  # Automatic in the devcontainer
uv run odcs-control doctor
```

`make setup` installs the Python 3.15 pipeline and UI extras. It installs `dbt-oss` and `datacontract-cli[duckdb,postgres]` as isolated uv tools using [these constraints](../tooling/requirements.txt). The contract CLI runs on its supported Python 3.14 interpreter. For direct CLI use, run `export PATH="$(uv tool dir --bin):$PATH"`. BigQuery clients are optional (`make setup-gcp`).

For the headless core alone use `uv sync --no-dev`. If symlinks are unavailable, set `UV_PROJECT_ENVIRONMENT` to a path on a filesystem that supports them.

## Checks

```bash
make test              # Unit tests and isolated DuckDB E2E
make check             # Ruff, ty, make test, ODCS, both dbt targets and OpenTofu
make test-integration  # Only against the disposable PostgreSQL fixture
```

`make check` needs no cloud credentials. For integration tests, [start the source](demo-guide.md#start-the-disposable-source) first. **The tests and `make source-reset` drop and recreate the `retail` schema.** Scenarios are enabled only for `local` and `ci`.

## Dependency security

The pipeline extra temporarily routes dlt's `orjson` imports to `meteorjson` and excludes the vulnerable `orjson` package, following the [upstream migration guidance](https://blog.trailofbits.com/2026/12/10/unpatched-critical-vulnerabilities-in-orjson/). Retest this compatibility path on dlt updates and reassess it before the fork's stated support ends on 31 May 2027.

See [dependency updates](automation.md#dependency-updates) for review and scheduling.
