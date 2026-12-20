# A trading week at Tally & Twill Group

Commercial Analytics wants to compare online and store margin. Three simulated systems supply four [JSON exports](../sample_data/green/). No API calls, live customer information or SaaS accounts are involved.

## 1. 60-second local showcase: DuckDB + dbt 2.0, zero cloud

Run `make setup` with Make and uv 0.14.x, then `make demo-pass`. Use a new `DUCKDB_PATH` if upgrading from the previous POS sandbox. The default `.artifacts/warehouse.duckdb` is disposable. No Docker, Google credentials or OpenTofu are needed.

### Monday: reconcile margin

| Export | What to look for |
| --- | --- |
| [Shopify headers](../sample_data/green/shopify_orders.json) and [lines](../sample_data/green/shopify_order_lines.json) | The controlled policy lets `agency_checkout_extension` land, but the generated staging projection excludes it. |
| [SAP material costs](../sample_data/green/sap_material_cogs.json) | Strict schema. Material `000000000000104829` is SKU `104829`. Its Melbourne and Sydney costs differ. Joining on SKU alone would double count sales. |
| [Salesforce contacts](../sample_data/green/salesforce_customers.json) | Availability discards `campaign_scratch` but keeps the contact. Restricted email digests never enter the mart. |

Data Platform gates every export with `datacontract test` before running dbt. The dated samples check properties and quality, not rolling freshness. `uv run odcs-control verify all --target duckdb` repeats both gates without appending records.

Captured DuckDB output after compilation:

```text
$ make demo-pass
...
dlt appended salesforce_customers, sap_material_cogs, shopify_order_lines, shopify_orders to duckdb:odcs_demo
contract_test: PASS
Verified: salesforce_customers, sap_material_cogs, shopify_orders
dbt_build: PASS
Summary: 46 total | 46 success
product_contract: PASS
🟢 Data contract is valid. Ran 37 checks. Took 0.530682 seconds.
```

The 46 dbt results are 14 models and 32 tests. Open the file read-only and close the session before another load. For example:

```bash
uv run --extra pipeline python -c "import duckdb; print(duckdb.connect('.artifacts/warehouse.duckdb', read_only=True).sql('select * from odcs_demo_information_marts.commercial_margin order by order_line_id'))"
```

```sql
SELECT channel, loyalty_tier, COUNT(*) AS lines,
       SUM(net_merchandise_sales_ex_gst) AS sales, SUM(net_margin_aud) AS margin
FROM odcs_demo_information_marts.commercial_margin
GROUP BY channel, loyalty_tier ORDER BY channel, loyalty_tier;
```

| Channel | Cohort | Lines | Sales (AUD) | Margin (AUD) |
| --- | --- | ---: | ---: | ---: |
| online | Gold | 2 | 200.00 | 110.00 |
| pos | Gold | 1 | 50.00 | 30.00 |
| pos | Silver | 1 | 50.00 | 17.50 |

Order `5001` has a gross total of A$280. Remove A$10 shipping, an A$50 gift card and A$20 GST: A$200 merchandise sales remain. The [mart](../dbt/models/marts/commercial_margin.sql) uses the source's net amount after discounts and refunds, subtracting landed unit cost times retained quantity. It excludes cancelled, pending and fully refunded orders. This is merchandise margin at **current** cost and cohort, not statutory net profit.

### Wednesday: a loyalty upgrade

The two customer keys `1001` have different collision codes. Contact `SFDC:1001` maps to `SHOP:1002` via `shopify_customer_ref`, not `SHOP:1001`. Query the history:

```sql
SELECT h.customer_bk, s.shopify_customer_ref, s.loyalty_tier, s._load_dts
FROM odcs_demo_raw_vault.hub_customer AS h
JOIN odcs_demo_raw_vault.sat_salesforce_customers AS s USING (customer_hk)
WHERE h._record_source = 'SFDC' AND h.customer_bk = '1001'
ORDER BY s._load_id;
```

Replay `make demo-pass`: landing grows from 19 to 38 rows; the 15 Hub, 14 Link, 19 Satellite and four mart rows stay unchanged. Change only `Silver` to `Platinum` in the first synthetic contact, then repeat. The old tier remains, one Satellite row is added and line `104` moves cohort. Restore the file afterwards. `_load_dts` records processing time, not the tier's effective date.

### Thursday: a seasonal SKU has no cost

The [integration test](../tests/integration/test_duckdb.py) changes line `101` to `SEASONAL-NEW` in an isolated copy. To reproduce it, copy the four green files to `.artifacts/seasonal/`, change that line's `sku`, then run:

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

The CLI exits 4 and Make returns non-zero. Seven rows remain in landing for triage. The gate scans all loads: replaying green cannot hide rejected data. Do not bypass the gate by invoking dbt directly. `make demo-reset` deletes the selected file, including any checkout schemas.

## 2. PostgreSQL drift scenarios & NiceGUI

Run `make preview` or `make ui` and open [the dashboard](http://127.0.0.1:8080). Select **Red sample**. Correct `settled` to `paid` and recheck. **STOP** remains until the excessive discount is also corrected. Try `11` and then **Reset**. This is an in-memory preview of selected rules, not a warehouse repair.

Digital Commerce's separate PostgreSQL checkout exercise retains the `customer_orders` contract for Group Finance and Merchandising & Planning. Its source contract does not include `loyalty_tier`.

### Start the disposable source

Use [uv and Docker Compose](local-development.md#prerequisites) in a fresh shell with port 5432 free. Use only the synthetic fixture.

```bash
make setup
set -a; . ./.env.example; set +a
make source-up
uv run odcs-control drift scan retail_postgres
make demo   # PostgreSQL → DuckDB, with live freshness checks
```

Expect `decisions: []`: the selected tables match the [source contract](../contracts/sources/retail_postgres/contract.odcs.yaml).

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

Replace `contracts/` with agreements for a manufacturer's work orders, a logistics operator's consignments or a financial firm's accounts. Declare keys, quality rules and `dv.*` mappings, supply matching samples and run `uv run odcs-control contracts compile`. Adapt source configuration and curated reports, not `src/odcs_control/` or `terraform/modules/`.
