# Tally & Twill Group: Data Contract Showcase (ODCS + Data Vault)

**A runnable, zero-cloud reference warehouse that shows how Data Contracts stop broken upstream data before it ruins financial reports.**

This repository is a working sandbox for a fictional mid-to-large retailer (**Tally & Twill Group**). It simulates four realistic enterprise data feeds—**Shopify Plus**, **Store POS**, **SAP S/4HANA**, and **Salesforce CRM**—and runs them through an end-to-end modern data pipeline on your laptop using **DuckDB**, **`dlt`**, **`datacontract-cli`**, **dbt 2.0**, and **NiceGUI**.

The core demo needs no real SaaS accounts, cloud logins, or Docker containers.

---

## The Problem This Repo Solves

In a real mid-to-large retail business, no single system holds the full commercial picture:

* **Shopify Plus & Store POS** know *what sold* and *what discount was applied*.
* **SAP S/4HANA** knows *what each item actually cost* (landed COGS).
* **Salesforce CRM** knows *who the customer is* and their *loyalty tier*.

Different teams own these platforms, and they rarely warn the data team before making changes. On the Friday before a winter sale:

1. An external agency leaks an unmapped Buy-Now-Pay-Later gateway status (`afterpay_auth_hold`) into the Shopify orders feed, and a checkout extension sends a discount in **cents instead of dollars** (A$1,100 off a A$110 item). The valid repair for the status is `paid`.
2. Merchandising launches a seasonal jacket before Finance loads its SAP landed cost. A naive report then treats cost as `$0` and **falsely inflates gross margin**.
3. Store POS starts sending an extra `click_and_collect_store_id` (for example `MEL-014`) that is not yet in the reviewed agreement.
4. Marketing adds an unapproved `vip_concierge_mobile` field to Salesforce exports. The `availability` policy must strip that personal number before landing so it never becomes a DuckDB column.

**What this repo demonstrates:** every feed is governed by a reviewed **Open Data Contract Standard (ODCS v3.2.0)** YAML file. The pipeline enforces schema-drift rules, tests incoming data at the gate, stops the build when an agreement is broken, and verifies the final reporting table before anyone trusts it.

> **Core rule of this architecture:** the reviewed ODCS YAML file is the source of truth. `dlt` enforces schema-change rules at load time, and `datacontract-cli` tests data quality. Each tool reads the reviewed agreement. Neither tool silently rewrites the other.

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

The default warehouse file is `.artifacts/warehouse.duckdb`. To keep an existing warehouse, set `export DUCKDB_PATH=.artifacts/walkthrough.duckdb` **before** the first load and keep that value in the same shell.

### Tech Stack at a Glance

| Tool | Plain-English Role in This Repo |
| :--- | :--- |
| **ODCS v3.2.0** | Human- and machine-readable YAML agreements that define schemas, quality checks, ownership, and AI/BI metric definitions. |
| **`dlt`** | Python data loader that ingests APIs, CSVs, NDJSON, and SQL while enforcing how unexpected new columns are handled (drift policies). |
| **`datacontract-cli`** | Automated quality gate that tests landing tables and final marts against the ODCS YAML files. |
| **dbt 2.0 + DuckDB** | Transforms verified raw data into an auditable **Data Vault 2.0** (history-preserving Hubs, Links, and Satellites) and builds the final `commercial_margin` table. |
| **NiceGUI** | Local browser dashboard (`http://127.0.0.1:8080`) for interactively breaking, fixing, and testing payloads. |
| **BigQuery + OpenTofu** *(optional)* | Shows that the same contracts and dbt models can deploy to Google Cloud. Business logic stays in the contracts and dbt project. |

---

<a id="try-it-locally"></a>

## 1. Try It in 60 Seconds (CLI Walkthrough)

From the repository root, install dependencies and run a clean ("green") batch:

```bash
make setup       # One-time tool & Python setup (automatic in the devcontainer)
make demo-pass   # Load 6 feeds -> validate 4 source contracts -> build Vault & margin mart -> verify mart
```

**What just happened?**

