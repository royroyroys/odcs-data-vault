"""Green/red sandbox demo: configure, load, gate on the contract, then transform."""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import yaml

from odcs_control.adapters.datacontract_adapter import CommandResult, DataContractAdapter
from odcs_control.adapters.dataform_adapter import DataformAdapter
from odcs_control.adapters.dlt_adapter import apply_resource_config, schema_from_resource_configs
from odcs_control.domain.compile import compile_contract
from odcs_control.domain.ingestion import project_dlt_resources
from odcs_control.settings import ContractLocation, find_repo_root

CREDENTIALS_PATH = "dataform/.df-credentials.json"
WORKFLOW_SETTINGS_PATH = "dataform/workflow_settings.yaml"
CONTRACTS_JSON_PATH = "dataform/includes/contracts.json"


def resolve_project(environ: Mapping[str, str] | None = None) -> str:
    """Resolve the sandbox GCP project from the environment."""
    env = os.environ if environ is None else environ
    project = env.get("GCP_PROJECT") or env.get("GCP_PROJECT_ID")
    if not project or project == "your-gcp-project":
        raise ValueError(
            "Set GCP_PROJECT (or GCP_PROJECT_ID) to your sandbox project before running "
            "the demo, for example: export GCP_PROJECT=my-sandbox-project"
        )
    return project


def configure_dataform(root: Path, project: str, location: str = "US") -> dict[str, Any]:
    """Point the local Dataform checkout at the sandbox project.

    Writes the gitignored .df-credentials.json (ADC-based) and rewrites
    workflow_settings.yaml defaultProject. Restore the placeholder afterwards
    with `git checkout -- dataform/workflow_settings.yaml` if desired.
    """
    credentials = root / CREDENTIALS_PATH
    credentials.write_text(
        json.dumps({"projectId": project, "location": location}, indent=2) + "\n",
        encoding="utf-8",
    )

    settings_path = root / WORKFLOW_SETTINGS_PATH
    settings = yaml.safe_load(settings_path.read_text(encoding="utf-8"))
    changed = (
        settings.get("defaultProject") != project or settings.get("defaultLocation") != location
    )
    settings["defaultProject"] = project
    settings["defaultLocation"] = location
    settings_path.write_text(yaml.safe_dump(settings, sort_keys=False), encoding="utf-8")

    return {
        "credentials": str(credentials.relative_to(root)),
        "workflow_settings": str(settings_path.relative_to(root)),
        "project": project,
        "location": location,
        "settings_changed": bool(changed),
    }


def sandbox_actions(root: Path, project: str) -> list[str]:
    """Fully qualified generated actions, so curated models never run in the sandbox."""
    data = json.loads((root / CONTRACTS_JSON_PATH).read_text(encoding="utf-8"))
    actions: list[str] = []
    for contract in data["contracts"]:
        staging = f"{contract['dataset']}_staging"
        vault = f"{contract['dataset']}_raw_vault"
        for table in contract["tables"]:
            actions.append(f"{project}.{staging}.stg_{table['name']}")
            actions.append(f"{project}.{vault}.{table['hub']}")
            actions.append(f"{project}.{vault}.{table['satellite']}")
            if table.get("link"):
                actions.append(f"{project}.{vault}.{table['link']}")
            actions.append(f"{project}.{vault}.{table['hub']}_unique")
            actions.append(f"{project}.{vault}.{table['hub']}_hk_not_null")
    return actions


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


def _load_append_only(
    payloads: dict[str, list[dict[str, Any]]],
    dataset: str,
    contract_path: Path,
    root: Path,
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
    pipeline = dlt.pipeline(
        pipeline_name="odcs_sandbox",
        destination="bigquery",
        dataset_name=dataset,
        progress="log",
    )
    loaded: list[str] = []
    for table, rows in payloads.items():
        config = configs[table]
        resource = dlt.resource(rows, name=config.name)
        apply_resource_config(resource, config)
        pipeline.run(resource, schema=schema)
        loaded.append(table)
    return loaded


def run_sandbox(payload_dir: str, root: Path | None = None) -> dict[str, Any]:
    """Configure, load payloads, run the contract gate, and only then transform."""
    root = root or find_repo_root()
    project = resolve_project()
    location = os.environ.get("GCP_LOCATION", "US")

    stages: dict[str, Any] = {}
    stages["configure"] = configure_dataform(root, project, location)

    payloads = read_payloads(root / payload_dir)

    showcase = sorted((root / "contracts" / "showcase").glob("*/contract.odcs.yaml"))
    if len(showcase) != 1:
        raise ValueError("The sandbox demo expects exactly one showcase contract")
    contract_path = showcase[0]
    compiled = compile_contract(contract_path, root=root)

    unknown = sorted(set(payloads) - {table.name for table in compiled.tables})
    if unknown:
        raise ValueError(f"Payload tables missing from the showcase contract: {', '.join(unknown)}")

    loaded = _load_append_only(payloads, compiled.dataset, contract_path, root)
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

    actions = sandbox_actions(root, project)
    run_result = DataformAdapter(root / "dataform").run(actions)
    stages["dataform_run"] = _stage(run_result)
    stages["dataform_actions"] = actions
    if not run_result.succeeded:
        return {"status": "failed", "stages": stages}
    return {"status": "succeeded", "stages": stages}


def _stage(result: CommandResult) -> dict[str, Any]:
    return {
        "command": list(result.command),
        "returncode": result.returncode,
        "output": result.output,
    }
