# Local development

The tools you need, how to install them and which checks to run while you work.

## Prerequisites

The Dev Container has the full toolchain. Otherwise, install only what you need:

| Task | Tools |
| --- | --- |
| [DuckDB showcase](../README.md#try-it-locally), preview, NiceGUI and `make test` | Make and uv 0.14.x. uv can fetch the required Python versions. |
| `make check` | Also OpenTofu 1.13.12 for infrastructure validation. Docker and cloud credentials are not needed. |
| [PostgreSQL POS and checkout exercises](demo-guide.md#start-the-disposable-source) | Also Docker with Compose v2 for the disposable source, or an equivalent local PostgreSQL fixture. |

## Full setup

```bash
make setup  # Automatic in the devcontainer
export PATH="$(uv tool dir --bin):$PATH"
uv run --extra pipeline odcs-control doctor
```

`make setup` installs the Python 3.15 pipeline and UI extras, plus `dbt-oss` and `datacontract-cli[duckdb,postgres]` as isolated uv tools using [these constraints](../tooling/requirements.txt). The contract CLI runs on Python 3.14. Make adds the tool directory to `PATH` for you; the `export` above does the same for direct CLI calls.

Check that `doctor` finds `datacontract` and `dbt`. `make demo-pass` needs no PostgreSQL URL, GCP project, Docker or OpenTofu. The first install downloads the tools, interpreters and dependencies unless they are already cached. The BigQuery clients are optional (`make setup-gcp`).

For the headless core alone, use `uv sync --no-dev`. If symlinks are unavailable, set `UV_PROJECT_ENVIRONMENT` to a path on a filesystem that supports them.

## Checks

```bash
make test              # Unit tests and isolated DuckDB E2E
make check             # Ruff, ty, make test, ODCS, both dbt targets and OpenTofu
make docs-export       # Visual homepage and technical HTML under .artifacts/contract-catalog/
```

For `make test-integration`, [start the disposable source](demo-guide.md#start-the-disposable-source) first. **These PostgreSQL tests and `make source-reset` drop and recreate the `retail` schema.** They compare SQL and JSON POS data and test checkout drift. Scenarios run only in the `local` and `ci` environments.

## Dependency security

The pipeline extra temporarily routes dlt's `orjson` imports to `meteorjson` and excludes the vulnerable `orjson` package, following the [upstream migration guidance](https://blog.trailofbits.com/2026/12/10/unpatched-critical-vulnerabilities-in-orjson/). Retest this workaround when dlt updates, and review it before the fork's stated support ends on 31 May 2027.

See [dependency updates](automation.md#dependency-updates) for review and scheduling.