1. `dlt` loaded **19 synthetic rows** across Shopify, POS, SAP, and Salesforce into DuckDB (`.artifacts/warehouse.duckdb`). Those 19 landing rows, and the **4 eligible order lines**, are a **compact 4-order test slice** that stands in for the 250+ store enterprise.
2. `datacontract-cli` checked all 4 source agreements. Everything passed. Salesforce `availability` dropped `vip_concierge_mobile` before landing.
3. `dbt 2.0` built the Data Vault and the `commercial_margin` reporting table (**83** models and tests passed).
4. The consumer contract verified **43 checks** on `commercial_margin`, confirming **A$300.00 net merchandise sales** and **A$157.50 gross margin** across those 4 eligible order lines ([see how to query the results](docs/demo-guide.md#monday-reconcile-margin)).

### Now Break It on Purpose

| Command / Step | What It Proves | What You Will See |
| :--- | :--- | :--- |
| `make demo-pass` *(a second time)* | **Safe replays (idempotency)** | Raw landing grows from 19 to 38 rows. Vault history and the 4 final margin lines stay the same. |
| `make demo-fail` | **Fail-closed source gate** | **Expected error exit.** Unmapped BNPL status `afterpay_auth_hold` and a cents-as-dollars (minor-unit) discount fail the source check. `dbt` is skipped, so the bad batch never updates Finance's table. The 13 bad rows stay in landing for investigation. |
| [Run the uncosted SKU scenario](docs/demo-guide.md#thursday-a-seasonal-sku-has-no-cost) | **Consumer protection gate** | Landing passes and `dbt` builds the mart. The [`commercial_margin` contract](contracts/products/commercial_margin/contract.odcs.yaml) then catches the sold SKU that is missing its SAP landed cost, which would otherwise falsely inflate Gross Margin, and flags the table as untrusted. |
| `make demo-reset` | **Clean slate** | Deletes `.artifacts/warehouse.duckdb` so you can start fresh after a red run. *(Warning: this removes all schemas in that file, including any checkout data. Set `export DUCKDB_PATH=...` first if you want a separate database.)* |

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

Want to see contract validation visually without touching the database? Launch the local NiceGUI playground (no Docker or PostgreSQL required):

```bash
make preview    # Quick terminal comparison of green vs. red samples
make ui         # Starts the interactive browser app at http://127.0.0.1:8080
```

**What to try in the UI:**

1. Switch to **Red sample** and fix the invalid status `afterpay_auth_hold` → `paid` on order `9002`. That value is an unmapped Buy-Now-Pay-Later gateway status leaked into the Shopify feed.
2. Notice the dashboard still shows **STOP**, because line `901` has a A$1,100 discount on a A$110 item: a cents-vs-dollars (minor-unit) regression. Change it to `11` and recheck to turn the gate green.
3. Toggle the store **drift policy** to see how `controlled`, `strict`, and `availability` handle an unexpected `click_and_collect_store_id` column (`MEL-014`).

*(The preview UI runs in memory. It never modifies your DuckDB database or saved policy files.)*

---

## 3. Optional: Real PostgreSQL (Docker) & BigQuery (GCP)

Once you have seen the local DuckDB flow, you can swap in real infrastructure. The core contracts stay the same.

### Option A: Live PostgreSQL Ingestion (Docker Compose)

[Start the disposable PostgreSQL database](docs/demo-guide.md#start-the-disposable-source), then run either workflow:

| Command | What Changes | Resulting Mart |
| :--- | :--- | :--- |
| `make demo-postgres` | Replaces the POS JSON snapshot with live PostgreSQL tables. Shopify, SAP, and Salesforce still run via HTTP, CSV, and NDJSON. | `commercial_margin` |
| `make demo` | Runs a standalone checkout database with [reversible `ALTER TABLE` schema drift scenarios](docs/demo-guide.md#compare-decisions). | `customer_orders` |

### Option B: Deploy to Google BigQuery (OpenTofu + `dbt --target bigquery`)

Follow the [GCP deployment guide](docs/gcp-deployment.md) to configure ADC, `GCP_PROJECT`, and location. Then run `make setup-gcp`, `make gcp-up`, `make gcp-demo-pass`, `make gcp-demo-fail`, and `make gcp-down`. All dbt models compile offline for BigQuery. Cloud execution is opt-in and may incur GCP charges. Live deployment and recovery are unverified in this repository.

---

## Inside Tally & Twill Group (Domain, Drift & Portability)

Tally & Twill Group is a fictional apparel and lifestyle retailer with high-volume e-commerce, 250+ stores, and regional distribution centres. Each upstream platform gets the **schema drift policy** and **Data Vault collision code** that fits how that team operates:

| Simulated Platform | Owning Team | Ingestion Format | Drift Policy | Collision Code | Why This Policy Fits |
| :--- | :--- | :--- | :--- | :--- | :--- |
| [Shopify Plus](contracts/sources/shopify/contract.odcs.yaml) | Digital Commerce | Paginated REST API | `controlled` | `SHOP` | Agencies often add checkout columns. New columns can land for review, while bad values are still blocked. |
| [Store POS / OMS](contracts/sources/pos/contract.odcs.yaml) | Retail Operations | PostgreSQL / JSON | `controlled` | `POS` | Extra `click_and_collect_store_id` values can land for review. Weekend trading keeps running. |
| [SAP S/4HANA](contracts/sources/sap/contract.odcs.yaml) | ERP, Supply Chain & Finance | Batch CSV | `strict` | `SAP` | Financial and SKU master schemas are rigid. Any unexpected column or type shift stops the load. |
| [Salesforce CRM](contracts/sources/salesforce/contract.odcs.yaml) | Marketing & CX | NDJSON export | `availability` | `SFDC` | Uncontracted fields such as `vip_concierge_mobile` are discarded before landing, so unreviewed personal data never becomes a DuckDB column. |

Data Platform owns the control plane and Data Vault. Commercial Analytics owns `commercial_margin`. Group Finance and Merchandising & Planning consume `customer_orders` from the separate PostgreSQL checkout exercise.

### Drift Policies Explained

* **`controlled`**: new columns can land for human review. Table renames and data-type changes are blocked.
* **`strict`**: new columns and incompatible type changes are both blocked.
* **`availability`**: uncontracted columns are dropped at ingestion. Table and type changes are blocked.

*(See [drift policies](docs/drift-policies.md) and [change governance](docs/contract-governance.md#change-process) for the full rules.)*

### Built to Be Swapped to Other Industries

The platform is driven by a central [source registry](config/showcase.yaml) and [SHA-256 collision-code macros](dbt/macros/dv_utils.sql), so ID `1001` in Shopify stays distinct from ID `1001` in SAP. Run `make docs-export` to generate an HTML data catalogue. That catalogue includes ODCS v3.2 `context`, `semanticType`, `synonyms`, and `deprecated` metadata, which helps analysts and AI assistants tell gross order totals apart from recognised net revenue.

Swap the files in `contracts/` and `config/` to reuse the same pattern in other sectors:

| Capability in this repo | Clothing retail (default) | Manufacturing | Logistics | Financial services |
| :--- | :--- | :--- | :--- | :--- |
| **Core Hubs & Links** | `customer`, `order`, `product` | `plant`, `work_order`, `part` | `consignment`, `facility`, `carrier` | `party`, `account`, `transaction` |
| **Satellite history** | Loyalty tiers & landed costs | BOM & tolerance revisions | Routing & status checkpoints | KYC & credit-limit changes |
| **Controlled additive drift** | POS adds `click_and_collect_store_id` | ERP adds `batch_grade` | Scanner adds `handling_code` | Bank adds `channel_ref` |
| **Contract gate (`demo-fail`)** | Unmapped BNPL status or cents-as-dollars discount | Invalid defect code or negative yield | Unknown scan event or missing weight | Unlisted currency or broken ledger sign |
| **Consumer mart gate** | Sold SKU missing SAP landed cost | Completed build missing standard material cost | Delivered parcel missing carrier tariff rate | Settled trade missing FX conversion rate |

---

## Repository Map

| Path | What Lives Here |
| :--- | :--- |
| `contracts/` | 5 source ODCS v3.2.0 contracts and 2 consumer product contracts (`commercial_margin`, `customer_orders`) |
| `config/` | Central source registry (`showcase.yaml`), environments, pipeline selection, and drift policies |
| `src/odcs_control/` | Python CLI, application services, `dlt` transport adapters, `datacontract-cli` runner, and NiceGUI app |
| `dbt/` | Shared DuckDB/BigQuery profile, Data Vault SHA-256 macros, Raw Vault models, and Gold marts |
| `terraform/` | Optional OpenTofu modules for provisioning BigQuery datasets and landing tables |
| `fixtures/`, `sample_data/`, `scenarios/` | Deterministic synthetic retail feeds and repeatable failure/drift payloads |
| `docs/` | Walkthroughs, operations runbook, governance rules, and architecture decisions |

Run `make help` or `uv run odcs-control --help` for all commands. See [replacing a platform](config/README.md#replacing-a-platform) or [changing the domain](docs/demo-guide.md#change-the-domain-not-the-platform) to adapt this repo to your own company.

[Development](docs/local-development.md) · [Operations](docs/operations.md) · [Automation](docs/automation.md) · [Example Domain #1 (archive)](https://github.com/royroyroys/odcs-data-vault/tree/b9dbe401f0c8843c897469598515b78316a84b07) · [MIT licence](LICENSE)
