# ODCS contract-led data warehouse

A reference data warehouse in which reviewed **Open Data Contract Standard (ODCS) v3.2.0** YAML drives ingestion, quality gates, generated dbt models, infrastructure metadata, documentation and BI/AI definitions. Run a batch to see which data reaches a report, which changes need review and which errors stop publication.

The example business is **Tally & Twill Group**, a fictional retailer whose Shopify Plus, Store POS, SAP S/4HANA and Salesforce CRM systems are simulated on DuckDB. You need no SaaS accounts, Docker or cloud login. [Try it locally](#try-it-locally) or [use it as a template](docs/using-as-a-template.md) for another modelling pattern, platform, warehouse or industry.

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

### Tech stack

| Tool | Job |
| --- | --- |
| ODCS v3.2.0 | Define schemas, owners, quality rules and the meaning of each measure in reviewed YAML. |
| `dlt` | Append feeds to Landing and apply schema drift policies at load time. |
| `datacontract-cli` | Test Landing before modelling and the Consumer Mart before publication. |
| dbt 2.0 + DuckDB | Build and test Data Vault 2.0 history and calculate merchandise margin locally. |
| NiceGUI | Run guided scenarios and approve a field in a scratch copy of a contract to see what it generates. |

`dlt` and `datacontract-cli` read the same contract, and neither tool changes it.

### Approve a change in the workbench

Run `make ui` and follow the three steps:

1. **Run the baseline batch.** Load six feeds and build the Raw Vault and margin mart.
2. **Introduce an unexpected field.** POS sends `pickup_store = MEL-014`. The `controlled` policy keeps it in Landing, and generated staging leaves it out.
3. **Approve in scratch contract.** Compare the ODCS, generated dbt SQL, technical HTML and infrastructure diffs, then see the batch run with the approved field.

Approval changes only a per-session copy of the repository and its DuckDB file, never the reviewed contracts, generated models or CLI warehouse. Other buttons show a rejected batch, loyalty history and a quarantined mart. For a visual overview, run `make docs-export` and open `.artifacts/contract-catalog/index.html`.

### What a contract looks like

An excerpt from the [Shopify contract](contracts/sources/shopify/contract.odcs.yaml). A new column can land for review, but an unknown payment status or a line discount larger than the line total stops the batch.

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

## The retail example

Commercial Analytics wants to know **how much each channel earned after discounts, refunds and landed costs**. Data Platform runs the control plane and Raw Vault. Four teams supply six feeds:

| Simulated source | Owner | Input | Drift policy |
| --- | --- | --- | --- |
| [Shopify Plus](contracts/sources/shopify/contract.odcs.yaml) | Digital Commerce | Paginated loopback REST, orders and lines | `controlled` |
| [Store POS](contracts/sources/pos/contract.odcs.yaml) | Retail Operations | JSON snapshot or Docker PostgreSQL, orders and lines | `controlled` |
| [SAP S/4HANA](contracts/sources/sap/contract.odcs.yaml) | ERP, Supply Chain & Finance | CSV costs by SKU and distribution centre | `strict` |
| [Salesforce CRM](contracts/sources/salesforce/contract.odcs.yaml) | Marketing & CX | NDJSON loyalty contacts | `availability` |

### Four automated decisions

| Decision | What changes upstream | What the pipeline does | Why it matters | Try it |
| --- | --- | --- | --- | --- |
| **Stop** | Shopify sends `captured` and applies a whole A$50 voucher to an A$45 line. | Landing fails. dbt does not run. | Invalid promo sales never reach the Raw Vault. | [`make demo-fail`](docs/demo-guide.md#friday-an-unsplit-order-voucher) |
| **Quarantine** | A new SKU sells before SAP supplies its cost. | Landing passes and dbt builds the mart. The consumer check flags it as untrusted. | Buyers do not mistake a missing cost for extra profit. | [`make demo-quarantine`](docs/demo-guide.md#thursday-a-seasonal-sku-has-no-cost) |
| **Allow for review** | POS adds `pickup_store` (`MEL-014`). | `controlled` keeps the field in Landing and out of approved models. | Click & Collect can launch while the team reviews the field. | [`make ui`](docs/demo-guide.md#browser-contract-workbench) |
| **Discard** | CRM exports an unapproved `customer_mobile`. | `availability` drops the field before Landing and keeps the contact. | Loyalty reporting continues without storing the phone number. | [`make demo-pass && make inspect`](docs/demo-guide.md#monday-reconcile-margin) |

## Try it locally

You need [Make and uv 0.14.x](docs/local-development.md#prerequisites), or open the [Dev Container](.devcontainer/devcontainer.json) in VS Code or GitHub Codespaces. Run each command separately from the repository root. The first `make setup` downloads tools, so it takes longer.

```bash
make setup            # Once; automatic in the Dev Container
make demo-pass        # Load six feeds, check Landing, build and check the mart
make inspect          # Read counts, drift evidence, order lines and totals without SQL
make demo-fail        # Expected non-zero: the source gate stops dbt
make demo-quarantine  # Expected non-zero: a missing cost fails the isolated mart
make ui               # Open http://127.0.0.1:8080, then Ctrl+C to stop
make demo-reset       # Optional: delete the selected local warehouse and its log
```

On a fresh warehouse, `make inspect` shows **19 Landing rows → 4 eligible order lines → A$300.00 net sales and A$157.50 gross margin**. After `make demo-fail` it also counts the rejected rows, while the mart keeps the previous build's results. See [operations](docs/operations.md) for offline setup, choosing a warehouse file and recovery.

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

`make preview` compares samples without loading them, `make test` runs the isolated test suite and `make help` lists every command.

## Code tour

1. [config/showcase.yaml](config/showcase.yaml): each logical role with its owner, transport, feeds and contract.
2. [contracts/sources/shopify/contract.odcs.yaml](contracts/sources/shopify/contract.odcs.yaml): the status enum, voucher query and `ingestion.driftPolicy`.
3. [contracts/products/commercial_margin/contract.odcs.yaml](contracts/products/commercial_margin/contract.odcs.yaml): the grain, required costs and BI/AI definitions that separate gross order totals from net merchandise sales.
4. [dbt/models/](dbt/models/) and [src/odcs_control/](src/odcs_control/): the [margin joins](dbt/models/marts/commercial_margin.sql), and where the [runner](src/odcs_control/application/run_sandbox.py) stops or continues.
5. [Workbench service](src/odcs_control/application/workbench.py) and [NiceGUI page](src/odcs_control/ui/main.py): how a scratch approval runs the real compiler, gates and warehouse, then shows the diffs.

## Use as a template

| Part | Keep or change |
| --- | --- |
| **Control plane: keep** | Reviewed ODCS contracts, logical registry, drift projection and the two quality gates. |
| **Modelling pattern: change** | Replace the Raw Vault with a Kimball star schema or One Big Table (OBT) behind the same Landing and Consumer Mart contracts. |
| **Source platforms: change** | Bind different providers to the same roles, or add a transport adapter. |
| **Target warehouse: change** | DuckDB and BigQuery work today. Snowflake, Databricks or PostgreSQL need integration work. |
| **Industry: change** | Replace business keys, sample feeds, quality rules, models and product definitions. |

Start with the [template guide](docs/using-as-a-template.md). Read the [architecture trade-offs](docs/architecture-tradeoffs.md) before deciding how much history to keep.

<details>
<summary>How the same controls apply in manufacturing, logistics and financial services</summary>

| Control | Manufacturing | Logistics | Financial services |
| --- | --- | --- | --- |
| Identity and history | Work orders, parts and revisions | Consignments, carriers and checkpoints | Parties, accounts and limit changes |
| Review a new field | Batch grade | Handling code | Channel reference |
| Stop at Landing | Negative yield | Unknown scan event | Invalid currency |
| Reject the Consumer Mart | Build without material cost | Delivery without carrier tariff | Trade without exchange rate |

</details>

## Optional extensions

**Docker PostgreSQL:** [start the disposable source](docs/demo-guide.md#start-the-disposable-source). `make demo-postgres` reads the POS feed from PostgreSQL in place of the JSON snapshot. `make demo` runs a separate [PostgreSQL schema drift exercise](docs/demo-guide.md#compare-decisions) for the `customer_orders` product.

**BigQuery + OpenTofu:** follow the [deployment guide](docs/gcp-deployment.md#disposable-sandbox) for `make setup-gcp`, `make gcp-up`, `make gcp-demo-pass`, `make gcp-demo-fail` and `make gcp-down`. The dbt models compile for BigQuery offline. Live GCP runs are optional, have not been verified and may incur charges.

[Demo guide](docs/demo-guide.md) · [Drift policies](docs/drift-policies.md) · [Governance](docs/contract-governance.md) · [Automation](docs/automation.md) · [Example Domain #1 (archive)](https://github.com/royroyroys/odcs-data-vault/tree/b9dbe401f0c8843c897469598515b78316a84b07) · [MIT licence](LICENSE)
