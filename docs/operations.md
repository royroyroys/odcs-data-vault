# Operations

Use this page to inspect the warehouse, diagnose a failed run and recover without losing rejected rows. For the reasons behind the local behaviour and production alternatives, see [architecture trade-offs](architecture-tradeoffs.md).

## Choose a local file

`make setup` downloads the Python environments and tools. Once the interpreters, packages and tools are cached, use `UV_OFFLINE=1 make setup` to avoid uv network access. See [local development](local-development.md#full-setup) for prerequisites and direct CLI setup.

The default warehouse is `.artifacts/warehouse.duckdb`. To keep an existing file, run `export DUCKDB_PATH=.artifacts/walkthrough.duckdb` **before the first load** and keep it set in the same shell. `DATASET_PREFIX` defaults to `odcs_demo`. Use the same prefix for loading, inspection and verification.

## Check the local margin showcase

After `make demo-pass`, run these commands from the repository root. They read the existing warehouse without appending rows or running dbt.

```bash
make inspect
export PATH="$(uv tool dir --bin):$PATH"
uv run odcs-control verify all --target duckdb
```

`make inspect` opens DuckDB read-only. It reports counts, observed columns, eligible lines and totals. It flags retained voucher violations so you can distinguish a previous build from a successful new load. It is not a run log or a full contract test. If the file does not exist, it suggests `make demo-pass` without creating anything.

`verify all` checks the four Landing agreements first. It checks `commercial_margin` only if Landing passes. Use `verify raw` or `verify products` to diagnose one side. A passing product check confirms the current mart. It does not prove that the latest batch reached that mart. The dated samples check properties and quality, not rolling freshness.

## Diagnose a failed run

| Last stage | What happened | What to do |
| --- | --- | --- |
| Source read or dlt load | An input was missing, malformed, or rejected by its drift policy. | Check the fixture, transport, and reviewed policy. A failed load may have written some tables. |
| `contract_test: FAIL` | The batch landed, and dbt did not run. Existing vault and mart data still reflect the previous build. | Inspect the rejected rows by `_dlt_load_id`. Leave the gate in place. Running dbt directly would skip that check. |
| `dbt_build: FAIL` | A model or test failed. The consumer check was skipped. | Inspect the failing model or test and `dbt/logs/`. Some relations may already have changed. |
| `product_contract: FAIL` | dbt built the mart, and the result is **quarantined**. | Treat the table as unpublished. For a missing cost, check the SKU and distribution centre, correct the input, and rerun the full pipeline. Quarantine flags the table. It leaves the table in place and leaves access unchanged. |

Both failure demos intentionally return CLI exit `4` (GNU Make exits `2` and prints `Error 4`). Confirm the **stage and error**, not just the exit code:

- `make demo-fail` leaves 13 rejected rows in the selected warehouse. `make inspect` shows no Consumer Mart on a first red run, or the previous results if there was a successful build.
- `make demo-quarantine` resets only `.artifacts/quarantine_demo.duckdb` and its log, uses separate loader state and substitutes `SEASONAL-NEW` in memory. Expect Landing and dbt to pass, then a missing `landed_unit_cogs_aud`. Use `DUCKDB_PATH=.artifacts/quarantine_demo.duckdb make inspect` to see the missing margin. Do not use this reserved file as your working warehouse.

For row-level triage after `make demo-fail`, this optional DuckDB query identifies the excessive discount in the default Landing schema:

```sql
SELECT _dlt_load_id, order_line_id, gross_line_total_aud, discount_amount_aud
FROM odcs_demo.shopify_order_lines
WHERE discount_amount_aud > gross_line_total_aud;
```

Expect line `901`, gross A$45, and discount A$50: an unsplit `WINTER50` order voucher. The same batch contains order `9002` with the unmapped payment-gateway status `captured`. The [demo guide](demo-guide.md#friday-an-unsplit-order-voucher) explains the repairs.

## Recover without losing evidence

Landing is append-only. A later green replay keeps the earlier rejected rows. Keep the failed file for inspection, and choose a **new** path for a clean demonstration:

```bash
export DUCKDB_PATH="$(mktemp -d)/warehouse.duckdb"
make demo-pass
```

If the selected file is disposable, close any DuckDB sessions, then use `make demo-reset` followed by `make demo-pass`. Reset removes the **whole** selected `.duckdb` file and its write-ahead log, including any checkout schemas. PostgreSQL and BigQuery stay as they are.

The showcase prints stage results to the terminal. For structured evidence on the **next load**, use `uv run --extra pipeline odcs-control --format json sandbox run sample_data/green` after compiling contracts. Unlike `verify`, this command appends a batch. Keep local evidence and credentials out of commits.

## Read CLI results as JSON

`uv run --extra pipeline odcs-control --format json sandbox inspect` returns one read-only report. `lines` is `null` if no mart exists. `sandbox quarantine` returns the same stage structure as `sandbox run`, including the failing product check.

Use `uv run odcs-control --format json verify all --target duckdb` to check an existing warehouse. Parse stdout once, even when a contract fails (exit code `4`). `verify all`, `contracts lint` without `--contract`, and `contracts export-html` return one object with a `results` array in execution order. Each entry contains `command`, `returncode` and `output`. Verification stops at the first failure, so the array contains only the stages that ran, even if there is just one.

Single checks such as `verify raw` and `contracts lint --contract retail_source` return the result object directly. A successful HTML export also includes `"catalog_dir": ".artifacts/contract-catalog"` alongside `results`. The `version` command returns an object with a `version` string.

## Separate PostgreSQL checkout pipeline

`make demo` runs `retail_postgres` and writes `run.json`, `stages.json`, and, on failure, `error.txt` under `.artifacts/runs/<pipeline-run-id>/`. The drift scan has its own ID. `uv run --extra pipeline odcs-control drift scan retail_postgres` returns `0` for no changes, `3` for changes without a block, and `4` for blocked drift. Blocked drift stops the coordinated pipeline before ingestion.

For an already configured [cloud environment](gcp-deployment.md#persistent-environments), the proposed read-only checkout checks are:

```bash
uv run --extra pipeline odcs-control --env dev drift scan retail_postgres
uv run odcs-control --env dev verify all retail_postgres --target bigquery
```

Here `verify all` also checks the PostgreSQL source before landing and `customer_orders`. Live BigQuery recovery remains unverified. A verification failure is a signal to inspect the data and the agreement. It is not a reason to edit a contract automatically.
