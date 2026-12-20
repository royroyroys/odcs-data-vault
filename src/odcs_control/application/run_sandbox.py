"""Green/red sandbox demo: configure, load, gate on the contract, then transform."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from odcs_control.adapters.datacontract_adapter import CommandResult
from odcs_control.adapters.dlt_adapter import (
    apply_resource_config,
    load,
    schema_from_resource_configs,
)
from odcs_control.application.compile_contracts import showcase_contracts, showcase_paths
from odcs_control.application.run_transformation import run_transformation
from odcs_control.application.verify_alignment import verify_products, verify_raw
from odcs_control.domain.ingestion import project_dlt_resources
from odcs_control.settings import find_repo_root

type Payloads = dict[str, list[dict[str, Any]]]


def read_payloads(payload_dir: Path) -> Payloads:
    """Read *.json payloads, one list of rows per landing table."""
    if not payload_dir.is_dir():
        raise ValueError(f"Payload directory not found: {payload_dir}")
    payloads: Payloads = {}
    for path in sorted(payload_dir.glob("*.json")):
        rows = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            raise ValueError(f"{path} must contain a JSON array of row objects")
        payloads[path.stem] = rows
    if not payloads:
        raise ValueError(f"No *.json payloads found in {payload_dir}")
    return payloads


def _load_append_only(
    payloads: Payloads,
    dataset: str,
    root: Path,
    target: str,
) -> list[str]:
    try:
        import dlt
    except ImportError as exc:
        raise RuntimeError(
            "Sandbox loading requires the pipeline extra: uv sync --extra pipeline"
        ) from exc

    configs = {
        config.name: config
        for path in showcase_paths(root)
        for config in project_dlt_resources(path, root)
    }
    schema = schema_from_resource_configs("odcs_sandbox", tuple(configs.values()))
    resources = []
    for table, rows in payloads.items():
        config = configs[table]
        resource = dlt.resource(rows, name=config.name)
        apply_resource_config(resource, config)
        resources.append(resource)
    load(root, target, dataset, "odcs_sandbox", resources, schema)
    return list(payloads)


def run_sandbox(
    payload_dir: str, root: Path | None = None, target: str = "duckdb"
) -> dict[str, Any]:
    """Load dated fixtures, gate landing, build the vault and check the mart."""
    root = root or find_repo_root()
    stages: dict[str, Any] = {}
    payloads = read_payloads(root / payload_dir)

    contracts = showcase_contracts(root, target)
    tables = {table.name for contract in contracts for table in contract.tables}
    if tables != payloads.keys() or not all(payloads.values()):
        raise ValueError(f"Expected non-empty payloads for exactly: {', '.join(sorted(tables))}")
    dataset = contracts[0].dataset
    loaded = _load_append_only(payloads, dataset, root, target)
    stages["load"] = {"target": target, "dataset": dataset, "tables": loaded}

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
