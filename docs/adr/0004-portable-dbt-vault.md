# ADR 0004: One dbt 2.0 vault, local DuckDB first (Path A)

## Status

Accepted. Changes the internal test engine from [ADR 0003](0003-contracts-at-boundaries.md); the contract boundaries are unchanged.

## Decision

Replace BigQuery-only Dataform with the Apache-2.0 `dbt-oss` binary. Run the same project on DuckDB by default and on BigQuery with `--target bigquery`. Keep OpenTofu for optional GCP provisioning. The project uses one generator, a Python toolchain and local Data Vault macros.

`make setup` installs the pinned binary through `uv tool install`. Its bundled drivers mean no Python dbt adapters need resolving on Python 3.15. The separate contract CLI uses Python 3.14. The DuckDB writer requests the 1.5 storage format, because the 1.5 driver in dbt-oss 2.0.15 cannot read Python DuckDB 2's default files. Close the writer before starting either reader.

## Why

Before this, CI could only compile transformations, and proving the first load, replay, history and failure boundaries needed a cloud project. DuckDB runs the real loaders, contract tests, SQL and consumer checks with no warehouse cost. BigQuery compilation skips warehouse introspection, so CI can render cloud SQL without ADC. That proves the SQL renders; BigQuery permissions and runtime compatibility still need a live project.

## Consequences

- Reviewed ODCS v3.2.0 remains the source of truth. One projection supplies dlt hints; another supplies explicit dbt columns, models, tests and optional BigQuery table definitions. Neither inferred schemas nor generated SQL change ODCS.
- The omnichannel showcase and the separate checkout exercise share the compiler but use different warehouse schemas. In the showcase, online and store order numbers can overlap, so count orders across channels with `order_hk`. `commercial_margin` requires a globally unique `order_line_id`, while `order_id` can repeat across channels.
- Landing SQL checks enforce uniqueness at each feed's grain **within** a load; the same source key may appear in later loads. Hub and Link hash keys stay unique in their tables.
- The incremental models need no existing relation on first load. Satellites compare consecutive observations in dlt load order, so A → B → A keeps three versions, at the cost of scanning retained Landing history. This assumes serial loads and one observation per key per load. Processing time is the warehouse load time, which is separate from business effective time.
- Hash inputs are length-prefixed and distinguish null from an empty string. Timestamp inputs use epoch microseconds, and decimals use nine decimal places. A legacy vault with another hash convention must be rebuilt in new datasets from reviewed Landing history and reconciled before consumers switch.
- Snowflake and Databricks can reuse the project structure, but neither is included. Each needs a tested profile, ingestion destination and ODCS server, plus dialect checks for hashing, numeric and timestamp rendering, incremental materialisation and permissions.
