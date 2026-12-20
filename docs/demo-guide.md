# A trading week at Tally & Twill Group

Friday afternoon, a till comes back online just as Digital Commerce releases a loyalty perk. On Monday, Group Finance will ask two questions: **What shipped? Can we trust the figure?**

| Operational store | Owner | What changes | In this repo |
| --- | --- | --- | --- |
| Online checkout · PostgreSQL | Digital Commerce | Weekly releases add perks or fulfilment statuses | Local `retail_postgres` fixture and reversible [scenarios](../scenarios/) |
| Store POS and returns kiosks · JSON | Retail Operations | Offline tills retry receipts; refunds can arrive as negative sales | [Green and red batches](../sample_data/) for DuckDB or BigQuery |
| ERP and merchandising · SAP S/4HANA | Supply Chain & Finance | Stock, SKU costs and ledger postings use client-specific keys | Planned SLT feed |
| Loyalty and CRM · Salesforce | Marketing & Customer Experience | Customer IDs differ from checkout; admins add custom fields | Planned change data capture (CDC) |

Data Platform checks landed rows against ODCS v3.2.0 **before** dbt writes Raw Vault history. A separate [product contract](../contracts/products/customer_orders/contract.odcs.yaml) checks the finished mart. Group Finance and Merchandising & Planning get one current row per order.

## 1. 60-second local showcase: DuckDB + dbt 2.0, zero cloud

Use Make and uv 0.14.x from the repository root. After `make setup`, run `make demo-pass`. The default `.artifacts/warehouse.duckdb` is disposable; set `DUCKDB_PATH` to isolate another file. No Docker or cloud account is needed.

### Monday: normal omnichannel trading

All three [orders](../sample_data/green/orders.json) pass the gate, but would you tell Finance that `385.49` shipped?

| Order | Customer | Status | Total | Shipped sales |
| --- | --- | --- | ---: | ---: |
| `5001` | `1001` | `shipped` | 129.99 | 129.99 |
| `5002` | `1001` | `processing` | 45.50 | 0.00 |
| `5003` | `1002` | `pending` | 210.00 | 0.00 |

Only **129.99** shipped. Finance needs refunds and ledger adjustments to calculate recognised net revenue. Merchandising & Planning needs costs and returns to calculate margin.

Captured output after contract compilation:

```text
$ make demo-pass
...
uv run --extra pipeline odcs-control sandbox run sample_data/green
dlt appended customers, orders to duckdb:odcs_demo
contract_test: PASS
🟢 Data contract is valid. Ran 42 checks. Took 0.630311 seconds.
dbt_build: PASS
Summary: 22 total | 22 success
product_contract: PASS
🟢 Data contract is valid. Ran 21 checks. Took 0.599417 seconds.
```

