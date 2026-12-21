# A trading week at Tally & Twill Group

Commercial Analytics wants to compare online and store margin. Four simulated systems supply six [feeds](../sample_data/green/). Only a temporary local server receives HTTP requests. No vendor services, live customer information or SaaS accounts are involved.

## 1. 60-second local showcase: DuckDB + dbt 2.0, zero cloud

Start in the repository root with Make and uv 0.14.x. No Docker, Google credentials or OpenTofu are needed. The counts below assume a fresh file and the default `DATASET_PREFIX=odcs_demo`. If you already ran the [quickstart](../README.md#try-it-locally), you can inspect that green run without loading it again.

```bash
make setup
export PATH="$(uv tool dir --bin):$PATH"  # For direct CLI calls outside Make
export RUNTIME__DLTHUB_TELEMETRY=false DBT_SEND_ANONYMOUS_USAGE_STATS=false
export RUNTIME__LOG_LEVEL=WARNING
make demo-pass
```

The default file is `.artifacts/warehouse.duckdb`. To isolate this walkthrough, export `DUCKDB_PATH` **before** the first load and keep it set in the same shell. Run the red batch last: the landing gate checks every retained batch.

### Monday: reconcile margin

| Export | What to look for |
| --- | --- |
| [Shopify headers](../sample_data/green/shopify_orders.json) and [lines](../sample_data/green/shopify_order_lines.json) | A temporary `127.0.0.1` server serves `/api/v1/orders?page=1` and `/api/v1/order_lines?page=1`. Two rows per page force the client to fetch two header pages and three line pages. `agency_checkout_extension` lands but stays out of staging. |
| [Store headers](../sample_data/green/pos_orders.json) and [lines](../sample_data/green/pos_order_lines.json) | By default use the JSON snapshot. `make demo-postgres` reads the [same records](../fixtures/postgres/004_pos.sql) in a read-only PostgreSQL transaction. Store order `5001` is distinct from online order `5001`. |
| [SAP material costs](../sample_data/green/sap_material_cogs.csv) | The CSV drop combines MARA/MARD/MBEW-style fields. Strict schema. Material `000000000000104829` is SKU `104829`. Its Melbourne and Sydney costs differ. Joining on SKU alone would double count sales. |
| [Salesforce contacts](../sample_data/green/salesforce_customers.ndjson) | Each NDJSON line is a contact. Availability discards `campaign_scratch` but keeps the contact. Restricted email digests never enter the mart. |

Data Platform gates every export with `datacontract test` before running dbt. The dated samples check properties and quality, not rolling freshness. `uv run odcs-control verify all --target duckdb` repeats both gates without appending records.

Captured DuckDB output after compilation:

```text
$ make demo-pass
...
Transports: commerce_online=rest_api, commerce_pos=json_fallback, erp=csv_batch, crm=ndjson_export
dlt appended shopify_orders, shopify_order_lines, pos_orders, pos_order_lines, sap_material_cogs, salesforce_customers to duckdb:odcs_demo
contract_test: PASS
Verified: shopify_orders, pos_orders, sap_material_cogs, salesforce_customers
dbt_build: PASS
Summary: 83 total | 83 success
product_contract: PASS
🟢 Data contract is valid. Ran 43 checks. Took 0.534959 seconds.
```

The 83 dbt results are 27 models and 56 tests. Run this from the same shell to reconcile the mart. The connection closes before the next load. If you changed `DATASET_PREFIX`, replace `odcs_demo` in the SQL examples.

```bash
uv run --extra pipeline python - <<'PY'
import os
import duckdb

path = os.getenv("DUCKDB_PATH", ".artifacts/warehouse.duckdb")
with duckdb.connect(path, read_only=True) as db:
    db.sql("""
        SELECT channel, loyalty_tier, COUNT(*) AS lines,
               SUM(net_merchandise_sales_ex_gst) AS sales, SUM(gross_margin_aud) AS margin
        FROM odcs_demo_information_marts.commercial_margin
        GROUP BY channel, loyalty_tier ORDER BY channel, loyalty_tier
    """).show()
PY
```

| Channel | Cohort | Lines | Sales (AUD) | Margin (AUD) |
| --- | --- | ---: | ---: | ---: |
| online | Gold | 2 | 200.00 | 110.00 |
| pos | Gold | 1 | 50.00 | 30.00 |
| pos | Silver | 1 | 50.00 | 17.50 |

Online order `5001` has a gross total of A$280. Remove A$10 shipping, an A$50 gift card and A$20 GST: A$200 merchandise sales remain. The [mart](../dbt/models/marts/commercial_margin.sql) uses the source's net amount after discounts and refunds, subtracting landed unit cost times retained quantity. It excludes cancelled, pending and fully refunded orders. Use `gross_margin_aud` for merchandise margin at **current** cost and cohort, not statutory net profit. `net_margin_aud` is a deprecated alias. Count distinct `order_hk`, not local order numbers.

### Wednesday: a loyalty upgrade

Replay `make demo-pass` once. Landing grows from 19 to 38 rows; the 19 Hub, 18 Link, 28 Satellite and four mart rows stay unchanged.

Now change one loyalty tier in a temporary copy, leaving the reviewed samples untouched. This command **appends** the modified batch to your walkthrough database.

```bash
batch=$(mktemp -d)
cp sample_data/green/* "$batch/"
sed 's/"Silver"/"Platinum"/' sample_data/green/salesforce_customers.ndjson > "$batch/salesforce_customers.ndjson"
uv run --extra pipeline odcs-control sandbox run "$batch"
```

Three systems use customer number `1001`. The [same-as Link](../dbt/models/raw_vault/lnk_customer_same_as.sql) connects `SFDC:1001` to `SHOP:1002` and `POS:1001` via explicit references. `SHOP:1001` belongs to a different contact. Run this SQL in DuckDB, or substitute it into `db.sql(...)` above:

```sql
SELECT h.customer_bk, s.shopify_customer_ref, s.pos_customer_ref, s.loyalty_tier, s._load_dts
FROM odcs_demo_raw_vault.hub_customer AS h
JOIN odcs_demo_raw_vault.sat_customer_salesforce AS s USING (customer_hk)
WHERE h._record_source = 'SFDC' AND h.customer_bk = '1001'
ORDER BY s._load_id;
```

Expect `Silver` then `Platinum`. Only the CRM Satellite grows, from two rows to three. Line `104` moves cohort without changing total margin. `_load_dts` records processing time, not the tier's effective date. Replaying the original green batch now records a return to `Silver`.

### Thursday: a seasonal SKU has no cost

The [integration test](../tests/integration/test_duckdb.py) gives line `101` a SKU with no matching cost. Reproduce it in a separate database so the main walkthrough stays trusted:

```bash
seasonal=$(mktemp -d)
cp sample_data/green/* "$seasonal/"
uv run python - "$seasonal/shopify_order_lines.json" <<'PY'
import json, sys
from pathlib import Path

path = Path(sys.argv[1])
lines = json.loads(path.read_text())
next(line for line in lines if line["order_line_id"] == 101)["sku"] = "SEASONAL-NEW"
path.write_text(json.dumps(lines))
PY
DUCKDB_PATH="$seasonal/warehouse.duckdb" uv run --extra pipeline odcs-control sandbox run "$seasonal"
```

Landing passes. A left join preserves the line with null cost and margin. The [product agreement](../contracts/products/commercial_margin/contract.odcs.yaml) fails, the CLI exits 4 and reports **QUARANTINED (untrusted)**. This is a publication decision, not a rollback or permission change. Do not serve that table. Correct the mapping or supply an approved cost snapshot and rerun both gates.

### Friday: an agency sends discounts in cents

Run `make demo-fail` last. [Line 901](../sample_data/red/shopify_order_lines.json) discounts A$110 by A$1,100. [Order 9002](../sample_data/red/shopify_orders.json) has an unrecognised payment status. Captured output:

```text
$ make demo-fail
...
contract_test: FAIL
🔴 Data contract is invalid, found the following errors:
1) shopify_orders.financial_status Check that field financial_status only
contains enum values ['paid', 'partially_refunded', 'refunded', 'pending']:
Actual invalid_count(financial_status) was 1, expected = 0
2) shopify_order_lines Reject agency extensions sending discounts in cents
rather than dollars.: Actual custom_sql(shopify_order_lines) was 1, expected = 0
Contract test failed; dbt was not executed.
```

The CLI exits 4 and Make returns non-zero. All 13 rows from the red batch remain in landing for triage. The vault and mart still reflect the last successful build. [Inspect or reset the failed run](operations.md) before starting another demonstration.

## 2. PostgreSQL drift scenarios & NiceGUI

`make preview` prints a terminal summary. `make ui` starts [the dashboard](http://127.0.0.1:8080). Neither command needs PostgreSQL or writes warehouse data.

1. Select **Red sample**. Correct `settled` to `paid` and recheck. **STOP** remains because the discount still exceeds the line total.
2. Try `11`, recheck for **PASS**, then select **Reset**.
3. Toggle the POS policy for `register_extension`: controlled → review, strict → block, availability → discard. This only simulates drift decisions. The reviewed policy remains controlled, and preview **PASS** does not replace the full warehouse checks.

Digital Commerce's separate PostgreSQL checkout exercise retains the `customer_orders` contract for Group Finance and Merchandising & Planning. Its source contract does not include `loyalty_tier`.

### Start the disposable source

Use [uv and Docker Compose](local-development.md#prerequisites) in a fresh shell with port 5432 free. Use only the synthetic fixture.

```bash
make setup
export PATH="$(uv tool dir --bin):$PATH"
set -a; . ./.env.example; set +a
make source-up
```

If an older disposable volume lacks the POS tables, `make source-reset` reloads the fixtures. **It drops and recreates the entire `retail` schema.** The two examples below use separate DuckDB files so neither inherits a red batch from the walkthrough.

```bash
DUCKDB_PATH=.artifacts/store.duckdb make demo-postgres
uv run --extra pipeline odcs-control drift scan retail_postgres
DUCKDB_PATH=.artifacts/checkout.duckdb make demo
```

`make demo-postgres` opts into the local SQL source; connection errors stop the run rather than falling back. `make demo-pass` always uses the snapshot, even when the connection variable is set. For the separate checkout drift scan expect `decisions: []`: the selected tables match the [source contract](../contracts/sources/retail_postgres/contract.odcs.yaml).

### Compare decisions

```bash
uv run --extra pipeline odcs-control scenarios run additive-attribute --policy controlled
uv run --extra pipeline odcs-control scenarios run additive-attribute --policy strict
uv run --extra pipeline odcs-control scenarios run additive-attribute --policy availability
uv run --extra pipeline odcs-control scenarios run business-key-change
```

| Checkout change | `actual_actions` | Why |
| --- | --- | --- |
| Add `customers.loyalty_tier` under `controlled` | `review` | `dlt` can land it while the team reviews a pull request. [dbt staging](../dbt/models/staging/stg_customers.sql) selects only approved fields. |
| Same change under `strict` | `block` | The new field needs approval before loading. |
| Same change under `availability` | `discard` | Keep the row but drop the uncontracted value. |
| Rename `customer_id` under `controlled` | `block`, `review` | The old key disappears and a new field appears. Orders could lose their connection to customer history. |

`passed: true` means the scenario got the expected decision, **not** that a load ran. Each `run` reverts its SQL change. Neither the scenario nor the [policy](drift-policies.md) rewrites ODCS.

Replace `RUN_ID` with the last `drift_run_id`:

```bash
uv run odcs-control drift explain RUN_ID
make source-down
```

Look for `yes` in the **Review** column for `customer_id`. [Changing that key](contract-governance.md#change-process) requires a plan for existing links and history.

## 3. BigQuery cloud example: OpenTofu + `dbt --target bigquery`

The [deployment guide](gcp-deployment.md#disposable-sandbox) covers optional clients, ADC, costs and teardown. After `make gcp-up`, use `make gcp-demo-pass` and `make gcp-demo-fail` in place of the local commands. The same models compile offline; live provisioning and execution require your own project. Review `make gcp-down` even if a step fails.

## Change the domain, not the platform

Replace `contracts/` with agreements for a manufacturer's work orders, a logistics operator's consignments or a financial firm's accounts. Declare keys, quality rules and `dv.*` mappings, supply matching samples and run `uv run odcs-control contracts compile`. Adapt the [source registry](../config/README.md), role projections and curated reports, not `src/odcs_control/` or `terraform/modules/`.
