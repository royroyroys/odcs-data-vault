# A trading week at Tally & Twill Group

Friday afternoon, a till comes back online just as Digital Commerce releases a loyalty perk. On Monday, Group Finance will ask two questions: **What shipped? Can we trust the figure?**

| Operational store | Owner | What changes | In this repo |
| --- | --- | --- | --- |
| Online checkout · PostgreSQL | Digital Commerce | Weekly releases add perks or fulfilment statuses | Local `retail_postgres` fixture and reversible [scenarios](../scenarios/) |
| Store POS and returns kiosks · JSON | Retail Operations | Offline tills retry receipts; refunds can arrive as negative sales | [Green and red batches](../sample_data/) for local preview and the GCP sandbox |
| ERP and merchandising · SAP S/4HANA | Supply Chain & Finance | Stock, SKU costs and ledger postings use client-specific keys | Planned SLT feed |
| Loyalty and CRM · Salesforce | Marketing & Customer Experience | Customer IDs differ from checkout; admins add custom fields | Planned change data capture (CDC) |

Data Platform checks landed rows against ODCS v3.2.0 **before** Dataform writes Raw Vault history. Satellites keep previous versions. A separate [product contract](../contracts/products/customer_orders/contract.odcs.yaml) checks the finished online orders mart.

**Start locally:** run `make ui` and open [the dashboard](http://127.0.0.1:8080) for Acts 1 and 3, or compare both batches with `make preview`. Neither writes warehouse data. Act 4 uses local PostgreSQL.

**Optional GCP steps** describe expected results, not a verified deployment. Check the [first-load limitation and setup](gcp-deployment.md#disposable-sandbox) before trying them.

## Act 1 — Monday: normal omnichannel trading

Select **Green sample**. All three [orders](../sample_data/green/orders.json) pass the preview, but would you tell Finance that `385.49` shipped?

| Order | Customer | Status | Total | Shipped sales |
| --- | --- | --- | ---: | ---: |
| `5001` | `1001` | `shipped` | 129.99 | 129.99 |
| `5002` | `1001` | `processing` | 45.50 | 0.00 |
| `5003` | `1002` | `pending` | 210.00 | 0.00 |

Only **129.99** shipped. Finance needs refunds and ledger adjustments to calculate recognised net revenue. Merchandising & Planning needs costs and returns to calculate margin.

**GCP:** `make demo-pass` appends the batch via `dlt`. After `datacontract-cli` passes, look for `hub_customer`, `hub_order`, `link_customer_order`, both detail Satellites and Hub assertions in `dataform_actions`.

The JSON sandbox stops at the vault. The [PostgreSQL pipeline](architecture.md#from-checkout-to-a-report) builds `information_marts.customer_orders` from the latest Satellite rows. The two samples are independent: do not join them just because their IDs match.

## Act 2 — Wednesday: a loyalty upgrade

Merchandising asks whether customer `1002` has always been gold. Overwriting the customer record would erase the answer.

**GCP:** run this query after each step, using the default dataset names:

```sql
SELECT h.customer_id, s.loyalty_tier, s.load_dts
FROM `odcs_demo_raw_vault.hub_customer` AS h
JOIN `odcs_demo_raw_vault.sat_customer_details` AS s USING (hk_customer)
WHERE h.customer_id = 1002
ORDER BY s.load_dts;
```

| Step | Expected history for `1002` |
| --- | --- |
| After Act 1 | One `silver` row |
| Repeat `make demo-pass` unchanged | Still one row. Landing grows, but no duplicate vault version should appear. |
| Change only `1002`'s `loyalty_tier` to `gold` in [green customers](../sample_data/green/customers.json) and repeat `make demo-pass` | Same Hub key, two Satellite rows: `silver` then `gold` |

This tests **idempotency**: replaying unchanged data should add no vault rows. The [Satellite](../dataform/definitions/generated/sandbox.js) checks the key and a fingerprint of the attributes (`hashdiff`). `load_dts` records when the warehouse saw the tier. Proving the tier at purchase also requires the effective date from the source.

## Act 3 — Friday: a broken till release

Select **Red sample**. Both [receipts](../sample_data/red/orders.json) have the right field types. Neither should enter the vault.

| Order | Value | Contract breach |
| --- | --- | --- |
| `9001` | `order_status: teleported` | Not in `pending`, `processing`, `shipped`, `cancelled` |
| `9002` | `order_total: -19.99` | Below the minimum of zero. The SQL check also requires zero negative totals. |

Correct `9001` to `shipped` and recheck. **STOP** remains until both issues are resolved. Try `0` for `9002` to test the boundary, then **Reset**. In production, confirm the receipt with Retail Operations rather than guessing a correction.

**GCP:** `make demo-fail` appends both rows to `odcs_demo.orders` for investigation. The [gate](../contracts/showcase/sandbox_retail/contract.odcs.yaml) tests enums, row-count and null metrics, and SQL. Look for a non-zero `contract_test.returncode` with actual violations, `halted` and **no** `dataform_run`. The Make target alone cannot distinguish a breach from a setup error.

Check that Act 2's history is unchanged. [Clean up the sandbox](gcp-deployment.md#cleanup) even if a step failed.

## Act 4 — Friday: an unannounced seasonal column

Unlike a new status code, a new nullable column need not interrupt trading. The POS contract already includes `loyalty_tier`; the **online checkout** contract does not.

### Start the disposable source

Use [uv and Docker Compose](local-development.md#prerequisites) in a fresh shell with port 5432 free. Use only the synthetic fixture.

```bash
uv sync --extra pipeline
set -a; . ./.env.example; set +a
make source-up
uv run odcs-control drift scan retail_postgres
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
| Add `customers.loyalty_tier` under `controlled` | `review` | `dlt` can land it while the team reviews a pull request. [Dataform staging](../dataform/definitions/staging/stg_customers.sqlx) selects only approved fields. |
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

## Change the domain, not the platform

Replace `contracts/` with agreements for a manufacturer's work orders, a logistics operator's consignments or a financial firm's accounts. Declare keys, quality rules and `dv.*` mappings, supply matching samples and run `uv run odcs-control contracts compile`. Adapt source configuration and curated reports, not `src/odcs_control/` or `terraform/modules/`.
