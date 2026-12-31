# ODCS Contract-Led Data Warehouse (Reference Architecture)

This runnable, zero-cloud reference warehouse uses reviewed **Open Data Contract Standard (ODCS) v3.2.0 YAML** as the single source of truth for ingestion, quality gates, generated dbt models, infrastructure metadata, documentation and BI/AI definitions. Run a batch and see which data reaches a report, which changes need review and which errors stop publication.

**Tally & Twill Group** is the fictional retail example, not a platform dependency. Shopify Plus, Store POS, SAP S/4HANA and Salesforce CRM are simulated locally on DuckDB. No SaaS accounts, Docker or cloud logins required. [Play with contracts in 60 seconds](#try-it-locally) after setup, or [fork the foundation](docs/using-as-a-template.md) and change the modelling pattern, platforms, warehouse or industry.

```mermaid
flowchart TD
    contract["Reviewed ODCS v3.2.0 YAML"] -->|Drift policies| load
    feeds["Six feeds: REST, JSON, CSV, NDJSON"] --> load["dlt → DuckDB Landing"]
    load --> source{"Source contracts pass?"}
    contract -->|Quality rules| source
    source -->|No| stop["STOP · Keep Landing rows for triage"]
    source -->|Yes| vault["dbt → Raw Vault · Hubs, Links, Satellites"]
    contract -->|Model mappings| vault
    vault --> mart["Consumer Mart · commercial_margin"]
    mart --> product{"Consumer contract passes?"}
    contract -->|Product rules| product
    product -->|No| hold["QUARANTINE · Do not publish"]
    product -->|Yes| report["BI / AI · Margin by channel and loyalty tier"]
```

### Tech Stack at a Glance

| Tool | Responsibility |
| --- | --- |
| ODCS v3.2.0 | Define schemas, owners, quality rules and the meaning of each measure in reviewed YAML. |
| `dlt` | Append feeds to Landing and enforce schema drift policies at load time. |
| `datacontract-cli` | Test Landing before modelling and the Consumer Mart before publication. |
| dbt 2.0 + DuckDB | Build and test Data Vault 2.0 history and calculate merchandise margin locally. |
| NiceGUI | Run guided scenarios, approve a field in a session scratch contract and inspect real generated consequences. |

`dlt` and `datacontract-cli` read the same agreement. Neither rewrites it or silently changes the other's rules.

### See one reviewed change propagate

Start `make ui`, then follow the three-step workbench:

1. **Run the agreed batch** to build six feeds, the Raw Vault and margin mart locally.
2. **Introduce `pickup_store = MEL-014`**. The controlled policy keeps it in Landing, while generated staging still excludes it.
3. **Approve in scratch contract**. Inspect the actual ODCS, generated dbt SQL, technical HTML and infrastructure diffs, then see the approved runtime behaviour.

The approval changes only a session-scoped repository copy and DuckDB file. Reviewed contracts, generated repository models and the CLI warehouse stay untouched. Supporting buttons demonstrate a rejected batch, loyalty Satellite history and missing-cost quarantine. For a shorter visual explanation, run `make docs-export` and open `.artifacts/contract-catalog/index.html`; the same page links to every technical contract HTML export.

### What does a contract look like?

These lines come from the [Shopify contract](contracts/sources/shopify/contract.odcs.yaml), with unrelated sections omitted. A new column can land for review, but an unknown payment status or an excessive line discount still stops the batch.

```yaml
apiVersion: v3.2.0
schema:
  - name: shopify_orders
    customProperties:
      - {property: ingestion.driftPolicy, value: controlled}
    properties:
      - name: financial_status
        logicalType: string
        required: true
        enum: [{value: paid}, {value: partially_refunded}, {value: refunded}, {value: pending}]
  - name: shopify_order_lines
    quality:
      - type: sql
        query: >-
          SELECT COUNT(*) FROM ${DATASET_PREFIX:-odcs_demo}.shopify_order_lines
          WHERE discount_amount_aud > gross_line_total_aud
        mustBe: 0
```

## Built-In Retail Example

Commercial Analytics asks: **after discounts, refunds and landed costs, how much did each channel earn?** Data Platform runs the control plane and Raw Vault. Four teams supply six feeds:

| Simulated source | Owner | Input | Drift policy |
| --- | --- | --- | --- |
| [Shopify Plus](contracts/sources/shopify/contract.odcs.yaml) | Digital Commerce | Paginated loopback REST, orders and lines | `controlled` |
| [Store POS](contracts/sources/pos/contract.odcs.yaml) | Retail Operations | JSON snapshot or Docker PostgreSQL, orders and lines | `controlled` |
| [SAP S/4HANA](contracts/sources/sap/contract.odcs.yaml) | ERP, Supply Chain & Finance | CSV costs by SKU and distribution centre | `strict` |
| [Salesforce CRM](contracts/sources/salesforce/contract.odcs.yaml) | Marketing & CX | NDJSON loyalty contacts | `availability` |

### 4 Automated Decisions

| Decision | Upstream surprise | Pipeline outcome | Why the business cares | Try it |
| --- | --- | --- | --- | --- |
| **Stop** | Shopify sends `captured` and applies a whole A$50 voucher to an A$45 line. | Landing fails. dbt does not run. | Invalid promo sales never enter the Raw Vault. | [`make demo-fail`](docs/demo-guide.md#friday-an-unsplit-order-voucher) |
| **Quarantine** | A new SKU sells before SAP supplies its cost. | Landing passes and dbt builds the mart. The consumer check flags it as untrusted. | Buyers do not mistake a missing cost for extra profit. | [`make demo-quarantine`](docs/demo-guide.md#thursday-a-seasonal-sku-has-no-cost) |
| **Allow for review** | POS adds `pickup_store` (`MEL-014`). | `controlled` keeps the field in Landing, outside approved projections. | Click & Collect can launch while the team reviews the field. | [`make ui`](docs/demo-guide.md#browser-contract-workbench) |
| **Discard** | CRM exports an unapproved `customer_mobile`. | `availability` strips the field before Landing, retaining the contact. | Loyalty reporting continues without storing the phone number. | [`make demo-pass && make inspect`](docs/demo-guide.md#monday-reconcile-margin) |

## Try It Locally

**60-second playbook:** start at the repository root with [Make and uv 0.14.x](docs/local-development.md#prerequisites), or use the [Dev Container](.devcontainer/devcontainer.json) in VS Code or GitHub Codespaces. The first setup downloads tools and can take longer. Run each command separately.

```bash
make setup            # Once; automatic in the Dev Container
make demo-pass        # Load six feeds, check Landing, build and check the mart
make inspect          # Read counts, drift evidence, order lines and totals without SQL
make demo-fail        # Expected non-zero: the source gate stops dbt
make demo-quarantine  # Expected non-zero: a missing cost fails the isolated mart
make ui               # Open http://127.0.0.1:8080, then Ctrl+C to stop
make demo-reset       # Optional: delete the selected local warehouse and its log
```

On a fresh run, `make inspect` shows **19 Landing rows → 4 eligible order lines → A$300.00 net sales and A$157.50 gross margin**. Run it again after `demo-fail` to see the rejected rows counted alongside the previous build's unchanged results. [Offline setup, file selection and recovery](docs/operations.md).

In the [contract workbench](http://127.0.0.1:8080), follow **Run the agreed batch → Introduce an unexpected field → Approve in scratch contract**. The page shows gate decisions, margin by channel and loyalty, Satellite history, generated diffs and technical evidence. **Reset the workbench** clears the session copy. No action changes the CLI warehouse or reviewed repository configuration.

<details>
<summary>Captured DuckDB output from make demo-pass and make demo-fail (pipeline stages)</summary>

```text
$ make demo-pass
Transports: commerce_online=rest_api, commerce_pos=json_fallback, erp=csv_batch, crm=ndjson_export
dlt appended shopify_orders, shopify_order_lines, pos_orders, pos_order_lines, sap_material_cogs, salesforce_customers to duckdb:odcs_demo
contract_test: PASS
Verified: shopify_orders, pos_orders, sap_material_cogs, salesforce_customers
dbt_build: PASS
Summary: 83 total | 83 success
product_contract: PASS
🟢 Data contract is valid. Ran 43 checks. Took 0.561321 seconds.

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
make: *** [Makefile:108: demo-fail] Error 4
```

</details>

`make preview` compares samples without loading them. `make docs-export` builds the visual homepage and technical HTML catalogue, `make test` runs the isolated suite and `make help` lists all commands.

## 5-Minute Code Tour

1. [config/showcase.yaml](config/showcase.yaml) — follow a logical role to its owner, transport, feeds and contract.
2. [contracts/sources/shopify/contract.odcs.yaml](contracts/sources/shopify/contract.odcs.yaml) — find the status enum, voucher query and `ingestion.driftPolicy`.
3. [contracts/products/commercial_margin/contract.odcs.yaml](contracts/products/commercial_margin/contract.odcs.yaml) — see the grain, required costs and BI/AI definitions distinguishing gross order totals from net merchandise sales.
4. [dbt/models/](dbt/models/) + [src/odcs_control/](src/odcs_control/) — trace the [margin joins](dbt/models/marts/commercial_margin.sql), then see where the [runner](src/odcs_control/application/run_sandbox.py) stops or proceeds.
5. [Workbench service](src/odcs_control/application/workbench.py) + [NiceGUI page](src/odcs_control/ui/main.py) — follow scratch approval into real compilation, gates, warehouse evidence and diffs.

## Using This Repo as a Foundation (Fixed vs. Swappable)

| Part | Keep or change |
| --- | --- |
| **Control plane — keep** | Reviewed ODCS contracts, logical registry, drift projection and two independent quality gates. |
| **Modelling pattern — swap** | Replace the Raw Vault with a Kimball star schema or One Big Table (OBT) behind the same Landing and Consumer Mart agreements. |
| **Source platforms — swap** | Bind different providers to the same roles, or add a transport adapter. |
| **Target warehouse — swap** | DuckDB and BigQuery are wired in. Snowflake, Databricks or PostgreSQL as a destination require integration work. |
| **Industry domain — swap** | Replace business keys, sample feeds, quality rules, models and product definitions. |

Start with the [one-page template guide](docs/using-as-a-template.md). Read the [architecture trade-offs](docs/architecture-tradeoffs.md) before deciding how much history to retain.

<details>
<summary>How the same controls apply in manufacturing, logistics and financial services</summary>

| Control | Manufacturing | Logistics | Financial services |
| --- | --- | --- | --- |
| Identity and history | Work orders, parts and revisions | Consignments, carriers and checkpoints | Parties, accounts and limit changes |
| Review a new field | Batch grade | Handling code | Channel reference |
| Stop at Landing | Negative yield | Unknown scan event | Invalid currency |
| Reject the Consumer Mart | Build without material cost | Delivery without carrier tariff | Trade without exchange rate |

</details>

## Optional Extensions

**Docker PostgreSQL:** [Start the disposable source](docs/demo-guide.md#start-the-disposable-source). `make demo-postgres` replaces just the POS snapshot for `commercial_margin`. `make demo` is a [standalone PostgreSQL DDL drift exercise](docs/demo-guide.md#compare-decisions) for the separate `customer_orders` product.

**BigQuery + OpenTofu:** follow the [deployment guide](docs/gcp-deployment.md#disposable-sandbox) for `make setup-gcp`, `make gcp-up`, `make gcp-demo-pass`, `make gcp-demo-fail` and `make gcp-down`. dbt models compile offline for BigQuery; live GCP provisioning and execution are opt-in, user-verified, and may incur charges.

[Demo guide](docs/demo-guide.md) · [Drift policies](docs/drift-policies.md) · [Governance](docs/contract-governance.md) · [Automation](docs/automation.md) · [Example Domain #1 (archive)](https://github.com/royroyroys/odcs-data-vault/tree/b9dbe401f0c8843c897469598515b78316a84b07) · [MIT licence](LICENSE)
