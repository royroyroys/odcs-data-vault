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
from odcs_control.application.compile_contracts import showcase_path
from odcs_control.application.run_transformation import run_transformation
from odcs_control.application.verify_alignment import verify_products, verify_raw
from odcs_control.domain.compile import compile_contract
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
    contract_path: Path,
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
        for config in project_dlt_resources(contract_path, root, tuple(payloads))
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

    contract_path = showcase_path(root)
    compiled = compile_contract(contract_path, root=root, target=target)

    unknown = sorted(set(payloads) - {table.name for table in compiled.tables})
    if unknown:
        raise ValueError(f"Payload tables missing from the showcase contract: {', '.join(unknown)}")

    loaded = _load_append_only(payloads, compiled.dataset, contract_path, root, target)
    stages["load"] = {"target": target, "dataset": compiled.dataset, "tables": loaded}

    test_result = verify_raw(None, target, root)
    stages["contract_test"] = _stage(test_result)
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
        return {"status": "failed", "stages": stages}
    return {"status": "succeeded", "stages": stages}


def _stage(result: CommandResult) -> dict[str, Any]:
    return {
        "command": list(result.command),
        "returncode": result.returncode,
        "output": result.output,
    }
