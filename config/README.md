# Configuration

Each part of the configuration has one job:

- `environments/` holds runtime settings such as the artefact location.
- [showcase.yaml](showcase.yaml) binds logical roles to platforms, owners, transports, Landing tables and contract paths. Its `consumer` selects the dbt project and Consumer Mart contract.
- `pipelines/` holds source selection, contract paths and destination settings.
- `policies/` holds the central dlt schema-contract behaviour and drift decisions. Each ODCS schema object names one of these files in `ingestion.driftPolicy`.

Keep secrets out of this directory. Use environment variables locally and ADC or workload identity for Google Cloud.

## Replacing a platform

1. Keep the role, for example `erp`. Supply a [reviewed source contract](../contracts/sources/) with both warehouse servers, a new Satellite and a collision code, and bind `costs` to the new Landing table. The registry's `collision_code` and `drift_policy` must match `dv.recordSource` and `ingestion.driftPolicy` on every object, or compilation and loading stop.
2. Choose any transport for the role. In each scenario directory, files are named after their Landing table. `rest_api` paginates a JSON fixture at `<api_prefix>/<feed>?page=N` on a temporary loopback port, returning `items` and `next_page`. `postgres_sql` reads the configured local schema with `--postgres`, and a JSON snapshot otherwise. `csv_batch` reads headers and keeps keys as text. `ndjson_export` reads one object per non-blank line.
3. Keep the logical fields the role uses, including canonical SKU, centre and unit cost for `costs`. To replace the CRM, point each commerce role's `customer_reference` at the matching field on the new golden contact. For a sister channel, add a role with its own names, collision code, `orders` and `order_lines`, plus a reviewed identity reference if one exists. Without a reference, its customers stay `Unmatched`. Line IDs must stay globally unique under the current Consumer Mart contract.
4. Run `uv run odcs-control contracts compile`. Inspect the generated source metadata, staging views, Hubs, Links and Satellites, then run `make check`. The [compiler test](../tests/unit/test_compile_contracts.py) swaps a cost provider without changing the mart. A different business grain or a new transport protocol needs its own design and review.
