# Dataform project

Dataform declares dlt-owned raw tables and owns staging, Raw Vault objects, assertions and the information mart. Staging models select explicit columns, so a new raw attribute remains contained until a reviewed model change promotes it.

The project contains two model sets:

- Curated retail definitions under `definitions/staging`, `definitions/assertions` and `definitions/information_marts`.
- `definitions/generated/sandbox.js`, which builds sandbox models from the committed `includes/contracts.json`.

Use the repository-local CLI and preserve Dataform's isolated-core layout by keeping npm files and `node_modules` outside this directory:

```bash
make setup
uv run odcs-control contracts compile
cd dataform
../node_modules/.bin/dataform compile
```

For the GCP sandbox, return to the repository root and use `make demo-pass` or `make demo-fail`. The sandbox runner writes the gitignored `.df-credentials.json`, updates `workflow_settings.yaml` and executes only fully qualified generated actions. Do not substitute an unscoped `dataform run`.

For the curated pipeline, configure `workflow_settings.yaml` and run `uv run odcs-control pipeline run retail_postgres --policy controlled` from the repository root. Its complete live execution path remains unverified. A successful Dataform compile is not end-to-end evidence.
