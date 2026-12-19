# Contract governance

## Current contracts

Three contracts are registered:

- `retail_source` covers selected PostgreSQL objects and their raw BigQuery representation in the curated pipeline.
- `customer_orders` covers the curated Dataform information mart.
- `sandbox_retail` is the portable, synthetic showcase contract used by the generic sandbox.

The first two are producer and consumer boundaries. The showcase is a standalone example, not a third boundary in the curated pipeline.

## Change process

1. Run a drift scan or create a contract-change issue.
2. Identify consumer and Data Vault impact.
3. Update `contract.odcs.yaml`, its changelog and relevant models in the same pull request.
4. Review compatibility against the base branch:

   ```bash
   uv run odcs-control contracts changelog --contract retail_source --against origin/main
   uv run odcs-control contracts breaking --contract retail_source --against origin/main
   ```

5. Run lint and applicable source, raw and product tests.
6. Document migrations and backfills for Data Vault structural changes.
7. Create immutable release snapshots only through the release process.

Business-key changes always require architectural review because they can affect hubs, links and historical continuity.

## Checks and publication

`make docs-export` writes a static HTML page for every registered contract under `.artifacts/contract-catalog/`.

Contract tests require a configured server. Select property checks for a narrower schema review, or omit `--checks` for the full test supported by that server:

```bash
uv run odcs-control contracts test --contract sandbox_retail --server bigquery --checks properties
uv run odcs-control contracts test --contract sandbox_retail --server bigquery
```

Property-only tests are not a credential-free substitute for lint. The supplied GitHub Actions workflow runs offline lint and compilation; live contract tests belong in a configured integration environment.

## Versioning

- **Patch:** documentation or metadata changes with no behavioural impact.
- **Minor:** reviewed additive changes that preserve consumer compatibility.
- **Major:** removals, renames, incompatible types or weakened consumer guarantees.
