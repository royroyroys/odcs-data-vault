# Operations

How to inspect the warehouse, diagnose a failed run and recover without losing rejected rows. [Architecture trade-offs](architecture-tradeoffs.md) explains why the local pipeline works this way and what production could do differently.

## Choose a local file

Once `make setup` has cached the Python environments and tools, `UV_OFFLINE=1 make setup` runs without network access for uv. See [local development](local-development.md#full-setup) for prerequisites and direct CLI setup.

The default warehouse is `.artifacts/warehouse.duckdb`. To leave it alone, run `export DUCKDB_PATH=.artifacts/walkthrough.duckdb` **before the first load** and keep it set in that shell. `DATASET_PREFIX` defaults to `odcs_demo`; use the same prefix to load, inspect and verify.

## Check the local margin showcase

After `make demo-pass`, run these commands from the repository root. They read the warehouse without appending rows or running dbt.

```bash
make inspect
export PATH="$(uv tool dir --bin):$PATH"
uv run odcs-control verify all --target duckdb
```

`make inspect` opens DuckDB read-only and reports counts, observed columns, eligible lines and totals. It flags retained voucher violations, so you can tell a previous build from a successful new load. If the file does not exist, it suggests `make demo-pass` and creates nothing.

`verify all` runs the full contract tests: the four Landing contracts first, then `commercial_margin` if Landing passes. Use `verify raw` or `verify products` to check one side. A passing product check covers the current mart, which may have been built from an earlier batch than the latest load. The dated samples are checked for properties and quality but not rolling freshness.

## Diagnose a failed run

| Last stage | What happened | What to do |
| --- | --- | --- |
| Source read or dlt load | An input was missing, malformed or rejected by its drift policy. | Check the fixture, transport and reviewed policy. A failed load may have written some tables. |
| `contract_test: FAIL` | The batch landed but dbt did not run. The vault and mart still hold the previous build. | Inspect the rejected rows by `_dlt_load_id`. Do not run dbt directly, because that skips the gate. |
| `dbt_build: FAIL` | A model or test failed, so the consumer check was skipped. | Inspect the failing model or test and `dbt/logs/`. Some relations may already have changed. |
| `product_contract: FAIL` | dbt built the mart and the result is **quarantined**. | Treat the table as unpublished. Quarantine flags the table but leaves it in place with the same access. For a missing cost, check the SKU and distribution centre, fix the input and rerun the full pipeline. |

Both failure demos return CLI exit code `4` on purpose (GNU Make exits `2` and prints `Error 4`). Check the **stage and error message** as well as the exit code:

- `make demo-fail` leaves 13 rejected rows in the selected warehouse. `make inspect` shows no Consumer Mart on a first red run, or the previous results after an earlier successful build.
- `make demo-quarantine` resets only `.artifacts/quarantine_demo.duckdb` and its log, uses separate loader state and substitutes `SEASONAL-NEW` in memory. Expect Landing and dbt to pass, then a missing `landed_unit_cogs_aud`. Run `DUCKDB_PATH=.artifacts/quarantine_demo.duckdb make inspect` to see the missing margin. Do not use this reserved file as your working warehouse.

To find the bad row after `make demo-fail`, run this DuckDB query against the default Landing schema:

```sql
SELECT _dlt_load_id, order_line_id, gross_line_total_aud, discount_amount_aud
FROM odcs_demo.shopify_order_lines
WHERE discount_amount_aud > gross_line_total_aud;
```

Expect line `901`, gross A$45 and discount A$50: an unsplit `WINTER50` order voucher. The same batch contains order `9002` with the unmapped payment-gateway status `captured`. The [demo guide](demo-guide.md#friday-an-unsplit-order-voucher) explains the fixes.

## Recover without losing evidence

Landing is append-only, so a later green batch keeps the earlier rejected rows. Keep the failed file for inspection and use a **new** path for a clean run:

```bash
export DUCKDB_PATH="$(mktemp -d)/warehouse.duckdb"
make demo-pass
```

If the selected file is disposable, close any DuckDB sessions, then run `make demo-reset` followed by `make demo-pass`. Reset removes the **whole** selected `.duckdb` file and its write-ahead log, including any checkout schemas. PostgreSQL and BigQuery are not affected.

For JSON output from the **next load**, compile the contracts and run `uv run --extra pipeline odcs-control --format json sandbox run sample_data/green`. Unlike `verify`, this appends a batch. Keep local evidence and credentials out of commits.

## Read CLI results as JSON

`uv run --extra pipeline odcs-control --format json sandbox inspect` returns one read-only report. `lines` is `null` if no mart exists. `sandbox quarantine` returns the same stage structure as `sandbox run`, including the failing product check.

Use `uv run odcs-control --format json verify all --target duckdb` to check an existing warehouse. Stdout holds one JSON document, even when a contract fails (exit code `4`). `verify all`, `contracts lint` without `--contract` and `contracts export-html` return one object with a `results` array in run order. Each entry has `command`, `returncode` and `output`. Verification stops at the first failure, so the array lists only the stages that ran, which may be just one.

Single checks such as `verify raw` and `contracts lint --contract retail_source` return the result object directly. A successful HTML export also includes `"catalog_dir": ".artifacts/contract-catalog"` alongside `results`. The `version` command returns an object with a `version` string.

## Separate PostgreSQL checkout pipeline

`make demo` runs `retail_postgres` and writes `run.json` and `stages.json`, plus `error.txt` on failure, under `.artifacts/runs/<pipeline-run-id>/`. The drift scan has its own ID. `uv run --extra pipeline odcs-control drift scan retail_postgres` returns `0` for no changes, `3` for changes that do not block and `4` for blocked drift. Blocked drift stops the pipeline before ingestion.

For a configured [cloud environment](gcp-deployment.md#persistent-environments), these read-only checks are proposed for the checkout pipeline:

```bash
uv run --extra pipeline odcs-control --env dev drift scan retail_postgres
uv run odcs-control --env dev verify all retail_postgres --target bigquery
```

Here `verify all` also checks the PostgreSQL source before Landing, and `customer_orders`. Live BigQuery recovery has not been verified. If verification fails, inspect the data and the contract. Never edit a contract automatically to make a check pass.
