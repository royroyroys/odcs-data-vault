# Tally & Twill Group: ODCS Data Vault

**Friday, before the winter sale.** A till sends an order marked `teleported`. Online checkout adds a loyalty field. Which batch should the warehouse stop before Monday's sales report?

Run the full pipeline locally with **DuckDB and dbt 2.0**. BigQuery is an optional deployment of the same models.

**Invariant:** the reviewed ODCS contract defines the agreement, `dlt` enforces runtime drift behaviour, and neither silently regenerates the other.

<a id="try-it-locally"></a>

## 1. 60-second local showcase: DuckDB + dbt 2.0, zero cloud

From the repository root with Make and [uv 0.14.x](https://docs.astral.sh/uv/getting-started/installation/):

```bash
make setup       # One-time downloads; automatic in the devcontainer
make demo-pass   # Append JSON, test landing, build the vault and verify customer_orders
make demo-pass   # Replay: landing grows; the vault and mart stay unchanged
make demo-fail   # Expected non-zero exit: rejected receipts remain in landing
make demo-reset  # Delete the local database before the next clean run
```

No GCP credentials, Docker or OpenTofu required. The default file is `.artifacts/warehouse.duckdb`. Set `DUCKDB_PATH` to use another file. Reset removes **all schemas in that file**, including any local checkout data.

Captured DuckDB output (excerpts):

```text
$ make demo-pass
dlt appended customers, orders to duckdb:odcs_demo
contract_test: PASS
🟢 Data contract is valid. Ran 42 checks. Took 0.630311 seconds.
dbt_build: PASS
Summary: 22 total | 22 success
product_contract: PASS
🟢 Data contract is valid. Ran 21 checks. Took 0.599417 seconds.

$ make demo-fail
dlt appended customers, orders to duckdb:odcs_demo
contract_test: FAIL
🔴 Data contract is invalid, found the following errors:
...
invalid_count(order_status) was 1, expected = 0
...
invalid_count(order_total) was 1, expected = 0
...
Contract test failed; dbt was not executed.
```

The [trading week walkthrough](docs/demo-guide.md) shows the rejected receipts and how to query Satellite history. `make test` verifies these results with real executables against a separate temporary database.

```mermaid
flowchart LR
    ODCS["Reviewed ODCS v3.2.0"] -->|one-way hints| load["dlt append"]
    JSON["POS JSON or PostgreSQL"] --> load
    load --> landing["DuckDB by default<br/>or BigQuery"]
    landing --> gate{"datacontract test"}
    ODCS --> gate
    gate -->|fail| halt["Keep landing rows; stop"]
    gate -->|pass| dbt["dbt 2.0 build<br/>DuckDB or BigQuery"]
    ODCS -->|compile SQL and tests| dbt
    dbt --> vault["Hubs, Links, Satellites"] --> mart["customer_orders"]
    mart --> verify["Consumer contract test"]
    ODCS -.->|tfvars| tofu["Optional OpenTofu<br/>GCP provisioning only"]
    tofu -.->|BigQuery datasets and landing tables| landing
```

## 2. PostgreSQL drift scenarios & NiceGUI

```bash
make preview    # In-memory comparison of both samples
make ui         # Interactive corrections at http://127.0.0.1:8080
```

In **Red sample**, fix `teleported` on order `9001`. Why does the dashboard still show **STOP**? Check order `9002` for a negative total. A genuine refund belongs in a separate feed. The preview checks required fields, allowed values and minimums; it does not write warehouse data.

With Docker Compose, [start the disposable checkout](docs/demo-guide.md#start-the-disposable-source), compare drift policies and run `make demo` to build its separate DuckDB mart.

## 3. BigQuery cloud example: OpenTofu + `dbt --target bigquery`

Follow the [GCP deployment guide](docs/gcp-deployment.md) to configure ADC, `GCP_PROJECT` and location. `make setup-gcp` adds optional clients. `make gcp-up`, `make gcp-demo-pass`, `make gcp-demo-fail` and `make gcp-down` manage a disposable example. The models compile offline; live provisioning and execution are user-run and can incur charges.

## The example organisation: Tally & Twill Group

This fictional apparel and lifestyle retailer runs high-volume e-commerce, 250+ stores and regional distribution centres. Digital Commerce owns PostgreSQL checkout and Retail Operations supplies POS JSON. Data Platform operates the control plane and Data Vault. Group Finance and Merchandising & Planning consume `customer_orders`. SAP S/4HANA and Salesforce are [future sources](docs/gcp-deployment.md#scaling-beyond-the-sandbox).

Swap `contracts/` to apply the same controls in other industries:

| Capability in this repo | Clothing retail (showcase) | Manufacturing | Logistics | Financial services |
| --- | --- | --- | --- | --- |
| **Core Hubs & Links** | `customer`, `order` | `plant`, `work_order`, `part` | `consignment`, `facility`, `carrier` | `party`, `account`, `transaction` |
| **Satellite history** | Loyalty tiers & addresses | BOM & tolerance revisions | Routing & status checkpoints | KYC & credit-limit changes |
| **Controlled additive drift** | Checkout adds `loyalty_tier` | ERP adds `batch_grade` | Scanner adds `handling_code` | Bank adds `channel_ref` |
| **Contract gate (`demo-fail`)** | Unlisted `order_status` or negative total | Invalid defect code or negative yield | Unknown scan event or missing weight | Unlisted currency or broken ledger sign |

## What the showcase contract demonstrates

The [showcase YAML](contracts/showcase/sandbox_retail/contract.odcs.yaml) supplies OpenTofu table definitions, one-way `dlt` hints and [dbt vault mappings](dbt/models/). The [SHA256 macros](dbt/macros/dv_utils.sql) include a business key collision code so that identical IDs in different systems remain distinct. `make docs-export` renders the HTML catalogue. Analysts and AI assistants can use `context`, `semanticType`, `synonyms` and `deprecated` to distinguish an order total from recognised revenue.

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
| `contracts/` | Curated source and product contracts, plus the portable sandbox contract |
| `config/` | Environments, pipeline selection and drift policies |
| `src/odcs_control/` | CLI, application services, domain logic and adapters |
| `dbt/` | One profile with two targets, shared macros, generated staging and Raw Vault, and a curated mart |
| `terraform/` | Bootstrap, reusable modules, environments and quickstart |
| `fixtures/`, `sample_data/`, `scenarios/` | Synthetic source data, demo payloads and reversible drift |
| `docs/` | Operating guides, automation specification and architecture decisions |

Use `make help` or `uv run odcs-control --help` for the full command reference. To adapt the platform, [swap `contracts/`](docs/demo-guide.md#change-the-domain-not-the-platform).

[Development](docs/local-development.md) · [Operations](docs/operations.md) · [Automation](docs/automation.md) · [Example Domain #1 (archive)](https://github.com/royroyroys/odcs-data-vault/tree/b9dbe401f0c8843c897469598515b78316a84b07) · [MIT licence](LICENSE)
