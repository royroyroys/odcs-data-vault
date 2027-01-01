# A trading week at Tally & Twill Group

Follow Commercial Analytics through a week of comparing online and store margin, using six [feeds](../sample_data/green/) from four simulated systems. HTTP requests go only to a temporary local server; no vendor services, real customer data or SaaS accounts are involved. Start with the [README quick start](../README.md#try-it-locally).

## 1. Local walkthrough: DuckDB and dbt 2.0

You need only Make and uv 0.14.x. The counts below assume a fresh DuckDB file and the default `DATASET_PREFIX=odcs_demo`. If you have already run `make demo-pass`, run only `make inspect`.

```bash
make setup
export PATH="$(uv tool dir --bin):$PATH"  # For direct CLI calls outside Make
export RUNTIME__DLTHUB_TELEMETRY=false DBT_SEND_ANONYMOUS_USAGE_STATS=false
export RUNTIME__LOG_LEVEL=WARNING
make demo-pass
make inspect
```

To keep this walkthrough separate from other experiments, [choose a local file](operations.md#choose-a-local-file) before the first load.

### Monday: reconcile margin

Commercial Analytics uses merchandise margin by channel and loyalty tier to decide where promotional spend goes. Each source has a sample file:

| Export | What to look for |
| --- | --- |
| [Shopify headers](../sample_data/green/shopify_orders.json) and [lines](../sample_data/green/shopify_order_lines.json) | A temporary `127.0.0.1` server serves `/api/v1/orders?page=1` and `/api/v1/order_lines?page=1`. With two rows per page, the client fetches two header pages and three line pages. `agency_checkout_extension` stays in Landing. |
| [Store headers](../sample_data/green/pos_orders.json) and [lines](../sample_data/green/pos_order_lines.json) | The default run uses the JSON snapshot. `make demo-postgres` reads the [same records](../fixtures/postgres/004_pos.sql) in a read-only PostgreSQL transaction. Store order `5001` and online order `5001` are different orders. Extra `pickup_store` values such as `MEL-014` land under `controlled` and stay out of staging. |
| [SAP material costs](../sample_data/green/sap_material_cogs.csv) | The CSV combines MARA/MARD/MBEW-style fields and uses a strict schema. Material `000000000000104829` is SKU `104829`. Melbourne and Sydney costs differ, so joining on SKU alone would double-count sales. |
| [Salesforce contacts](../sample_data/green/salesforce_customers.ndjson) | Each NDJSON line is a contact. The `availability` policy drops `campaign_scratch` and the unapproved `customer_mobile` before Landing, so the phone number never becomes a DuckDB column, but the contact still lands. Restricted email digests never reach the mart. |

Every export is checked with `datacontract test` before dbt runs. `uv run odcs-control verify all --target duckdb` reruns both gates without loading anything.

On a fresh run, `make inspect` shows **19 Landing rows**, `pickup_store` present, `customer_mobile` absent and these four eligible lines:

| Channel | Order lines | Net sales | Gross margin |
| --- | --- | ---: | ---: |
| Online | `101`, `102` | A$200.00 | A$110.00 |
| Store | `104` | A$50.00 | A$17.50 |
| Store | `105` | A$50.00 | A$30.00 |
| **Total** | **4** | **A$300.00** | **A$157.50** |

Online order `5001` has a gross total of A$280. Less A$10 shipping, an A$50 gift card and A$20 GST, that leaves A$200 of merchandise sales. The [mart](../dbt/models/marts/commercial_margin.sql) takes the net amount after discounts and refunds and subtracts landed unit cost × retained quantity. Cancelled, pending and fully refunded orders are excluded. `gross_margin_aud` is merchandise margin at **current** cost and cohort, which differs from statutory net profit; `net_margin_aud` is a deprecated alias. Count distinct `order_hk`, because order numbers can repeat across channels.

### Wednesday: a loyalty upgrade

Run `make demo-pass` again. Landing grows from 19 to 38 rows; the 19 Hub, 18 Link, 28 Satellite and four mart rows stay the same.

Next, change one loyalty tier in a temporary copy of the samples and **append** it to your walkthrough database:

```bash
batch=$(mktemp -d)
cp sample_data/green/* "$batch/"
sed '1s/"loyalty_tier": "[^"]*"/"loyalty_tier": "Platinum"/' sample_data/green/salesforce_customers.ndjson > "$batch/salesforce_customers.ndjson"
uv run --extra pipeline odcs-control sandbox run "$batch"
make inspect
```

Three systems use customer number `1001`. The [same-as Link](../dbt/models/raw_vault/lnk_customer_same_as.sql) connects `SFDC:1001` to `SHOP:1002` and `POS:1001` through explicit references. `SHOP:1001` belongs to a different contact.

Look for `Platinum` on line `104` and an unchanged total margin. Only the CRM Satellite grows, from two rows to three, as the [integration test](../tests/integration/test_duckdb.py) checks. Replaying the original green batch now records a return to the previous tier.

### Thursday: a seasonal SKU has no cost

Give line `101` a seasonal SKU with no SAP cost, without touching the fixtures or Monday's warehouse:

```bash
make demo-quarantine
```

Each run starts with a clean `.artifacts/quarantine_demo.duckdb`. Landing passes, and dbt keeps `SEASONAL-NEW` through a left join with a null cost and margin. The [product contract](../contracts/products/commercial_margin/contract.odcs.yaml) rejects the missing `landed_unit_cogs_aud`, so the CLI exits 4 and reports **QUARANTINED (untrusted)**. Do not publish the table or treat the cost as zero. With a real feed, fix the mapping or supply an approved cost snapshot, then rerun both gates.

### Friday: an unsplit order voucher

Run `make demo-fail` last, because the Landing gate checks every batch still in the file. [Line 901](../sample_data/red/shopify_order_lines.json) applies the whole A$50 `WINTER50` order voucher to an A$45 tee, leaving a net amount of minus A$5. The tee's prorated share should be A$15. [Order 9002](../sample_data/red/shopify_orders.json) has `captured`, an unmapped payment-gateway synonym for `paid`.

The CLI exits 4. `make inspect` shows all 13 rejected rows still in Landing for triage. dbt did not run, so the Raw Vault and Consumer Mart still show the last successful build. [Recover from the failed run](operations.md#recover-without-losing-evidence) before loading another green batch.

## Browser contract workbench

`make ui` starts [the workbench](http://127.0.0.1:8080) and builds the visual guide and contract catalogue. It runs the same loader, gates and dbt build as the CLI against a per-session copy of the repository and DuckDB file. Scenarios are available only in the `local` and `ci` environments.

Follow the three steps:

1. **Run the baseline batch.** Six feeds pass Landing, dbt builds the vault and mart, and the consumer gate passes. Expect A$300.00 net sales and A$157.50 gross margin.
2. **Introduce an unexpected field.** POS adds `pickup_store = MEL-014`. It lands, but generated staging leaves it out. Review the proposed YAML addition.
3. **Approve in scratch contract.** The workbench adds the property to the session's ODCS copy, regenerates dbt and infrastructure outputs, exports technical HTML and runs the batch again. Expand the four diffs and open the generated technical page. The POS Satellite records a new version and margin stays the same.

The other buttons each start from a clean session. **Send a bad batch** stops before dbt. **Change a loyalty tier** adds Platinum after Silver in the CRM Satellite history. **Remove a product cost** builds a row with unknown margin and quarantines it. **Reset the workbench** recreates the session copy.

**Technical run evidence** shows commands and output; **Advanced / paths and CLI run history** shows scratch paths and saved CLI runs. **Visual guide** opens the page that `make docs-export` builds.

## 2. PostgreSQL drift scenarios

`make demo` is Digital Commerce's separate PostgreSQL schema drift exercise. It builds the `customer_orders` product for Group Finance and Merchandising & Planning from a source contract with no `loyalty_tier` field.

### Start the disposable source

You need [uv and Docker Compose](local-development.md#prerequisites) and a fresh shell with port 5432 free. Use only the synthetic fixture.

```bash
make setup
export PATH="$(uv tool dir --bin):$PATH"
set -a; . ./.env.example; set +a
make source-up
```

If an older disposable volume lacks the POS tables, `make source-reset` reloads the fixtures. **It drops and recreates the entire `retail` schema.** The two examples below use separate DuckDB files, so neither inherits a red batch from the walkthrough.

```bash
DUCKDB_PATH=.artifacts/store.duckdb make demo-postgres
uv run --extra pipeline odcs-control drift scan retail_postgres
DUCKDB_PATH=.artifacts/checkout.duckdb make demo
```

`make demo-postgres` reads POS from the local database and stops on a connection error. `make demo-pass` always uses the snapshot, even when the connection variable is set. The checkout drift scan should print `decisions: []`, because the tables match the [source contract](../contracts/sources/retail_postgres/contract.odcs.yaml).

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
| Same change under `availability` | `discard` | The row lands without the uncontracted value. |
| Rename `customer_id` under `controlled` | `block`, `review` | The old key disappears and a new field appears. Orders could lose their link to customer history. |

`passed: true` means the scenario produced the expected decision; no data is loaded. Each `run` reverts its SQL change, and neither the scenario nor the [policy](drift-policies.md) edits the ODCS file.

Replace `RUN_ID` with the last `drift_run_id`:

```bash
uv run odcs-control drift explain RUN_ID
make source-down
```

Look for `yes` in the **Review** column for `customer_id`. [Changing that key](contract-governance.md#change-process) needs a plan for existing Links and history.

## 3. BigQuery: OpenTofu and `dbt --target bigquery`

The [deployment guide](gcp-deployment.md#disposable-sandbox) covers the extra clients, ADC, costs and teardown. After `make gcp-up`, use `make gcp-demo-pass` and `make gcp-demo-fail` in place of the local commands, which needs your own Google Cloud project. Run `make gcp-down` and review its plan even if a step fails.

## Other industries

The [template guide](using-as-a-template.md) explains how to swap a source provider or the whole business domain, for example manufacturing work orders, logistics consignments or financial services accounts.
