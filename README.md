# Tally & Twill Group: ODCS Data Vault

**Friday, before the winter sale.** Online and store sales look strong. Did a checkout extension send discounts in cents? Is every seasonal SKU costed? What margin did each loyalty cohort earn?

Run **DuckDB and dbt 2.0** locally with four ingestion patterns: paginated HTTP, operational SQL, batch CSV and NDJSON. All sources are synthetic. The HTTP server runs only on loopback; the default POS snapshot needs no database server. BigQuery is an optional deployment of the same models.

**Invariant:** the reviewed ODCS contract defines the agreement, `dlt` enforces runtime drift behaviour, and neither silently regenerates the other.

<a id="try-it-locally"></a>

## 1. 60-second local showcase: DuckDB + dbt 2.0, zero cloud

From the repository root with Make and [uv 0.14.x](https://docs.astral.sh/uv/getting-started/installation/), start with a fresh DuckDB file. No GCP credentials, Docker or OpenTofu required.

```bash
make setup       # First install downloads tools; automatic in the devcontainer
make demo-pass   # Load six feeds, check four agreements, build and verify commercial_margin
```

The default file is `.artifacts/warehouse.duckdb`. To keep an existing warehouse, set `export DUCKDB_PATH=.artifacts/walkthrough.duckdb` **before** running the demo. With Python and the packages cached, `UV_OFFLINE=1 make setup` works offline.

The green batch has 19 landing rows. Four eligible lines yield **A$300.00 net merchandise sales and A$157.50 gross margin**. [Query the result by channel and loyalty tier](docs/demo-guide.md#monday-reconcile-margin) before trying the failure case.

| Try next | Expected result |
| --- | --- |
| `make demo-pass` again | Landing grows to 38 rows. Vault history and the four margin lines stay unchanged. |
| `make demo-fail` | **Expected non-zero exit.** An invalid status and an excessive discount stop the run before dbt. The 13 new rows remain in landing. |
| [Try an uncosted SKU](docs/demo-guide.md#thursday-a-seasonal-sku-has-no-cost) in a separate file | Landing passes and dbt builds the mart. The [consumer contract](contracts/products/commercial_margin/contract.odcs.yaml) rejects the missing cost and flags the mart as untrusted. |

**After a red run**, another green load cannot hide rejected rows. Choose a fresh file or run `make demo-reset` only if the selected database is disposable. It deletes **all schemas in that file**, including any checkout data. See [failure diagnosis and recovery](docs/operations.md).

Captured DuckDB output (excerpts):

```text
$ make demo-pass
Transports: commerce_online=rest_api, commerce_pos=json_fallback, erp=csv_batch, crm=ndjson_export
dlt appended shopify_orders, shopify_order_lines, pos_orders, pos_order_lines, sap_material_cogs, salesforce_customers to duckdb:odcs_demo
contract_test: PASS
Verified: shopify_orders, pos_orders, sap_material_cogs, salesforce_customers
dbt_build: PASS
Summary: 83 total | 83 success
product_contract: PASS
🟢 Data contract is valid. Ran 43 checks. Took 0.534959 seconds.

$ make demo-fail
Transports: commerce_online=rest_api, commerce_pos=json_fallback, erp=csv_batch, crm=ndjson_export
dlt appended shopify_orders, shopify_order_lines, pos_orders, pos_order_lines, sap_material_cogs, salesforce_customers to duckdb:odcs_demo
contract_test: FAIL
🔴 Data contract is invalid, found the following errors:
...
Actual invalid_count(financial_status) was 1, expected = 0
...
rather than dollars.: Actual custom_sql(shopify_order_lines) was 1, expected = 0
Contract test failed; dbt was not executed.
```

The [trading week walkthrough](docs/demo-guide.md) shows the rejected receipts and how to query Satellite history. `make test` verifies these results with real executables against a separate temporary database.

```mermaid
flowchart LR
    ODCS["Reviewed ODCS v3.2.0"] -->|one-way hints| load["dlt append"]
    online["Shopify Plus"] -->|Local paginated REST| load
    store["Store POS / OMS"] -->|PostgreSQL or JSON snapshot| load
    erp["SAP S/4HANA"] -->|CSV| load
    crm["Salesforce CRM"] -->|NDJSON| load
    load --> landing["DuckDB by default<br/>or BigQuery"]
    landing --> gate{"datacontract test"}
    ODCS --> gate
    gate -->|fail| halt["Keep landing rows; stop"]
    gate -->|pass| dbt["dbt 2.0 build<br/>DuckDB or BigQuery"]
    ODCS -->|compile SQL and tests| dbt
    dbt --> vault["Hubs, Links, Satellites"] --> mart["commercial_margin"]
    mart --> verify{"Consumer contract test"}
    verify -->|fail| quarantine["Flag untrusted; do not publish"]
    verify -->|pass| report["Margin by channel and cohort"]
    ODCS -.->|tfvars| tofu["Optional OpenTofu<br/>GCP provisioning only"]
    tofu -.->|BigQuery datasets and landing tables| landing
```

## 2. PostgreSQL drift scenarios & NiceGUI

```bash
make preview    # In-memory comparison of both samples
make ui         # Interactive corrections at http://127.0.0.1:8080
```

In **Red sample**, correct `settled` to `paid` on order `9002`. Why does the dashboard still show **STOP**? Line `901` took A$1,100 off A$110. Try `11` and recheck. Toggle the store policy to compare what happens to `register_extension`. The preview writes neither warehouse data nor policy changes.

The preview needs no PostgreSQL server. To exercise SQL ingestion, [start the disposable source](docs/demo-guide.md#start-the-disposable-source) with Docker Compose, then choose a workflow:

| Command | PostgreSQL input | Output |
| --- | --- | --- |
| `make demo-postgres` | Store headers and lines in place of the JSON snapshot; the other three sources still use HTTP, CSV and NDJSON | `commercial_margin` |
| `make demo` | Separate checkout customers and orders, with [schema drift scenarios](docs/demo-guide.md#compare-decisions) | `customer_orders` |

## 3. BigQuery cloud example: OpenTofu + `dbt --target bigquery`

Follow the [GCP deployment guide](docs/gcp-deployment.md) to configure ADC, `GCP_PROJECT` and location. `make setup-gcp` adds optional clients. `make gcp-up`, `make gcp-demo-pass`, `make gcp-demo-fail` and `make gcp-down` manage a disposable example. The models compile offline; live provisioning and execution are user-run and can incur charges.

## The example organisation: Tally & Twill Group

This fictional apparel and lifestyle retailer runs high-volume e-commerce, 250+ stores and regional distribution centres. Data Platform operates the control plane and Data Vault. Commercial Analytics owns `commercial_margin`. The separate PostgreSQL checkout exercise retains `customer_orders` for Group Finance and Merchandising & Planning.

| Simulated source | Owner | Policy / collision code |
| --- | --- | --- |
| [Shopify Plus](contracts/sources/shopify/contract.odcs.yaml) | Digital Commerce | `controlled` / `SHOP` |
| [Store POS / OMS](contracts/sources/pos/contract.odcs.yaml) | Retail Operations | `controlled` / `POS` |
| [SAP S/4HANA](contracts/sources/sap/contract.odcs.yaml) | ERP, Supply Chain & Finance | `strict` / `SAP` |
| [Salesforce CRM & Loyalty](contracts/sources/salesforce/contract.odcs.yaml) | Marketing & CX | `availability` / `SFDC` |

Replace the agreements, source bindings and reporting logic to apply the same controls in other industries:

| Capability in this repo | Clothing retail (showcase) | Manufacturing | Logistics | Financial services |
| --- | --- | --- | --- | --- |
| **Core Hubs & Links** | `customer`, `order`, `product` | `plant`, `work_order`, `part` | `consignment`, `facility`, `carrier` | `party`, `account`, `transaction` |
| **Satellite history** | Loyalty tiers & landed costs | BOM & tolerance revisions | Routing & status checkpoints | KYC & credit-limit changes |
| **Controlled additive drift** | Checkout adds `loyalty_tier` | ERP adds `batch_grade` | Scanner adds `handling_code` | Bank adds `channel_ref` |
| **Contract gate (`demo-fail`)** | Unknown payment status or excessive discount | Invalid defect code or negative yield | Unknown scan event or missing weight | Unlisted currency or broken ledger sign |

## What the showcase contracts demonstrate

The [registry](config/showcase.yaml) binds each business role to a transport and [reviewed agreement](contracts/). Those agreements supply OpenTofu table definitions, one-way `dlt` hints and [dbt vault mappings](dbt/models/). The [SHA256 macros](dbt/macros/dv_utils.sql) include a business key collision code so that identical IDs in different systems remain distinct. `make docs-export` renders the HTML catalogue. Analysts and AI assistants can use `context`, `semanticType`, `synonyms` and `deprecated` to distinguish an order total from recognised revenue.

## Drift and ownership

| Policy | Behaviour |
| --- | --- |
| `controlled` | Allows additive landing columns for review; freezes tables and data types. |
| `strict` | Freezes additive and incompatible physical changes. |
| `availability` | Discards uncontracted values; freezes tables and data types. |

The curated pipeline honours `ingestion.driftPolicy`; scenarios can compare [policies](docs/drift-policies.md). Business-key changes always require [architectural review](docs/contract-governance.md#change-process).

## Repository guide

| Path | Purpose |
| --- | --- |
| `contracts/` | Five source agreements and two consumer contracts |
| `config/` | Logical source registry, environments, pipeline selection and drift policies |
| `src/odcs_control/` | CLI, application services, domain logic and adapters |
| `dbt/` | One profile with two targets, shared macros, generated staging and Raw Vault, and two consumer marts |
| `terraform/` | Bootstrap, reusable modules, environments and quickstart |
| `fixtures/`, `sample_data/`, `scenarios/` | Synthetic source data, demo payloads and reversible drift |
| `docs/` | Operating guides, automation specification and architecture decisions |

Use `make help` or `uv run odcs-control --help` for the full command reference. See [how to replace a platform](config/README.md#replacing-a-platform) or [change the domain](docs/demo-guide.md#change-the-domain-not-the-platform).

[Development](docs/local-development.md) · [Operations](docs/operations.md) · [Automation](docs/automation.md) · [Example Domain #1 (archive)](https://github.com/royroyroys/odcs-data-vault/tree/b9dbe401f0c8843c897469598515b78316a84b07) · [MIT licence](LICENSE)
