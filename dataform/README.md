# Dataform project

The dlt-owned raw tables are declarations. Dataform owns staging, Raw Vault objects, assertions and the information mart.

Replace `your-gcp-project` in `workflow_settings.yaml` or provide the appropriate Dataform project configuration before running against GCP.

The project uses Dataform's isolated core environment. Install the CLI separately and keep `package.json`, `package-lock.json` and `node_modules` out of this directory.

```bash
npm install --global @dataform/cli@3.2.1
dataform compile
dataform run
```

Staging models select explicit columns. A new raw source attribute therefore remains contained until a reviewed model change promotes it.
