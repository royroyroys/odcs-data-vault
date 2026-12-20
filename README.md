# ODCS Data Vault

**Should a sale of `-19.99` reduce today's sales figures?** At Patchwork Co., a fictional clothing retailer selling online and in stores, refunds are separate from sales. An order total can be zero, but not negative.

The **Open Data Contract Standard (ODCS)** lets teams put that agreement in a [reviewed YAML file](contracts/showcase/sandbox_retail/contract.odcs.yaml). Here the same file also defines the BigQuery landing tables and tells Dataform how to build the warehouse.

## Try it locally

From the repository root with [uv 0.14.x](https://docs.astral.sh/uv/getting-started/installation/) and Make:

```bash
make ui
```

Open **[127.0.0.1:8080](http://127.0.0.1:8080)**. No Docker, database, cloud account or `make setup` needed. For a terminal-only comparison, run `make preview`.

1. In **Red sample**, change order `9001` from `teleported` to `shipped`. Click **Recheck batch**. One bad sale still stops the whole batch.
2. The receipt for order `9002` shows a sale of `19.99`. Correct the sign and recheck to see **PASS**. **Reset** restores the original data.

The preview checks required fields, allowed values and numeric minimums in memory. It shows the warehouse plan without loading anything. SQL, freshness and live table checks require the [BigQuery sandbox](docs/gcp-deployment.md#disposable-sandbox).

## What the warehouse keeps

```mermaid
flowchart LR
    C["Customer 1001"] --- L["Placed"] --- O["Order 5001"]
    O --- H["Status history<br/>processing → shipped"]
    H -->|"Latest only"| M["Report<br/>shipped"]
```

In the **curated pipeline**, Digital Commerce owns PostgreSQL checkout. Data Platform keeps stable IDs in **hubs**, relationships in **links** and changes in **satellites**. Finance & Merchandising use [customer_orders](contracts/products/customer_orders/contract.odcs.yaml) to see the latest status without counting the same sale twice.

The local samples and cloud sandbox are a separate, smaller example: they stop at the vault, not the mart.

## Go further

| Try this | See why it matters |
| --- | --- |
| [Change checkout without changing a report](docs/demo-guide.md) | Review a new loyalty field, but block a renamed customer ID. |
| [Follow a contract into the warehouse](docs/architecture.md) | See which parts are generated and where a failed check stops the load. |
| [Review a contract change](docs/contract-governance.md) | Check compatibility before changing a promise to consumers. |

[Development](docs/local-development.md) · [Operations](docs/operations.md) · [Automation](docs/automation.md) · [MIT licence](LICENSE)
