# Tally & Twill Group: ODCS Data Vault

**Friday, before the winter sale.** A till sends an order marked `teleported`. Online checkout adds a loyalty field. Which batch should the warehouse stop before Monday's sales report?

Run **`make ui`** and [try it locally](#try-it-locally). No cloud account needed.

**Invariant:** the reviewed ODCS contract defines the agreement, `dlt` enforces runtime drift behaviour, and neither silently regenerates the other.

## The example organisation: Tally & Twill Group

This fictional multi-brand apparel and lifestyle retailer runs high-volume e-commerce, 250+ stores and regional distribution centres. Try Digital Commerce's **PostgreSQL checkout** and Retail Operations' **JSON till and returns feeds** here; SAP S/4HANA and Salesforce are [future sources](docs/gcp-deployment.md#scaling-beyond-the-sandbox). Using the Open Data Contract Standard (ODCS) v3.2.0, Data Platform can accept new fields in append-only landing, stop invalid batches before the BigQuery Data Vault and protect Group Finance's `information_marts.customer_orders`.

Swap `contracts/` to apply the same controls in other industries:

| Capability in this repo | Clothing retail (showcase) | Manufacturing | Logistics | Financial services |
| --- | --- | --- | --- | --- |
| **Core Hubs & Links** | `customer`, `order` | `plant`, `work_order`, `part` | `consignment`, `facility`, `carrier` | `party`, `account`, `transaction` |
| **Satellite history** | Loyalty tiers & addresses | BOM & tolerance revisions | Routing & status checkpoints | KYC & credit-limit changes |
| **Controlled additive drift** | Checkout adds `loyalty_tier` | ERP adds `batch_grade` | Scanner adds `handling_code` | Bank adds `channel_ref` |
| **Contract gate (`demo-fail`)** | Unlisted `order_status` or negative total | Invalid defect code or negative yield | Unknown scan event or missing weight | Unlisted currency or broken ledger sign |

## How the pieces fit

Hubs identify customers and orders, Links record who placed each order, and Satellites keep history. The [sandbox's SHA256 keys](dataform/includes/datavault.js) include a collision code so two systems can both have a customer `1001`. Source-split Satellites keep their histories separate.

```mermaid
flowchart LR
    C["Customer 1001"] -->|Placed| A["Order 5001<br/>129.99"]
    C -->|Placed| B["Order 5002<br/>45.50"]
    A -->|Shipped| S["Count 129.99 in shipped sales"]
    B -->|Processing| P["Not shipped yet"]
```

<details>
<summary>Control plane and data flow</summary>

```mermaid
flowchart LR
    subgraph control["Control plane"]
        contracts["Reviewed ODCS 3.2.0 contracts"]
        cli["odcs-control<br/>lint · compile · drift · verify"]
        tofu["OpenTofu<br/>datasets, tables, identities"]
        contracts --> cli
        cli -->|"tfvars"| tofu
    end

    subgraph data["Data plane"]
        source["PostgreSQL fixture<br/>or JSON payloads"]
        dlt["dlt<br/>append-only landing"]
        landing["BigQuery landing"]
        raw_gate{"Contract gate<br/>datacontract-cli"}
        halt["Halt before<br/>Dataform"]
        df["Dataform<br/>Data Vault & mart"]
        prod_verify["Consumer contract<br/>verification"]

        source --> dlt --> landing --> raw_gate
        raw_gate -->|"pass"| df --> prod_verify
        raw_gate -->|"fail"| halt
    end

    tofu -. "creates" .-> landing
    cli -. "contracts.json" .-> df
    cli -. "one-way resource hints" .-> dlt
    contracts -. "enforces" .-> raw_gate
    contracts -. "enforces" .-> prod_verify
```

The [curated PostgreSQL pipeline](docs/architecture.md) builds and tests the mart. The JSON sandbox runs only the generated vault models and assertions.

</details>

<a id="try-it-locally"></a>

## 1. Local preview, without GCP

From the repository root with [uv 0.14.x](https://docs.astral.sh/uv/getting-started/installation/) and Make:

```bash
make preview  # Compare both batches in the terminal
make ui       # Try your own corrections in the browser
```

Open **[127.0.0.1:8080](http://127.0.0.1:8080)**. No Docker, database or `make setup` needed.

1. In **Red sample**, change order `9001` from `teleported` to `shipped`. Click **Recheck batch**. Why does it still say **STOP**?
2. Order `9002` has a negative total. Suppose the till receipt confirms a sale of `19.99`. Enter that amount and recheck for **PASS**. A genuine refund belongs in a separate feed.

The preview checks required fields, allowed values and minimums in memory. **Reset** restores the sample. Now [add `loyalty_tier` to checkout](docs/demo-guide.md#start-the-disposable-source) with Docker: `controlled` flags it for review without stopping sales.

<details>
<summary>Dashboard: contracts and run history (earlier layout)</summary>

![The NiceGUI dashboard showing registered contracts and recent local runs](docs/assets/dashboard.svg)

</details>

## 2. Disposable GCP sandbox

Follow [a trading week](docs/demo-guide.md) from `make demo-pass` through a loyalty upgrade to `make demo-fail`. Read the [first-load limitation](docs/gcp-deployment.md#disposable-sandbox) before provisioning. Live deployment is unverified and can incur charges.

## 3. Persistent environments

The [deployment guide](docs/gcp-deployment.md#persistent-environments) covers OpenTofu bootstrap, remote state, workload identity and BigQuery datasets. Review identities and enablement settings before automating deployments.

## What the showcase contract demonstrates

The [showcase YAML](contracts/showcase/sandbox_retail/contract.odcs.yaml) supplies OpenTofu table definitions, one-way `dlt` hints and Dataform vault mappings. `make docs-export` renders the HTML catalogue. Analysts and AI assistants can use `context`, `semanticType`, `synonyms` and `deprecated` to distinguish an order total from recognised revenue.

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
| `dataform/` | Curated models, generated sandbox models and assertions |
| `terraform/` | Bootstrap, reusable modules, environments and quickstart |
| `fixtures/`, `sample_data/`, `scenarios/` | Synthetic source data, demo payloads and reversible drift |
| `docs/` | Operating guides, automation specification and architecture decisions |

Use `make help` or `uv run odcs-control --help` for the full command reference. To adapt the platform, [swap `contracts/`](docs/demo-guide.md#change-the-domain-not-the-platform).

[Development](docs/local-development.md) · [Operations](docs/operations.md) · [Automation](docs/automation.md) · [Example Domain #1 (archive)](https://github.com/royroyroys/odcs-data-vault/tree/b9dbe401f0c8843c897469598515b78316a84b07) · [MIT licence](LICENSE)
