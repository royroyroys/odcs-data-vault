"""Green/red sandbox demo: load sample payloads, gate on the contract, then transform."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from odcs_control.adapters.datacontract_adapter import CommandResult, DataContractAdapter
from odcs_control.adapters.dataform_adapter import DataformAdapter
from odcs_control.domain.compile import compile_contract
from odcs_control.settings import ContractLocation, find_repo_root

STAGES = ("load", "contract_test", "dataform_run")


class SandboxHalted(RuntimeError):
    """Raised when a sandbox stage fails and later stages must not run."""


def read_payloads(payload_dir: Path) -> dict[str, list[dict[str, Any]]]:
    """Read *.json payloads, one list of rows per landing table."""
    if not payload_dir.is_dir():
        raise ValueError(f"Payload directory not found: {payload_dir}")
    payloads: dict[str, list[dict[str, Any]]] = {}
    for path in sorted(payload_dir.glob("*.json")):
        rows = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            raise ValueError(f"{path} must contain a JSON array of row objects")
        payloads[path.stem] = rows
    if not payloads:
        raise ValueError(f"No *.json payloads found in {payload_dir}")
    return payloads


def _load_append_only(payloads: dict[str, list[dict[str, Any]]], dataset: str) -> list[str]:
    try:
        import dlt
    except ImportError as exc:
        raise RuntimeError(
            "Sandbox loading requires the pipeline extra: uv sync --extra pipeline"
        ) from exc

    pipeline = dlt.pipeline(
        pipeline_name="odcs_sandbox",
        destination="bigquery",
        dataset_name=dataset,
        progress="log",
    )
    loaded: list[str] = []
    for table, rows in payloads.items():
        pipeline.run(rows, table_name=table, write_disposition="append")
        loaded.append(table)
    return loaded


def run_sandbox(payload_dir: str, root: Path | None = None) -> dict[str, Any]:
    """Load payloads, run the contract gate, and only then execute Dataform."""
    root = root or find_repo_root()
    payloads = read_payloads(root / payload_dir)

    showcase = sorted((root / "contracts" / "showcase").glob("*/contract.odcs.yaml"))
    if len(showcase) != 1:
        raise ValueError("The sandbox demo expects exactly one showcase contract")
    contract_path = showcase[0]
    compiled = compile_contract(contract_path)

    unknown = sorted(set(payloads) - {table.name for table in compiled.tables})
    if unknown:
        raise ValueError(f"Payload tables missing from the showcase contract: {', '.join(unknown)}")

    stages: dict[str, Any] = {}
    loaded = _load_append_only(payloads, compiled.dataset)
    stages["load"] = {"dataset": compiled.dataset, "tables": loaded}

    contract = ContractLocation(
        name=compiled.name,
        path=contract_path,
        servers={"bigquery": "bigquery"},
    )
    test_result = DataContractAdapter().test(contract, "bigquery")
    stages["contract_test"] = _stage(test_result)
    if not test_result.succeeded:
        stages["halted"] = "Contract test failed; Dataform was not executed."
        return {"status": "failed", "stages": stages}

    run_result = DataformAdapter(root / "dataform").run()
    stages["dataform_run"] = _stage(run_result)
    if not run_result.succeeded:
        return {"status": "failed", "stages": stages}
    return {"status": "succeeded", "stages": stages}


def _stage(result: CommandResult) -> dict[str, Any]:
    return {
        "command": list(result.command),
        "returncode": result.returncode,
        "output": result.output,
    }
