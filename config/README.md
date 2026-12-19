# Configuration

Configuration is divided by responsibility:

- `environments/` contains runtime settings such as the artefact location.
- `pipelines/` contains source selection, contract paths and destination settings.
- `policies/` contains dlt schema-contract behaviour and drift decisions.

Secrets are never stored in these files. Environment files name the environment variables that provide credentials.
