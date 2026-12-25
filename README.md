# Tally & Twill Group: Data Contract Showcase (ODCS + Data Vault)

This local, zero-cloud reference warehouse for **Tally & Twill Group** shows how Data Contracts let retail teams ship store features faster, trust promo and margin numbers on Monday morning, and keep bad upstream data out of financial reports. It simulates **Shopify Plus**, **Store POS**, **SAP S/4HANA**, and **Salesforce CRM** with **DuckDB**, **`dlt`**, **`datacontract-cli`**, **dbt 2.0**, and **NiceGUI**, and it also shows data engineers how those tools enforce reviewed agreements.

The core demo needs no SaaS accounts, Docker, or cloud logins. Each feed is governed by a reviewed **Open Data Contract Standard (ODCS v3.2.0)** YAML file. `dlt` enforces schema-change rules at load time, `datacontract-cli` tests data quality, and dbt builds a **Data Vault 2.0** plus the `commercial_margin` reporting table. The reviewed ODCS YAML file is the source of truth: each tool reads the agreement, and neither tool silently rewrites the other.

---

## 4 Automated Decisions

Upstream teams rarely warn the data team before a change. The contracts turn those surprises into one of four outcomes:

| Decision | Upstream surprise | What the pipeline does | Why retail cares |
| :--- | :--- | :--- | :--- |
| **STOP (Source gate)** | Shopify sends an unmapped status (`captured`) and stamps an unsplit `A$50` order voucher onto a `A$45` tee. | The source check fails, `dbt` is skipped, and the bad rows stay in landing for triage. | Marketing does not kill a working promo, or overspend on a broken one, based on distorted sales lines. |
| **QUARANTINE (Consumer gate)** | A seasonal jacket sells before SAP Finance loads its landed cost. | `dbt` builds `commercial_margin`, then the consumer contract catches the missing cost and marks the mart untrusted. | Buyers do not see a fake margin spike and reorder a low-profit style. |
| **ALLOW FOR REVIEW (`controlled` drift)** | Store POS adds `pickup_store` (`MEL-014`). | The new column lands for review, and Friday trading keeps running. | Store Ops ships Click & Collect before peak trade without waiting on a warehouse sprint. |
| **DROP BEFORE LANDING (`availability` drift)** | Salesforce exports an unapproved `customer_mobile` field. | Ingestion strips the field so raw personal data never becomes a DuckDB column. | Marketing launches loyalty campaigns faster without triggering privacy leaks. |

---

## What You Need & What to Expect

