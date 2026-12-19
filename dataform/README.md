# Dataform project

The dlt-owned raw tables are declarations. Dataform owns staging, Raw Vault objects, assertions and the information mart.

Replace `your-gcp-project` in `workflow_settings.yaml` or provide the appropriate Dataform project configuration before running against GCP.

```bash
npm ci
npm run compile
npm run run
```

Staging models select explicit columns. A new raw source attribute therefore remains contained until a reviewed model change promotes it.
