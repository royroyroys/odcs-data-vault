# Demo guide

Patchwork Co. is a fictional omnichannel clothing retailer. Digital Commerce ships checkout changes, Data Platform operates the contract control plane and Data Vault, and Finance & Merchandising consume trusted order history. The story lives only in documentation and contract metadata; the commands and platform remain domain-agnostic.

## Act 1: Normal seasonal trading (`make demo-pass`)

After creating the disposable sandbox with `make up`, run `make demo-pass`. Clean customer and order payloads from `sample_data/green/` pass the ODCS gate, then Dataform runs the generated sandbox staging, Hub, Link, Satellite and assertion actions.

The curated `information_marts.customer_orders` model shows the Finance & Merchandising consumption boundary. It is not one of the generated sandbox actions selected by `make demo-pass`, so do not present the sandbox run as populating that mart.

## Act 2: Customer profile or loyalty change (`make demo-pass`)

Edit one attribute in `sample_data/green/customers.json`, such as changing a `loyalty_tier`, then re-run `make demo-pass`. Landing remains append-only, unchanged rows are idempotent, and the generated Satellites insert a new historised version only when the payload hash changes.

## Act 3: Broken checkout release (`make demo-fail`)

`sample_data/red/orders.json` contains an unlisted `order_status` of `teleported` and a negative `order_total`. The rows land append-only for forensic audit, `datacontract-cli` exits non-zero, and the runner halts before Dataform can touch the Raw Vault.

## Act 4: Unannounced checkout column (`odcs-control scenarios run additive-attribute --policy controlled`)

Start the local fixture with `make source-up`, then run `uv run odcs-control scenarios run additive-attribute --policy controlled`. The scenario adds nullable `loyalty_tier` to the PostgreSQL checkout source:

- `controlled` accepts the physical addition and raises a contract-review decision.
- `strict` blocks the unannounced physical change.
- `availability` discards the uncontracted value for availability-first consumers.

Business-key changes always require architectural review. The reviewed ODCS contract and dlt runtime state never silently rewrite one another.

## Supporting local checks

1. Run `uv run odcs-control config validate` and show the three registered contracts.
2. Run `make docs-export` and open the static contract catalogue.
3. Run `uv run odcs-control drift scan retail_postgres` against the aligned source.
4. Repeat `additive-attribute` with `strict` and `availability` to compare decisions.
5. Run `incompatible-type`, `removed-attribute` and `business-key-change` to show blocking behaviour.
6. Inspect `.artifacts/runs`, then open the same run history in NiceGUI with `make ui`.

Automated scenario runs revert their SQL changes.

## Swap the domain

Replace `contracts/` with manufacturing, logistics or financial services contracts to reuse the same control plane and Data Vault pattern. No `odcs-control`, OpenTofu module or Dataform generator change is required for that domain swap.

The live GCP sequence is not yet verified. Do not present expected behaviour as recorded evidence until that run has completed successfully.
