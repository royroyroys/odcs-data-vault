# Configuration

Configuration is divided by responsibility:

- `environments/` contains runtime settings such as the artefact location.
- `pipelines/` contains source selection, contract paths and destination settings.
- `policies/` contains central dlt schema-contract behaviour and drift decisions, named by each ODCS schema object's `ingestion.driftPolicy`.

Secrets are never stored here. Use environment variables locally and ADC or workload identity for Google Cloud.