* **Prerequisites:** `make` and [`uv` 0.14.x](https://docs.astral.sh/uv/getting-started/installation/). You can also open the repo in a Dev Container, where setup runs automatically. GitHub Codespaces can use the same container.
* **Cost & Cloud:** **Free and 100% local.** Everything runs against a single local DuckDB file (`.artifacts/warehouse.duckdb`). BigQuery and Docker/PostgreSQL are optional.
* **Fake Data, Real Patterns:** you do **not** need Shopify, SAP, or Salesforce accounts. All feeds are synthetic, deterministic files, served locally through four real ingestion patterns:
    * **Shopify Plus** → local loopback REST API (paginated JSON)
    * **Store POS / OMS** → JSON snapshot by default (or optional local PostgreSQL via Docker)
    * **SAP S/4HANA** → batch CSV files
    * **Salesforce CRM** → NDJSON exports
* **Time to run:** the first `make setup` downloads tools and Python packages. After that, a pipeline run finishes in seconds.

### Tech Stack at a Glance

| Tool | Plain-English Role in This Repo |
| :--- | :--- |
| **ODCS v3.2.0** | Human- and machine-readable YAML agreements that define schemas, quality checks, ownership, and AI/BI metric definitions. |
| **`dlt`** | Python data loader that ingests APIs, CSVs, NDJSON, and SQL while enforcing how unexpected new columns are handled (drift policies). |
| **`datacontract-cli`** | Automated quality gate that tests landing tables and final marts against the ODCS YAML files. |
| **dbt 2.0 + DuckDB** | Transforms verified raw data into an auditable **Data Vault 2.0** (history-preserving Hubs, Links, and Satellites) and builds the final `commercial_margin` table. |
| **NiceGUI** | Local browser dashboard (`http://127.0.0.1:8080`) for interactively breaking, fixing, and testing payloads. |
| **BigQuery + OpenTofu** *(optional)* | Provides a cloud deployment path for the same contracts and dbt models. Live deployment is unverified. |

---

<a id="try-it-locally"></a>

## 1. Try It in 60 Seconds (CLI Walkthrough)

From the repository root, install dependencies and run a clean ("green") batch:

```bash
make setup       # One-time tool & Python setup (automatic in the devcontainer)
make demo-pass   # Load 6 feeds -> validate 4 source contracts -> build Vault & margin mart -> verify mart
```

**What just happened?**

1. `dlt` loaded **19 synthetic rows** across Shopify, POS, SAP, and Salesforce into DuckDB (`.artifacts/warehouse.duckdb`). Those 19 landing rows, and the **4 eligible order lines**, are a **compact 4-order test slice** you can verify by eye.
2. `datacontract-cli` checked all 4 source agreements. Everything passed. Salesforce `availability` dropped `customer_mobile` before landing.
3. `dbt 2.0` built the Data Vault and the `commercial_margin` reporting table (**83** models and tests passed).
4. The consumer contract verified **43 checks** on `commercial_margin`, confirming **A$300.00 net merchandise sales** and **A$157.50 gross margin** across those 4 eligible order lines ([see how to query the results](docs/demo-guide.md#monday-reconcile-margin)).

### Now Break It on Purpose

| Command / Step | What It Proves | What You Will See |
| :--- | :--- | :--- |
| `make demo-pass` *(a second time)* | **Safe replays (idempotency)** | Raw landing grows from 19 to 38 rows. Vault history and the 4 final margin lines stay the same. |
| `make demo-fail` | **Fail-closed source gate** | **Expected error exit.** The STOP case above fails the source check. `dbt` is skipped, so the bad batch never updates Finance's table. The 13 bad rows stay in landing for investigation. |
| [Run the uncosted SKU scenario](docs/demo-guide.md#thursday-a-seasonal-sku-has-no-cost) | **Consumer protection gate** | The QUARANTINE case above: landing passes, `dbt` builds the mart, then the [`commercial_margin` contract](contracts/products/commercial_margin/contract.odcs.yaml) flags the table as untrusted. |
| `make demo-reset` | **Clean slate** | Deletes `.artifacts/warehouse.duckdb` so you can start fresh after a red run. *(Warning: this removes all schemas in that file, including any checkout data. To keep an existing warehouse, set `export DUCKDB_PATH=.artifacts/walkthrough.duckdb` **before** the first load and keep that value in the same shell.)* |

> **Why a second green run cannot clear a red run:** rejected rows stay in landing so a later good batch cannot hide an earlier failure. Use `make demo-reset` (or a new `DUCKDB_PATH`) for a clean run, or read [failure diagnosis and recovery](docs/operations.md). *(Offline tip: once Python and packages are cached, `UV_OFFLINE=1 make setup` runs offline.)*

<details>
<summary><strong>Click to view real captured DuckDB CLI output (pass &amp; fail)</strong></summary>

```text
$ make demo-pass
Transports: commerce_online=rest_api, commerce_pos=json_fallback, erp=csv_batch, crm=ndjson_export
dlt appended shopify_orders, shopify_order_lines, pos_orders, pos_order_lines, sap_material_cogs, salesforce_customers to duckdb:odcs_demo
contract_test: PASS
Verified: shopify_orders, pos_orders, sap_material_cogs, salesforce_customers
dbt_build: PASS
Summary: 83 total | 83 success
product_contract: PASS
🟢 Data contract is valid. Ran 43 checks. Took 0.537447 seconds.

$ make demo-fail
Transports: commerce_online=rest_api, commerce_pos=json_fallback, erp=csv_batch, crm=ndjson_export
dlt appended shopify_orders, shopify_order_lines, pos_orders, pos_order_lines, sap_material_cogs, salesforce_customers to duckdb:odcs_demo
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

</details>

### How Data Moves Through the Pipeline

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

For a step-by-step walkthrough of inspecting rejected receipts and querying historical changes, see the [trading week walkthrough](docs/demo-guide.md). Run `make test` to execute the automated test suite against an isolated temporary DuckDB database.

---

## 2. Try the Interactive Browser App (NiceGUI)

Want to repair a red batch and watch the real source gate respond? Launch the local NiceGUI playground (no Docker or PostgreSQL required):

```bash
make preview    # Quick terminal comparison of green vs. red samples
make ui         # Starts the interactive browser app at http://127.0.0.1:8080
```

**What to try in the UI:**

1. Switch to **Red sample**, change `captured` → `paid` on order `9002`, and recheck.
2. Notice **STOP** remains, because line `901` still has the unsplit `50` discount on the `A$45` tee. Change it to `15` and recheck.
3. Toggle the store **drift policy** to see how `controlled`, `strict`, and `availability` handle the unexpected `pickup_store` column (`MEL-014`).

*(`make ui` loads the samples into an isolated scratch DuckDB file and runs the reviewed source contracts' property and quality checks with `datacontract-cli`. It reads the saved policies for the `dlt` drift experiment but does not change them or access the CLI warehouse. It does not check rolling freshness or build the vault and mart. `make preview` stays a fast, non-destructive terminal comparison.)*

---

## 3. Optional: Real PostgreSQL (Docker) & BigQuery (GCP)

Once you have seen the local DuckDB flow, you can swap in real infrastructure. The core contracts stay the same.

### Option A: Live PostgreSQL Ingestion (Docker Compose)

[Start the disposable PostgreSQL database](docs/demo-guide.md#start-the-disposable-source), then run either workflow:

| Command | What Changes | Resulting Mart |
| :--- | :--- | :--- |
| `make demo-postgres` | Replaces the POS JSON snapshot with live PostgreSQL tables. Shopify, SAP, and Salesforce still run via HTTP, CSV, and NDJSON. | `commercial_margin` |
| `make demo` | Runs the standalone PostgreSQL DDL drift exercise with [reversible `ALTER TABLE` schema drift scenarios](docs/demo-guide.md#compare-decisions). | `customer_orders` |

### Option B: Deploy to Google BigQuery (OpenTofu + `dbt --target bigquery`)

Follow the [GCP deployment guide](docs/gcp-deployment.md) to configure ADC, `GCP_PROJECT`, and location. Then run `make setup-gcp`, `make gcp-up`, `make gcp-demo-pass`, `make gcp-demo-fail`, and `make gcp-down`. The dbt models compile offline for BigQuery; live deployment and execution remain unverified. Cloud execution is opt-in and may incur GCP charges.

---

## Inside Tally & Twill Group (Domain, Drift & Portability)

Tally & Twill Group is a fictional apparel and lifestyle retailer with online, store, ERP, and CRM feeds. Each upstream platform gets the **schema drift policy** and **Data Vault collision code** that fits how that team operates:

| Simulated Platform | Owning Team | Ingestion Format | Drift Policy | Collision Code | Why This Policy Fits |
| :--- | :--- | :--- | :--- | :--- | :--- |
| [Shopify Plus](contracts/sources/shopify/contract.odcs.yaml) | Digital Commerce | Paginated REST API | `controlled` | `SHOP` | Checkout columns can land for review, while bad values are still blocked. |
| [Store POS / OMS](contracts/sources/pos/contract.odcs.yaml) | Retail Operations | PostgreSQL / JSON | `controlled` | `POS` | Extra `pickup_store` values can land for review. Weekend trading keeps running. |
| [SAP S/4HANA](contracts/sources/sap/contract.odcs.yaml) | ERP, Supply Chain & Finance | Batch CSV | `strict` | `SAP` | Financial and SKU master schemas are rigid. Any unexpected column or type shift stops the load. |
| [Salesforce CRM](contracts/sources/salesforce/contract.odcs.yaml) | Marketing & CX | NDJSON export | `availability` | `SFDC` | Uncontracted fields such as `customer_mobile` are discarded before landing. |

Data Platform owns the control plane and Data Vault. Commercial Analytics owns `commercial_margin`. Group Finance and Merchandising & Planning consume `customer_orders` from the standalone PostgreSQL DDL drift exercise (`make demo`).

### Drift Policies Explained

* **`controlled`**: new columns can land for human review. Table renames and data-type changes are blocked.
* **`strict`**: new columns and incompatible type changes are both blocked.
* **`availability`**: uncontracted columns are dropped at ingestion. Table and type changes are blocked.

*(See [drift policies](docs/drift-policies.md) and [change governance](docs/contract-governance.md#change-process) for the full rules.)*

### Built to Be Swapped to Other Industries

The platform is driven by a central [source registry](config/showcase.yaml) and [SHA-256 collision-code macros](dbt/macros/dv_utils.sql), so ID `1001` in Shopify stays distinct from ID `1001` in SAP. Run `make docs-export` to generate an HTML data catalogue. That catalogue includes ODCS v3.2 `context`, `semanticType`, `synonyms`, and `deprecated` metadata, which helps analysts and AI assistants tell gross order totals apart from recognised net revenue. Merchandising, Finance, and AI assistants then share one agreed profit definition, so Monday trade meetings can focus on markdowns and stock transfers instead of reconciling spreadsheets.

Swap the files in `contracts/` and `config/` to reuse the same pattern in other sectors:

| Capability in this repo | Clothing retail (default) | Manufacturing | Logistics | Financial services |
| :--- | :--- | :--- | :--- | :--- |
| **Core Hubs & Links** | `customer`, `order`, `product` | `plant`, `work_order`, `part` | `consignment`, `facility`, `carrier` | `party`, `account`, `transaction` |
| **Satellite history** | Loyalty tiers & landed costs | BOM & tolerance revisions | Routing & status checkpoints | KYC & credit-limit changes |
| **Controlled additive drift** | POS adds `pickup_store` | ERP adds `batch_grade` | Scanner adds `handling_code` | Bank adds `channel_ref` |
| **Contract gate (`demo-fail`)** | Unmapped status or unsplit order voucher | Invalid defect code or negative yield | Unknown scan event or missing weight | Unlisted currency or broken ledger sign |
| **Consumer mart gate** | Sold SKU missing SAP landed cost | Completed build missing standard material cost | Delivered parcel missing carrier tariff rate | Settled trade missing FX conversion rate |

---

## Repository Map

| Path | What Lives Here |
| :--- | :--- |
| `contracts/` | 5 source ODCS v3.2.0 contracts (4 omnichannel feeds + 1 standalone PostgreSQL exercise) and 2 consumer product contracts (`commercial_margin`, `customer_orders`) |
| `config/` | Central source registry (`showcase.yaml`), environments, pipeline selection, and drift policies |
| `src/odcs_control/` | Python CLI, application services, `dlt` transport adapters, `datacontract-cli` runner, and NiceGUI app |
| `dbt/` | Shared DuckDB/BigQuery profile, Data Vault SHA-256 macros, Raw Vault models, and Consumer Marts |
| `terraform/` | Optional OpenTofu modules for provisioning BigQuery datasets and landing tables |
| `fixtures/`, `sample_data/`, `scenarios/` | Deterministic synthetic retail feeds and repeatable failure/drift payloads |
| `docs/` | Walkthroughs, operations runbook, governance rules, architecture decisions, and [architecture trade-offs](docs/architecture-tradeoffs.md) |

Run `make help` or `uv run odcs-control --help` for all commands. See [replacing a platform](config/README.md#replacing-a-platform) or [changing the domain](docs/demo-guide.md#change-the-domain-not-the-platform) to adapt this repo to your own company. For the modelling, provisioning, and production-scaling choices behind this showcase, read [architecture trade-offs](docs/architecture-tradeoffs.md).

[Development](docs/local-development.md) · [Operations](docs/operations.md) · [Architecture trade-offs](docs/architecture-tradeoffs.md) · [Automation](docs/automation.md) · [Example Domain #1 (archive)](https://github.com/royroyroys/odcs-data-vault/tree/b9dbe401f0c8843c897469598515b78316a84b07) · [MIT licence](LICENSE)
