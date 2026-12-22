"""Green/red sandbox demo: configure, load, gate on the contract, then transform."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from odcs_control.adapters.datacontract_adapter import CommandResult
from odcs_control.adapters.dlt_adapter import (
    apply_resource_config,
    load,
    schema_from_resource_configs,
)
from odcs_control.adapters.showcase_sources import Payloads, read_payloads
from odcs_control.application.compile_contracts import showcase_contracts
from odcs_control.application.run_transformation import run_transformation
from odcs_control.application.verify_alignment import verify_products, verify_raw
from odcs_control.domain.ingestion import project_dlt_resources
from odcs_control.settings import ShowcaseSettings, find_repo_root, showcase_settings


def _load_append_only(
    payloads: Payloads,
    dataset: str,
    root: Path,
    target: str,
    registry: ShowcaseSettings,
    *,
    database: Path | None = None,
    pipelines_dir: Path | None = None,
    pipeline_name: str = "odcs_sandbox",
    policy_overrides: dict[str, str] | None = None,
) -> list[str]:
    try:
        import dlt
    except ImportError as exc:
        raise RuntimeError(
            "Sandbox loading requires the pipeline extra: uv sync --extra pipeline"
        ) from exc

    configs = {}
    for source in registry.sources.values():
        tables = tuple(source.feeds.values())
        override = None
        if policy_overrides:
            selected = {policy_overrides[table] for table in tables if table in policy_overrides}
            if len(selected) > 1:
                raise ValueError(f"{source.platform}: landing tables must share one drift policy")
            override = next(iter(selected), None)
        for config in project_dlt_resources(
            source.contract, root, tables, policy_override=override
        ):
            configs[config.name] = config
    schema = schema_from_resource_configs(pipeline_name, tuple(configs.values()))
    resources = []
    for table, rows in payloads.items():
        config = configs[table]
        resource = dlt.resource(rows, name=config.name)
        apply_resource_config(resource, config)
        resources.append(resource)
    load(
        root,
        target,
        dataset,
        pipeline_name,
        resources,
        schema,
        database=database,
        pipelines_dir=pipelines_dir,
    )
    return list(payloads)


def run_sandbox(
    payload_dir: str, root: Path | None = None, target: str = "duckdb", *, postgres: bool = False
) -> dict[str, Any]:
    """Load dated fixtures, gate landing, build the vault and check the mart."""
    root = root or find_repo_root()
    stages: dict[str, Any] = {}
    registry = showcase_settings(root)
    contracts = showcase_contracts(root, registry, target)
    payloads = read_payloads(root / payload_dir, registry, postgres=postgres)
    dataset = contracts[0].dataset
    loaded = _load_append_only(payloads, dataset, root, target, registry)
    transports = {
        role: "json_fallback"
        if not postgres and source.transport.pattern == "postgres_sql"
        else source.transport.pattern
        for role, source in registry.sources.items()
    }
    stages["load"] = {
        "target": target,
        "dataset": dataset,
        "tables": loaded,
        "transports": transports,
    }

    test_result = verify_raw(None, target, root)
    stages["contract_test"] = _stage(test_result)
    stages["contract_test"]["contracts"] = [contract.name for contract in contracts]
    if not test_result.succeeded:
        stages["halted"] = "Contract test failed; dbt was not executed."
        return {"status": "failed", "stages": stages}

    run_result = run_transformation(target=target, root=root)
    stages["dbt_build"] = _stage(run_result)
    if not run_result.succeeded:
        return {"status": "failed", "stages": stages}
    verify = verify_products(None, target, root)
    stages["product_contract"] = _stage(verify)
    if not verify.succeeded:
        stages["halted"] = "Product contract failed; mart QUARANTINED (untrusted). Do not publish."
        return {"status": "failed", "stages": stages}
    return {"status": "succeeded", "stages": stages}


def _stage(result: CommandResult) -> dict[str, Any]:
    return {
        "command": list(result.command),
        "returncode": result.returncode,
        "output": result.output,
    }
