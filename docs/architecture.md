# Architecture

## Control plane

`odcs-control` coordinates application services. The standard-library CLI and NiceGUI are two entry points to the same use cases; neither owns the drift rules.

```text
CLI and NiceGUI
      |
      v
Application use cases
      |
      v
Pure drift and policy domain
      |
      v
Postgres, dlt, datacontract-cli, Dataform, BigQuery and artefact adapters
```

## Data plane

1. Postgres exposes selected source tables.
2. The source drift scan compares approved ODCS objects with observed metadata.
3. datacontract-cli tests source schema, quality and supported service levels.
4. dlt loads selected resources into the `retail_raw` BigQuery dataset using the selected schema policy.
5. Dataform declares raw tables and builds staging, hubs, links, satellites, assertions and the `customer_orders` mart.
6. The product contract is tested against the resulting information mart.
7. JSON and Markdown evidence is written under `.artifacts/runs` locally and intended for managed artefact storage in deployed runs.

## Ownership

- dlt owns raw ingestion state and physical load behaviour.
- Dataform owns transformation objects, not the dlt ingestion schema.
- ODCS owns reviewed source and consumer agreements.
- Terraform owns GCP infrastructure.
- GitHub Actions is the intended CI and scheduling layer; workflow creation is tracked separately until repository workflow permission is available.
