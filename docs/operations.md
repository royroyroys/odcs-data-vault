# Operations

## Read-only alignment

The intended scheduled commands are:

```bash
odcs-control --env dev drift scan retail_postgres
odcs-control --env dev verify all
```

A drift scan may return a dedicated review exit code for additive controlled drift and a different failure code for blocked drift. Contract verification failures must not trigger automatic contract edits.

## Evidence

Each run has a unique ID and a run directory containing a status record and stage-specific evidence. Do not commit `.artifacts/` because it can contain operational metadata.

## Performance

Run `make performance` or `uv run odcs-control performance run`. The command writes `performance.json` to a new run directory and uses `time.perf_counter` and `tracemalloc` from the standard library. It adds no benchmarking dependency.

The first baseline was recorded on 19 December 2026 with Python 3.15.2 in a Linux sandbox using the minimal core environment. CLI timing starts a new Python process with a warm operating-system cache. Memory figures are the peak additional allocations for one in-process operation, excluding benchmark fixture creation.

| Check | Median | Peak memory |
| --- | ---: | ---: |
| CLI `version` process start | 25.739 ms | Not sampled |
| Repository validation | 1.561 ms | 132.1 KiB |
| Source contract parse | 2.552 ms | 133.4 KiB |
| Drift classification across 2,000 columns | 2.750 ms | 10.4 KiB |

The drift check sustained about 727,000 columns per second in this environment. These figures are a repeatable local baseline, not a production target or a cross-machine regression gate. Later phases must measure dlt rows per second and peak memory, Dataform compilation and execution, BigQuery contract checks, and NiceGUI initial rendering and refresh responsiveness. CI should retain trends before introducing timing budgets.

## Failure boundaries

- Blocked drift stops the coordinated pipeline before dlt.
- Raw contract failure stops before Dataform.
- Dataform failure stops before product verification.
- No multi-table atomicity is claimed across independent dlt and Dataform operations.
- Recovery and rerun behaviour must be verified against real GCP before being presented as production-ready.
