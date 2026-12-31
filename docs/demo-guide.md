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
make inspect
```

To keep this walkthrough separate from other experiments, [choose a local file](operations.md#choose-a-local-file) before the first load. Run the red batch last: the Landing gate checks every batch that is still in the file.

### Monday: reconcile margin

These channel and loyalty totals show true merchandise margin, which is the figure Commercial Analytics uses when deciding where promo spend should go. Each source has a matching sample. Here is what to look for:

| Export | What to look for |
| --- | --- |
| [Shopify headers](../sample_data/green/shopify_orders.json) and [lines](../sample_data/green/shopify_order_lines.json) | A temporary `127.0.0.1` server serves `/api/v1/orders?page=1` and `/api/v1/order_lines?page=1`. Two rows per page force the client to fetch two header pages and three line pages. `agency_checkout_extension` stays in Landing. |
| [Store headers](../sample_data/green/pos_orders.json) and [lines](../sample_data/green/pos_order_lines.json) | The default run uses the JSON snapshot. `make demo-postgres` reads the [same records](../fixtures/postgres/004_pos.sql) in a read-only PostgreSQL transaction. Store order `5001` is a different order from online order `5001`. Extra `pickup_store` values such as `MEL-014` land under `controlled` and stay out of staging. |
| [SAP material costs](../sample_data/green/sap_material_cogs.csv) | The CSV drop combines MARA/MARD/MBEW-style fields and uses a strict schema. Material `000000000000104829` is SKU `104829`. Melbourne and Sydney costs differ, so joining on SKU alone would double-count sales. |
| [Salesforce contacts](../sample_data/green/salesforce_customers.ndjson) | Each NDJSON line is a contact. The availability policy discards `campaign_scratch` and the unapproved `customer_mobile` before Landing, so that personal field never becomes a DuckDB column. The contact itself still lands. Restricted email digests never enter the mart. |

Data Platform checks every export with `datacontract test` before dbt runs. These dated samples check properties and quality. They do not check rolling freshness. `uv run odcs-control verify all --target duckdb` repeats both gates without appending records.

`make inspect` reads all six counts, both drift outcomes and the four eligible lines without running SQL yourself. On a fresh run expect **19 Landing rows**, `pickup_store` present and `customer_mobile` absent. Check the channel and loyalty breakdown against these lines:

| Channel | Order lines | Net sales | Gross margin |
| --- | --- | ---: | ---: |
| Online | `101`, `102` | A$200.00 | A$110.00 |
| Store | `104` | A$50.00 | A$17.50 |
| Store | `105` | A$50.00 | A$30.00 |
| **Total** | **4** | **A$300.00** | **A$157.50** |

Online order `5001` has a gross total of A$280. Remove A$10 shipping, an A$50 gift card, and A$20 GST, and A$200 merchandise sales remain. The [mart](../dbt/models/marts/commercial_margin.sql) uses the source's net amount after discounts and refunds, then subtracts landed unit cost times retained quantity. Cancelled, pending, and fully refunded orders stay out of the table. Use `gross_margin_aud` for merchandise margin at **current** cost and cohort. That figure is merchandise margin, and statutory net profit is a different measure. `net_margin_aud` is a deprecated alias. Count distinct `order_hk`, because local order numbers can repeat across channels.

### Wednesday: a loyalty upgrade

Replay `make demo-pass` once. Landing grows from 19 to 38 rows. The 19 Hub, 18 Link, 28 Satellite, and four mart rows stay unchanged.

Now change one loyalty tier in a temporary copy. Leave the reviewed samples untouched. This command **appends** the modified batch to your walkthrough database.

```bash
batch=$(mktemp -d)
cp sample_data/green/* "$batch/"
sed '1s/"loyalty_tier": "[^"]*"/"loyalty_tier": "Platinum"/' sample_data/green/salesforce_customers.ndjson > "$batch/salesforce_customers.ndjson"
uv run --extra pipeline odcs-control sandbox run "$batch"
make inspect
```

Three systems use customer number `1001`. The [same-as Link](../dbt/models/raw_vault/lnk_customer_same_as.sql) connects `SFDC:1001` to `SHOP:1002` and `POS:1001` through explicit references. `SHOP:1001` belongs to a different contact.

Look for `Platinum` on line `104` and unchanged total margin. In the Raw Vault only the CRM Satellite grows, from two rows to three. The [integration test](../tests/integration/test_duckdb.py) checks that history. Replaying the original green batch now records a return to the previous tier.

### Thursday: a seasonal SKU has no cost

Give line `101` a seasonal SKU with no SAP cost, without editing a fixture or affecting Monday's warehouse:

```bash
make demo-quarantine
```

Each run starts with a clean `.artifacts/quarantine_demo.duckdb`. Landing passes. dbt keeps `SEASONAL-NEW` through a left join, with null cost and margin. The [product agreement](../contracts/products/commercial_margin/contract.odcs.yaml) rejects the missing `landed_unit_cogs_aud`. The CLI exits 4 and reports **QUARANTINED (untrusted)**. The table stays in the isolated file; do not publish it or assume a zero cost. In a real feed, correct the mapping or supply an approved cost snapshot, then rerun both gates.

### Friday: an unsplit order voucher

Run `make demo-fail` last. [Line 901](../sample_data/red/shopify_order_lines.json) applies the A$50 `WINTER50` order voucher to an A$45 tee, leaving a negative A$5 net amount. The tee's prorated share is A$15. [Order 9002](../sample_data/red/shopify_orders.json) has `captured`, an unmapped payment-gateway synonym for `paid`.

The CLI exits 4 and Make returns non-zero. Run `make inspect`: all 13 rejected rows remain in Landing for triage. dbt did not run, so the Raw Vault and Consumer Mart still reflect the last successful build. [Recover from the failed run](operations.md#recover-without-losing-evidence) before loading another green batch.

## Browser contract workbench

`make ui` starts [the workbench](http://127.0.0.1:8080) and assembles the visual guide and technical contract catalogue. The interface calls the same loader, contract gates and dbt build as the CLI, using a session-scoped repository copy and DuckDB file. Scenarios run in the background and are enabled only for `local` and `ci`. Rolling freshness is not checked against the dated samples.

Follow the reviewed-change sequence:

1. **Run the agreed batch.** Six feeds pass Landing, dbt builds the vault and mart, and the consumer gate passes. Expect A$300.00 net sales and A$157.50 gross margin.
2. **Introduce an unexpected field.** POS adds `pickup_store = MEL-014`. It appears in Landing but not generated staging. Review the proposed YAML addition.
3. **Approve in scratch contract.** The service adds the property to the session ODCS copy, regenerates dbt and infrastructure outputs, exports technical HTML and runs the approved batch. Expand the four diffs and open the generated technical page. The POS Satellite records the new projection while margin stays unchanged.

The supporting actions each start from a clean session state. **Send a bad batch** stops before dbt. **Change a loyalty tier** replays a batch, preserves Silver and appends Platinum to CRM Satellite history. **Remove a product cost** builds a row with unknown margin and quarantines publication. **Reset the workbench** deletes and recreates only the session scratch state.

Open **Technical run evidence** for commands and output, or **Advanced / paths and CLI run history** for scratch paths and saved CLI runs. The **Visual guide** link opens the same static homepage produced by `make docs-export`, alongside the full datacontract-cli HTML reference.

## 2. PostgreSQL drift scenarios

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

The [template guide](using-as-a-template.md) separates a provider change from a new business model. It shows which parts to reuse for manufacturing work orders, logistics consignments or financial services accounts.
