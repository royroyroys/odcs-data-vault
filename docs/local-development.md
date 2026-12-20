# Local development

## Prerequisites

Use the devcontainer for the full toolchain, or install only what you need:

| Task | Tools |
| --- | --- |
| [DuckDB showcase](../README.md#try-it-locally), preview, NiceGUI and `make test` | Make and uv 0.14.x. uv can fetch the required Python versions. |
| `make check` | Add OpenTofu 1.13.12 for infrastructure validation. No Docker or cloud credentials required. |
| [PostgreSQL POS and checkout exercises](demo-guide.md#start-the-disposable-source) | Add Docker with Compose v2 for the disposable source, or use an equivalent local PostgreSQL fixture. |

## Full setup

```bash
make setup  # Automatic in the devcontainer
export PATH="$(uv tool dir --bin):$PATH"
uv run --extra pipeline odcs-control doctor
```

`make setup` installs the Python 3.15 pipeline and UI extras. It installs `dbt-oss` and `datacontract-cli[duckdb,postgres]` as isolated uv tools using [these constraints](../tooling/requirements.txt). The contract CLI runs on Python 3.14. Make adds the tool directory to `PATH` automatically; the export above does the same for direct CLI calls.

For local use, check that `doctor` finds `datacontract` and `dbt`. A missing PostgreSQL URL, GCP project, Docker or OpenTofu does not prevent `make demo-pass`. The first install needs downloads unless the tools, interpreters and dependencies are cached. BigQuery clients are optional (`make setup-gcp`).

For the headless core alone use `uv sync --no-dev`. If symlinks are unavailable, set `UV_PROJECT_ENVIRONMENT` to a path on a filesystem that supports them.

## Checks

```bash
make test              # Unit tests and isolated DuckDB E2E
make check             # Ruff, ty, make test, ODCS, both dbt targets and OpenTofu
make docs-export       # HTML catalogue under .artifacts/contract-catalog/
```

For `make test-integration`, [start the disposable source](demo-guide.md#start-the-disposable-source) first. **These PostgreSQL tests and `make source-reset` drop and recreate the `retail` schema.** They compare SQL and JSON POS data and exercise checkout drift. Scenarios are enabled only for `local` and `ci`.

## Dependency security

The pipeline extra temporarily routes dlt's `orjson` imports to `meteorjson` and excludes the vulnerable `orjson` package, following the [upstream migration guidance](https://blog.trailofbits.com/2026/12/10/unpatched-critical-vulnerabilities-in-orjson/). Retest this compatibility path on dlt updates and reassess it before the fork's stated support ends on 31 May 2027.

See [dependency updates](automation.md#dependency-updates) for review and scheduling.
