from __future__ import annotations

from pathlib import Path

from odcs_control.adapters.datacontract_adapter import CommandResult, DataContractAdapter
from odcs_control.application.compile_contracts import showcase_path
from odcs_control.domain.compile import compile_contract
from odcs_control.settings import (
    ContractLocation,
    find_repo_root,
    load_pipeline,
    pipeline_contracts,
)

# Fixed-date sample receipts cannot meet a rolling live-source freshness SLA.
FIXTURE_CHECKS = "properties,quality"


def verify_source(pipeline_name: str) -> CommandResult:
    pipeline = load_pipeline(pipeline_name)
    source, _ = pipeline_contracts(pipeline)
    return DataContractAdapter().test(source, pipeline.contract.postgres_server)


def verify_raw(
    pipeline_name: str | None, target: str = "duckdb", root: Path | None = None
) -> CommandResult:
    if pipeline_name is None:
        path = showcase_path(root or find_repo_root())
        contract = ContractLocation(name=path.parent.name, path=path)
        return DataContractAdapter().test(contract, target, FIXTURE_CHECKS, landing=True)
    pipeline = load_pipeline(pipeline_name, root)
    source, _ = pipeline_contracts(pipeline)
    return DataContractAdapter().test(source, source.servers[target], landing=True)


def verify_products(
    pipeline_name: str | None, target: str = "duckdb", root: Path | None = None
) -> CommandResult:
    root = root or find_repo_root()
    pipeline = load_pipeline(pipeline_name or "retail_postgres", root)
    _, product = pipeline_contracts(pipeline)
    if pipeline_name is None:
        landing = compile_contract(showcase_path(root), root=root, target=target)
        return DataContractAdapter().test(
            product, target, FIXTURE_CHECKS, mart_dataset=f"{landing.dataset}_information_marts"
        )
    return DataContractAdapter().test(product, product.servers[target])
