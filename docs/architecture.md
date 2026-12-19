# Architecture

## Control plane

`odcs-control` coordinates application services. The standard-library CLI and NiceGUI call the same use cases; neither owns the drift rules.

```text
CLI and NiceGUI
      |
      v
Application use cases
      |
      v
Drift, policy and contract-compilation domain logic
      |
      v
PostgreSQL, dlt, datacontract-cli, Dataform, BigQuery and artefact adapters
```

The compiler parses the official ODCS model and deterministically produces Dataform metadata and quickstart OpenTofu variables. Only the Dataform metadata is committed.

## Curated retail pipeline

1. PostgreSQL exposes selected source tables.
2. A source drift scan compares approved ODCS objects with observed metadata.
3. datacontract-cli tests source schema, quality and supported service levels.
4. dlt appends selected resources to the `retail_raw` BigQuery dataset using the selected schema policy.
5. Dataform declares raw tables and builds staging, hubs, links, satellites, assertions and the `customer_orders` mart.
6. The product contract is tested against the information mart.
7. JSON and Markdown evidence is written under `.artifacts/runs`.

## Portable sandbox

The showcase contract compiles into generated Dataform staging, hub, satellite, link and assertion models. The sandbox runner appends JSON payloads, tests the BigQuery contract and runs only those generated actions. A failed contract gate stops before Dataform.

## Ownership

- ODCS defines reviewed source, sandbox and consumer agreements.
- dlt owns raw ingestion state and physical schema evolution.
- Dataform owns transformation objects, not the dlt ingestion schema.
- OpenTofu owns GCP infrastructure. Quickstart landing tables ignore later schema changes so OpenTofu does not revert dlt's columns.
- GitHub Actions is the intended CI and scheduling layer. See [automation](automation.md) for its current status.
