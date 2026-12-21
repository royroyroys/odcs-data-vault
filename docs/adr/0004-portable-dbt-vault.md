# ADR 0004: One dbt 2.0 vault, local DuckDB first (Path A)

## Status

Accepted. This changes the internal test engine in [ADR 0003](0003-contracts-at-boundaries.md). The contract boundaries stay the same.

## Decision

Replace BigQuery-only Dataform with the Apache-2.0 `dbt-oss` binary. Run the same project on DuckDB by default, and on BigQuery with `--target bigquery`. Keep OpenTofu as optional GCP provisioning. The project uses one generator, a Python toolchain, and local Data Vault macros.

`make setup` installs the pinned binary through `uv tool install`. Its bundled drivers avoid resolving Python dbt adapters on Python 3.15. The separate contract CLI uses Python 3.14. The DuckDB writer requests the 1.5 storage format, because Python DuckDB 2's default files cannot be read by the 1.5 driver in dbt-oss 2.0.15. Close the writer before invoking either reader.

## Why

Previously CI could compile transformations, and a cloud project was required to prove the first load, replay, history, and failure boundaries. DuckDB exercises the real loaders, contract tests, SQL, and consumer verification at $0 warehouse cost. BigQuery compilation skips warehouse introspection, so CI can render cloud SQL without ADC. Compilation shows that the SQL renders. BigQuery permissions and runtime compatibility still need a live project.

## Consequences

- Reviewed ODCS v3.2.0 still owns the agreement. One projection supplies dlt hints. Another supplies explicit dbt columns, models, tests, and optional BigQuery table definitions. Inferred schemas and generated SQL both leave ODCS unchanged.
- The omnichannel showcase and the separate checkout exercise use the same compiler and different warehouse schemas. In the showcase, online and store order numbers can overlap. Use `order_hk` to count orders across channels. `commercial_margin` requires a globally unique `order_line_id`. `order_id` can repeat across channels.
- Landing SQL checks enforce uniqueness at each feed's grain **within** a load. The same source key may appear in later loads. Hub and Link hash keys remain unique in their respective tables.
- The incremental models need no prior relation on first load. Satellites compare consecutive observations in dlt load order, so A → B → A preserves three versions. The trade-off is scanning retained landing history. This assumes serial loads and one observation per key per load. Processing time is the warehouse load time. Business effective time is a separate concept.
- Hash inputs are length-prefixed and distinguish null from an empty string. Timestamp inputs use epoch microseconds, and decimals use nine fractional places. A legacy vault that used another hash convention needs a rebuild in new datasets from reviewed landing history, then a reconcile before consumers switch.
- Snowflake and Databricks can reuse the project structure. Each still needs a tested profile, ingestion destination, ODCS server, and dialect checks for hashing, numeric and timestamp rendering, incremental materialisation, and permissions. Neither target ships here.
