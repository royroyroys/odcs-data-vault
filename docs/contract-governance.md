# Contract governance

## Current contracts

- `retail_source` covers selected Postgres objects and raw BigQuery expectations.
- `customer_orders` covers the Dataform information mart.

## Change process

1. Run a drift scan or create a contract-change issue.
2. Identify the consumer and Data Vault impact.
3. Update the current `contract.odcs.yaml`, changelog and relevant models in the same pull request.
4. Run `contracts changelog` and `contracts breaking` against the base branch.
5. Run source, raw and product tests as applicable.
6. Document migrations and backfills for Data Vault structural changes.
7. Create an immutable release snapshot only through the release process.

## Versioning guide

- Patch: documentation or metadata changes with no behavioural impact.
- Minor: reviewed additive changes that preserve consumer compatibility.
- Major: removals, renames, incompatible types or weakened consumer guarantees.

Business-key changes always require architectural review because hubs, links and historical continuity can be affected.