The 22 dbt results are eight models and 14 tests. The JSON mart is `odcs_demo_information_marts.customer_orders`; the [PostgreSQL pipeline](architecture.md#from-checkout-to-a-report) uses `information_marts.customer_orders`. These are independent feeds. Do not join them just because their IDs match. The dated sample checks properties and quality, not a rolling 24-hour freshness SLA. `uv run odcs-control verify all --target duckdb` repeats both sample gates without appending rows.

### Wednesday: a loyalty upgrade

Merchandising asks whether customer `1002` has always been gold. Overwriting the customer record would erase the answer.

Run this query after each step in a read-only DuckDB session. Close it between loads. For example, `uv run --extra pipeline python -c "import duckdb; print(duckdb.connect('.artifacts/warehouse.duckdb', read_only=True).sql('select * from odcs_demo_information_marts.customer_orders'))"` reads the mart.

```sql
SELECT h.customer_id, s.loyalty_tier, s._load_dts
FROM odcs_demo_raw_vault.hub_customer AS h
JOIN odcs_demo_raw_vault.sat_customer_details AS s USING (customer_hk)
WHERE h.customer_id = 1002
ORDER BY s._load_id;
```

| Step | Expected history for `1002` |
| --- | --- |
| After the first load | One `silver` row |
| Repeat `make demo-pass` unchanged | Still one row. Landing grows, but no duplicate vault version should appear. |
| Change only `1002`'s `loyalty_tier` to `gold` in [green customers](../sample_data/green/customers.json) and repeat `make demo-pass` | Same Hub key, two Satellite rows: `silver` then `gold` |

Restore your sample edit afterwards. The [Satellite](../dbt/models/raw_vault/sat_customer_details.sql) compares adjacent fingerprints (`hashdiff`) in load order. `_load_dts` records warehouse processing time, not the effective date of a tier. The [automated test](../tests/integration/test_duckdb.py) changes an email in a temporary copy and checks that both affected orders show the new email while the old Satellite row remains.

### Friday: a broken till release

Run `make demo-fail` last. Both [receipts](../sample_data/red/orders.json) have the right field types. Neither should enter the vault.

| Order | Value | Contract breach |
| --- | --- | --- |
| `9001` | `order_status: teleported` | Not in `pending`, `processing`, `shipped`, `cancelled` |
| `9002` | `order_total: -19.99` | Below the minimum of zero. The SQL check also requires zero negative totals. |

Captured output:

```text
$ make demo-fail
uv run --extra pipeline odcs-control sandbox run sample_data/red
dlt appended customers, orders to duckdb:odcs_demo
contract_test: FAIL
🔴 Data contract is invalid, found the following errors:
1) orders.order_status Check that field order_status only contains enum values
['pending', 'processing', 'shipped', 'cancelled']: Actual
invalid_count(order_status) was 1, expected = 0
2) orders.order_total Check that field order_total has a minimum of 0: Actual
invalid_count(order_total) was 1, expected = 0
3) orders Reject any order with a negative total before it reaches the raw
vault.: Actual custom_sql(orders) was 1, expected = 0
Contract test failed; dbt was not executed.
make: *** [Makefile:89: demo-fail] Error 4
```

The CLI exits 4; Make returns non-zero. The [gate](../contracts/showcase/sandbox_retail/contract.odcs.yaml) scans all landing rows, so replaying green cannot hide bad data. Check that history and the mart are unchanged. `make demo-reset` deletes the whole selected file, including any checkout schemas. Do not bypass the gate by running dbt directly on failed data.

## 2. PostgreSQL drift scenarios & NiceGUI

Run `make preview` or `make ui` and open [the dashboard](http://127.0.0.1:8080). Select **Red sample**. Correct `9001` to `shipped` and recheck. **STOP** remains until both issues are resolved. Try `0` for `9002` to test the boundary, then **Reset**. These in-memory exercises never repair the warehouse. In production, confirm the receipt with Retail Operations rather than guessing a correction.

Unlike a new status code, a new nullable column need not interrupt trading. The POS contract already includes `loyalty_tier`; the **online checkout** contract does not.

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

**Monday's answer:** publish the online report without the new loyalty field. Flag the rejected till batch and the time of the last good store load. Missing sales are not zero sales.

## 3. BigQuery cloud example: OpenTofu + `dbt --target bigquery`

The [deployment guide](gcp-deployment.md#disposable-sandbox) covers optional clients, ADC, costs and teardown. After `make gcp-up`, use `make gcp-demo-pass` and `make gcp-demo-fail` in place of the local commands. The same models compile offline; live provisioning and execution require your own project. Review `make gcp-down` even if a step fails.

## Change the domain, not the platform

Replace `contracts/` with agreements for a manufacturer's work orders, a logistics operator's consignments or a financial firm's accounts. Declare keys, quality rules and `dv.*` mappings, supply matching samples and run `uv run odcs-control contracts compile`. Adapt source configuration and curated reports, not `src/odcs_control/` or `terraform/modules/`.
