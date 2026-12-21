# Operations

## Check the local margin showcase

After `make demo-pass`, run these commands from the repository root with the same `DUCKDB_PATH` and `DATASET_PREFIX` used for the load. They read the existing warehouse without appending rows or running dbt.

```bash
export PATH="$(uv tool dir --bin):$PATH"
uv run odcs-control verify all --target duckdb
```

`verify all` checks the four landing agreements first and only checks `commercial_margin` if landing passes. Use `verify raw` or `verify products` to diagnose one side. A passing product check alone does **not** mean the latest batch reached the mart. The dated samples check properties and quality, not rolling freshness.

## Diagnose a failed run

| Last stage | What happened | What to do |
| --- | --- | --- |
| Source read or dlt load | An input was missing, malformed or rejected by its drift policy. | Check the fixture, transport and reviewed policy. Do not assume a failed load rolled back every table. |
| `contract_test: FAIL` | The batch landed but dbt did not run. Existing vault and mart data still reflect the previous build. | Inspect the rejected rows by `_dlt_load_id`. Do not run dbt directly to bypass the gate. |
| `dbt_build: FAIL` | A model or test failed. The consumer check was skipped. | Inspect the failing model or test and `dbt/logs/`. Some relations may already have changed. |
| `product_contract: FAIL` | dbt built the mart but the result is **quarantined**. | Do not publish it. For a missing cost, check the SKU and distribution centre, correct the input and rerun the full pipeline. Quarantine does not roll back the table or revoke access. |

For example, after `make demo-fail`, this DuckDB query identifies the excessive discount in the default landing schema:

```sql
SELECT _dlt_load_id, order_line_id, gross_line_total_aud, discount_amount_aud
FROM odcs_demo.shopify_order_lines
WHERE discount_amount_aud > gross_line_total_aud;
```

Expect line `901`, gross A$110 and discount A$1,100. The same batch also contains order `9002` with status `settled`. The [demo guide](demo-guide.md#friday-an-agency-sends-discounts-in-cents) shows both errors. A non-zero Make exit alone is not proof of the expected rejection.

## Recover without losing evidence

Landing is append-only. A green replay cannot remove an earlier rejection. Keep the failed file for inspection and choose a **new** path for a clean demonstration:

```bash
export DUCKDB_PATH="$(mktemp -d)/warehouse.duckdb"
make demo-pass
```

If the selected file is disposable, close any DuckDB sessions, then use `make demo-reset` followed by `make demo-pass`. Reset removes the **whole** selected `.duckdb` file and its write-ahead log, including any checkout schemas. It does not reset PostgreSQL or BigQuery.

The showcase prints stage results to the terminal. For structured evidence on the **next load**, use `uv run --extra pipeline odcs-control --format json sandbox run sample_data/green` after compiling contracts. Unlike `verify`, this command appends a batch. Never commit local evidence or credentials.

## Separate PostgreSQL checkout pipeline

`make demo` runs `retail_postgres` and writes `run.json`, `stages.json` and, on failure, `error.txt` under `.artifacts/runs/<pipeline-run-id>/`. The drift scan has its own ID. `uv run --extra pipeline odcs-control drift scan retail_postgres` returns `0` for no changes, `3` for changes without a block and `4` for blocked drift. Blocked drift stops the coordinated pipeline before ingestion.

For an already configured [cloud environment](gcp-deployment.md#persistent-environments), the proposed read-only checkout checks are:

```bash
uv run --extra pipeline odcs-control --env dev drift scan retail_postgres
uv run odcs-control --env dev verify all retail_postgres --target bigquery
```

Here `verify all` also checks the PostgreSQL source before landing and `customer_orders`. Live BigQuery recovery remains unverified. Verification failures must not trigger automatic contract edits.
