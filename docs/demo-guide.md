# A trading week at Tally & Twill Group

This walkthrough shows how Commercial Analytics compares online and store margin. Four simulated systems supply six [feeds](../sample_data/green/). HTTP requests go only to a temporary local server. No vendor services, live customer information, or SaaS accounts are involved.

Read this page after the [60-second README walkthrough](../README.md#try-it-locally) if you want to inspect the warehouse, follow a loyalty change, or reproduce a failure.

## 1. 60-second local showcase: DuckDB + dbt 2.0, zero cloud

Start in the repository root with Make and uv 0.14.x. Docker, Google credentials, and OpenTofu are optional for this section. The counts below assume a fresh DuckDB file and the default `DATASET_PREFIX=odcs_demo`. If you already ran `make demo-pass`, you can inspect that green run without loading it again.

```bash
make setup
export PATH="$(uv tool dir --bin):$PATH"  # For direct CLI calls outside Make
export RUNTIME__DLTHUB_TELEMETRY=false DBT_SEND_ANONYMOUS_USAGE_STATS=false
export RUNTIME__LOG_LEVEL=WARNING
make demo-pass
```

The default file is `.artifacts/warehouse.duckdb`. To keep this walkthrough separate from other experiments, export `DUCKDB_PATH` **before** the first load and keep it set in the same shell. Run the red batch last: the landing gate checks every batch that is still in the file.

### Monday: reconcile margin

These channel and loyalty totals show true merchandise margin, which is the figure Commercial Analytics uses when deciding where promo spend should go. Each source has a matching sample. Here is what to look for:

| Export | What to look for |
| --- | --- |
| [Shopify headers](../sample_data/green/shopify_orders.json) and [lines](../sample_data/green/shopify_order_lines.json) | A temporary `127.0.0.1` server serves `/api/v1/orders?page=1` and `/api/v1/order_lines?page=1`. Two rows per page force the client to fetch two header pages and three line pages. `agency_checkout_extension` lands in the raw table and stays out of staging. |
| [Store headers](../sample_data/green/pos_orders.json) and [lines](../sample_data/green/pos_order_lines.json) | The default run uses the JSON snapshot. `make demo-postgres` reads the [same records](../fixtures/postgres/004_pos.sql) in a read-only PostgreSQL transaction. Store order `5001` is a different order from online order `5001`. Extra `pickup_store` values such as `MEL-014` land under `controlled` and stay out of staging. |
| [SAP material costs](../sample_data/green/sap_material_cogs.csv) | The CSV drop combines MARA/MARD/MBEW-style fields and uses a strict schema. Material `000000000000104829` is SKU `104829`. Melbourne and Sydney costs differ, so joining on SKU alone would double-count sales. |
| [Salesforce contacts](../sample_data/green/salesforce_customers.ndjson) | Each NDJSON line is a contact. The availability policy discards `campaign_scratch` and the unapproved `customer_mobile` number (`+61412345678`) before landing, so that personal field never becomes a DuckDB column. The contact itself still lands. Restricted email digests never enter the mart. |

Data Platform checks every export with `datacontract test` before dbt runs. These dated samples check properties and quality. They do not check rolling freshness. `uv run odcs-control verify all --target duckdb` repeats both gates without appending records.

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
🟢 Data contract is valid. Ran 43 checks. Took 0.537447 seconds.
```

The 83 dbt results cover the models and tests for this showcase. The 19 landing rows and four eligible margin lines (`A$300.00` net sales, `A$157.50` gross margin) are a compact 4-order test slice you can verify by eye. Run this from the same shell to reconcile the mart. The connection closes before the next load. If you changed `DATASET_PREFIX`, replace `odcs_demo` in the SQL examples.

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

Online order `5001` has a gross total of A$280. Remove A$10 shipping, an A$50 gift card, and A$20 GST, and A$200 merchandise sales remain. The [mart](../dbt/models/marts/commercial_margin.sql) uses the source's net amount after discounts and refunds, then subtracts landed unit cost times retained quantity. Cancelled, pending, and fully refunded orders stay out of the table. Use `gross_margin_aud` for merchandise margin at **current** cost and cohort. That figure is merchandise margin, and statutory net profit is a different measure. `net_margin_aud` is a deprecated alias. Count distinct `order_hk`, because local order numbers can repeat across channels.

### Wednesday: a loyalty upgrade

Replay `make demo-pass` once. Landing grows from 19 to 38 rows. The 19 Hub, 18 Link, 28 Satellite, and four mart rows stay unchanged.

Now change one loyalty tier in a temporary copy. Leave the reviewed samples untouched. This command **appends** the modified batch to your walkthrough database.

```bash
batch=$(mktemp -d)
cp sample_data/green/* "$batch/"
sed 's/"Silver"/"Platinum"/' sample_data/green/salesforce_customers.ndjson > "$batch/salesforce_customers.ndjson"
uv run --extra pipeline odcs-control sandbox run "$batch"
```

Three systems use customer number `1001`. The [same-as Link](../dbt/models/raw_vault/lnk_customer_same_as.sql) connects `SFDC:1001` to `SHOP:1002` and `POS:1001` through explicit references. `SHOP:1001` belongs to a different contact. Run this SQL in DuckDB, or substitute it into `db.sql(...)` above:

```sql
SELECT h.customer_bk, s.shopify_customer_ref, s.pos_customer_ref, s.loyalty_tier, s._load_dts
FROM odcs_demo_raw_vault.hub_customer AS h
JOIN odcs_demo_raw_vault.sat_customer_salesforce AS s USING (customer_hk)
WHERE h._record_source = 'SFDC' AND h.customer_bk = '1001'
ORDER BY s._load_id;
```

Expect `Silver`, then `Platinum`. Only the CRM Satellite grows, from two rows to three. Line `104` moves cohort, and total margin stays the same. `_load_dts` records processing time. Replaying the original green batch now records a return to `Silver`.

### Thursday: a seasonal SKU has no cost

Catching an uncosted seasonal SKU here stops buyers from misreading margin and reordering a low-profit style. The [integration test](../tests/integration/test_duckdb.py) gives line `101` a SKU with no matching cost. Reproduce it in a separate database so the main walkthrough stays trusted:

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

Landing passes. A left join keeps the line, with null cost and margin. That missing SAP landed cost is the failure: publishing the line would treat cost as zero and falsely inflate Gross Margin. The [product agreement](../contracts/products/commercial_margin/contract.odcs.yaml) fails, the CLI exits 4, and the run reports **QUARANTINED (untrusted)**. That is a publication decision. The table stays in the warehouse, and consumers should treat it as unpublished. Correct the mapping or supply an approved cost snapshot, then rerun both gates.

### Friday: an unsplit order voucher

Blocking the bad promo export keeps peak trading and Click & Collect moving without rewriting Monday's sales lines. Run `make demo-fail` last. [Line 901](../sample_data/red/shopify_order_lines.json) stamps the `A$50.00` `WINTER50` order promo onto a `A$45.00` tee, which leaves a `-A$5.00` net instead of prorating the voucher. The valid repair is `15.00`, the tee's prorated share. [Order 9002](../sample_data/red/shopify_orders.json) has `captured`, an unmapped payment-gateway synonym. The valid repair remains `paid`. Captured output:

```text
$ make demo-fail
...
contract_test: FAIL
🔴 Data contract is invalid, found the following errors:
1) shopify_orders.financial_status Check that field financial_status only 
contains enum values ['paid', 'partially_refunded', 'refunded', 'pending']: 
Actual invalid_count(financial_status) was 1, expected = 0
2) shopify_order_lines Line discount cannot exceed gross line total (catches 
unsplit order-level vouchers).: Actual custom_sql(shopify_order_lines) was 1, 
expected = 0
Contract test failed; dbt was not executed.
make: *** [Makefile:93: demo-fail] Error 4
```

The CLI exits 4 and Make returns non-zero. All 13 rows from the red batch remain in landing for triage. The vault and mart still reflect the last successful build. [Inspect or reset the failed run](operations.md) before starting another demonstration.

## 2. PostgreSQL drift scenarios & NiceGUI

`make preview` prints a terminal summary. `make ui` starts [the dashboard](http://127.0.0.1:8080). Neither command needs PostgreSQL. `make preview` writes nothing. `make ui` loads the current sample into an isolated scratch DuckDB file and runs the reviewed source contracts' property and quality checks with `datacontract-cli`. It reads the saved policies for the drift experiment but does not change them or access the CLI warehouse. Rolling freshness is not checked against the dated samples.

Sandbox checks run in the background. The editable fields come from supported preview rules in the contracts; inspect the full contract output for checks that do not have an editor.

1. Select **Red sample**. Correct `captured` to `paid` and recheck. **STOP** remains because the unsplit `50` discount still exceeds the `A$45` line total. The page shows the actual `datacontract-cli` errors.
2. Try `15`, recheck for **PASS**, then select **Reset Sandbox**.
3. Toggle the POS policy for `pickup_store`: controlled → review, strict → block, availability → discard. `dlt` loads the store rows into the scratch file and the page shows the resulting landing columns. The reviewed policy remains controlled. A sandbox **PASS** covers the selected landing checks, not rolling freshness, vault history or `commercial_margin`; those require separate verification or a pipeline run.

Digital Commerce's standalone PostgreSQL DDL drift exercise (`make demo`) keeps the `customer_orders` contract for Group Finance and Merchandising & Planning. Its source contract has no `loyalty_tier` field.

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

`make demo-postgres` opts into the local SQL source. A connection error stops the run. `make demo-pass` always uses the snapshot, even when the connection variable is set. For the separate checkout drift scan, expect `decisions: []`: the selected tables match the [source contract](../contracts/sources/retail_postgres/contract.odcs.yaml).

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
| Same change under `availability` | `discard` | The row stays, and the uncontracted value is dropped. |
| Rename `customer_id` under `controlled` | `block`, `review` | The old key disappears and a new field appears. Orders could lose their connection to customer history. |

`passed: true` means the scenario got the expected decision. It does not mean a load ran. Each `run` reverts its SQL change. The scenario and the [policy](drift-policies.md) leave the reviewed ODCS file unchanged.

Replace `RUN_ID` with the last `drift_run_id`:

```bash
uv run odcs-control drift explain RUN_ID
make source-down
```

Look for `yes` in the **Review** column for `customer_id`. [Changing that key](contract-governance.md#change-process) requires a plan for existing links and history.

## 3. BigQuery cloud example: OpenTofu + `dbt --target bigquery`

The [deployment guide](gcp-deployment.md#disposable-sandbox) covers optional clients, ADC, costs, and teardown. After `make gcp-up`, use `make gcp-demo-pass` and `make gcp-demo-fail` in place of the local commands. The same models compile offline. Live provisioning and execution need your own project. Review `make gcp-down` even if a step fails.

## Change the domain, not the platform

Replace `contracts/` with agreements for a manufacturer's work orders, a logistics operator's consignments, or a financial firm's accounts. Declare keys, quality rules, and `dv.*` mappings, supply matching samples, and run `uv run odcs-control contracts compile`. Adapt the [source registry](../config/README.md), role projections, and curated reports. Leave `src/odcs_control/` and `terraform/modules/` unchanged when you swap contracts.
