# Operations

## Read-only alignment

The intended scheduled commands are:

```bash
odcs-control --env dev drift scan retail_postgres
odcs-control --env dev verify all retail_postgres --target bigquery
```

A drift scan may return a dedicated review exit code for additive controlled drift and a different failure code for blocked drift. Contract verification failures must not trigger automatic contract edits.

## Evidence

Each run has a unique ID and a run directory containing a status record and stage-specific evidence. Do not commit `.artifacts/` because it can contain operational metadata.

## Failure boundaries

- Blocked drift stops the coordinated pipeline before dlt.
- Raw contract failure stops before dbt.
- dbt failure stops before product verification.
- No multi-table atomicity is claimed across independent dlt and dbt operations.
- Recovery and rerun behaviour must be verified against real GCP before being presented as production-ready.
