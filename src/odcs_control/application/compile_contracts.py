"""Compile reviewed ODCS contracts into dbt models and OpenTofu tfvars."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from odcs_control.domain.compile import CompiledContract, compile_contract
from odcs_control.domain.dbt import GENERATED, dbt_models
from odcs_control.settings import find_repo_root, load_pipeline, pipeline_names

SHOWCASE_GLOB = "showcase/*/contract.odcs.yaml"
TFVARS_PATH = "terraform/examples/quickstart/generated_contracts.auto.tfvars.json"


def showcase_path(root: Path) -> Path:
    paths = sorted((root / "contracts").glob(SHOWCASE_GLOB))
    if len(paths) != 1:
        raise ValueError("The quickstart expects exactly one showcase contract")
    return paths[0]


def _tfvars_json(contract: CompiledContract) -> dict[str, Any]:
    return {
        "landing_dataset": contract.dataset,
        "landing_tables": {
            table.name: {
                "description": table.description,
                "schema": [column.as_tfvars() for column in table.columns],
                "labels": contract.labels,
            }
            for table in contract.tables
        },
    }


def _render(payload: dict[str, Any]) -> str:
    return json.dumps(payload, indent=2, sort_keys=True) + "\n"


def compile_showcase(
    root: Path | None = None,
    check: bool = False,
    environ: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Compile showcase contracts into both outputs, or verify freshness with check."""
    root = root or find_repo_root()
    contract = compile_contract(showcase_path(root), environ, root, target="bigquery")

    curated = contract
    if pipelines := pipeline_names(root):
        (pipeline_name,) = pipelines
        path = load_pipeline(pipeline_name, root).contract.path
        curated = compile_contract(path, environ, root, target="bigquery")
    models = root / "dbt/models"
    outputs = {models / path: sql for path, sql in dbt_models(contract, curated).items()}
    outputs[root / TFVARS_PATH] = _render(_tfvars_json(contract))

    written: list[str] = []
    stale: list[str] = []
    for path, content in outputs.items():
        relative = str(path.relative_to(root))
        current = path.read_text(encoding="utf-8") if path.exists() else None
        if current == content:
            continue
        if check and relative != TFVARS_PATH:
            stale.append(relative)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
            written.append(relative)

    for path in sorted(models.rglob("*.sql")):
        if path not in outputs and path.read_text(encoding="utf-8").startswith(f"-- {GENERATED}\n"):
            if check:
                stale.append(str(path.relative_to(root)))
            else:
                path.unlink()
                written.append(str(path.relative_to(root)))

    return {
        "contracts": [contract.name],
        "tables": [table.name for table in contract.tables],
        "written": written,
        "stale": stale,
        "check": check,
    }
