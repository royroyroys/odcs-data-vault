# Configuration

Configuration is split by job, so each file has one responsibility:

- `environments/` contains runtime settings such as the artefact location.
- [showcase.yaml](showcase.yaml) binds logical roles to platforms, owners, transports, Landing tables, and contract paths. Its `consumer` selects the dbt project and Consumer Mart agreement.
- `pipelines/` contains source selection, contract paths, and destination settings.
- `policies/` contains the central dlt schema-contract behaviour and drift decisions. Each ODCS schema object names one of these files in `ingestion.driftPolicy`.

Secrets stay out of this directory. Use environment variables locally, and ADC or workload identity for Google Cloud.

## Replacing a platform

1. Keep the role, for example `erp`. Supply a [reviewed source agreement](../contracts/sources/) with both warehouse servers, a new Satellite, and a collision code. Bind `costs` to the new landing table. The registry's `collision_code` and `drift_policy` must match `dv.recordSource` and `ingestion.driftPolicy` on every object. A mismatch stops compilation and loading.
2. Choose the transport independently of the role. Files use the landing table name as the stem in each scenario directory. `rest_api` paginates a JSON fixture at `<api_prefix>/<feed>?page=N` on a temporary loopback port, returning `items` and `next_page`. `postgres_sql` uses the configured local schema with `--postgres`, and a JSON snapshot otherwise. `csv_batch` reads headers and preserves textual keys. `ndjson_export` reads one object per non-blank line.
3. Keep the logical fields used by the role, including canonical SKU, centre, and unit cost for `costs`. For a CRM replacement, update each commerce role's `customer_reference` to its matching field on the new golden contact. For a sister channel, add a role with distinct names, collision code, `orders`, and `order_lines`, plus a reviewed identity reference if one exists. Without a reference, its customers remain `Unmatched`. Line IDs must remain globally unique under the current Consumer Mart contract.
4. Run `uv run odcs-control contracts compile`. Inspect the generated source metadata, staging views, Hubs, Links, and Satellites, then run `make check`. The [compiler test](../tests/unit/test_compile_contracts.py) swaps a cost provider and leaves the mart unchanged. A different business grain or a new transport protocol needs separate design and review.
