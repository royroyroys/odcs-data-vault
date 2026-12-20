# A trading week at Tally & Twill Group

Commercial Analytics wants to compare online and store margin. Four simulated systems supply six [feeds](../sample_data/green/). Only a temporary local server receives HTTP requests. No vendor services, live customer information or SaaS accounts are involved.

## 1. 60-second local showcase: DuckDB + dbt 2.0, zero cloud

Run `make setup` with Make and uv 0.14.x, then `make demo-pass`. Use a new `DUCKDB_PATH` if upgrading from an earlier sandbox. The default `.artifacts/warehouse.duckdb` is disposable. No Docker, Google credentials or OpenTofu are needed.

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

The 83 dbt results are 27 models and 56 tests. Open the file read-only and close the session before another load. For example:

```bash
uv run --extra pipeline python -c "import duckdb; print(duckdb.connect('.artifacts/warehouse.duckdb', read_only=True).sql('select * from odcs_demo_information_marts.commercial_margin order by order_line_id'))"
```

```sql
SELECT channel, loyalty_tier, COUNT(*) AS lines,
       SUM(net_merchandise_sales_ex_gst) AS sales, SUM(gross_margin_aud) AS margin
FROM odcs_demo_information_marts.commercial_margin
GROUP BY channel, loyalty_tier ORDER BY channel, loyalty_tier;
```

| Channel | Cohort | Lines | Sales (AUD) | Margin (AUD) |
| --- | --- | ---: | ---: | ---: |
| online | Gold | 2 | 200.00 | 110.00 |
| pos | Gold | 1 | 50.00 | 30.00 |
| pos | Silver | 1 | 50.00 | 17.50 |

Online order `5001` has a gross total of A$280. Remove A$10 shipping, an A$50 gift card and A$20 GST: A$200 merchandise sales remain. The [mart](../dbt/models/marts/commercial_margin.sql) uses the source's net amount after discounts and refunds, subtracting landed unit cost times retained quantity. It excludes cancelled, pending and fully refunded orders. Use `gross_margin_aud` for merchandise margin at **current** cost and cohort, not statutory net profit. `net_margin_aud` is a deprecated alias. Count distinct `order_hk`, not local order numbers.

### Wednesday: a loyalty upgrade

Three systems use customer number `1001`. The [same-as Link](../dbt/models/raw_vault/lnk_customer_same_as.sql) connects `SFDC:1001` to `SHOP:1002` and `POS:1001` via explicit references. `SHOP:1001` belongs to a different contact. Query the history:

```sql
SELECT h.customer_bk, s.shopify_customer_ref, s.loyalty_tier, s._load_dts
FROM odcs_demo_raw_vault.hub_customer AS h
JOIN odcs_demo_raw_vault.sat_customer_salesforce AS s USING (customer_hk)
WHERE h._record_source = 'SFDC' AND h.customer_bk = '1001'
ORDER BY s._load_id;
```

Replay `make demo-pass`: landing grows from 19 to 38 rows; the 19 Hub, 18 Link, 28 Satellite and four mart rows stay unchanged. Change only `Silver` to `Platinum` in the first synthetic contact, then repeat. The old tier remains, one Satellite row is added and line `104` moves cohort. Restore the file afterwards. `_load_dts` records processing time, not the tier's effective date.

### Thursday: a seasonal SKU has no cost

The [integration test](../tests/integration/test_duckdb.py) changes line `101` to `SEASONAL-NEW` in an isolated copy. To reproduce it, copy the six green files to `.artifacts/seasonal/`, change that line's `sku`, then run:

```bash
DUCKDB_PATH=.artifacts/seasonal.duckdb uv run --extra pipeline odcs-control sandbox run .artifacts/seasonal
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

The CLI exits 4 and Make returns non-zero. Thirteen rows remain in landing for triage. The gate scans all loads: replaying green cannot hide rejected data. Do not bypass the gate by invoking dbt directly. `make demo-reset` deletes the selected file, including any checkout schemas.

## 2. PostgreSQL drift scenarios & NiceGUI

Run `make preview` or `make ui` and open [the dashboard](http://127.0.0.1:8080). Select **Red sample**. Correct `settled` to `paid` and recheck. **STOP** remains until the excessive discount is also corrected. Try `11` and then **Reset**. Toggle the POS policy for `register_extension`: controlled → review, strict → block, availability → discard. This is an in-memory preview; the reviewed policy remains controlled.

Digital Commerce's separate PostgreSQL checkout exercise retains the `customer_orders` contract for Group Finance and Merchandising & Planning. Its source contract does not include `loyalty_tier`.

### Start the disposable source

Use [uv and Docker Compose](local-development.md#prerequisites) in a fresh shell with port 5432 free. Use only the synthetic fixture.

```bash
make setup
set -a; . ./.env.example; set +a
make source-up
# Existing disposable volumes only: make source-reset recreates the entire retail schema.
DUCKDB_PATH=.artifacts/store.duckdb make demo-postgres
uv run odcs-control drift scan retail_postgres
make demo   # PostgreSQL → DuckDB, with live freshness checks
```

`make demo-postgres` opts into the local SQL source; connection errors stop the run rather than falling back. `make demo-pass` always uses the snapshot, even when the connection variable is set. For the separate checkout drift scan expect `decisions: []`: the selected tables match the [source contract](../contracts/sources/retail_postgres/contract.odcs.yaml).

### Compare decisions

```bash
uv run odcs-control scenarios run additive-attribute --policy controlled
uv run odcs-control scenarios run additive-attribute --policy strict
uv run odcs-control scenarios run additive-attribute --policy availability
uv run odcs-control scenarios run business-key-change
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
