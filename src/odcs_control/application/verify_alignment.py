from __future__ import annotations

from pathlib import Path

from odcs_control.adapters.datacontract_adapter import CommandResult, DataContractAdapter
from odcs_control.settings import (
    ContractLocation,
    find_repo_root,
    load_pipeline,
    pipeline_contracts,
    showcase_settings,
)

# Fixed-date sample receipts cannot meet a rolling live-source freshness SLA.
FIXTURE_CHECKS = "properties,quality"


def verify_source(pipeline_name: str) -> CommandResult:
    pipeline = load_pipeline(pipeline_name)
    source, _ = pipeline_contracts(pipeline)
    return DataContractAdapter().test(source, pipeline.contract.postgres_server)


def verify_raw(
    pipeline_name: str | None,
    target: str = "duckdb",
    root: Path | None = None,
    *,
    database: Path | None = None,
    dataset_prefix: str | None = None,
) -> CommandResult:
    if pipeline_name is None:
        adapter = DataContractAdapter()
        results = [
            adapter.test(
                ContractLocation(name=path.parent.name, path=path),
                target,
                FIXTURE_CHECKS,
                landing=True,
                duckdb_database=database,
                dataset_prefix=dataset_prefix,
            )
            for path in (s.contract for s in showcase_settings(root).sources.values())
        ]
        failures = [r for r in results if not r.succeeded]
        representative = failures[0] if failures else results[-1]
        output = "\n".join(
            f"{Path(r.command[-1]).parent.name}: {r.output}" for r in failures or results
        )
        return CommandResult(representative.command, representative.returncode, output)
    pipeline = load_pipeline(pipeline_name, root)
    source, _ = pipeline_contracts(pipeline)
    return DataContractAdapter().test(source, source.servers[target], landing=True)


def verify_products(
    pipeline_name: str | None,
    target: str = "duckdb",
    root: Path | None = None,
    *,
    database: Path | None = None,
) -> CommandResult:
    root = root or find_repo_root()
    if pipeline_name is None:
        dbt = showcase_settings(root).consumer
        product = ContractLocation(name=dbt.product_contract.parent.name, path=dbt.product_contract)
        server = dbt.product_server if target == "bigquery" else target
        return DataContractAdapter().test(product, server, FIXTURE_CHECKS, duckdb_database=database)
    _, product = pipeline_contracts(load_pipeline(pipeline_name, root))
    return DataContractAdapter().test(product, product.servers[target])
