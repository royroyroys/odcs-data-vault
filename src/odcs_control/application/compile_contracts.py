"""Compile showcase ODCS contracts into OpenTofu tfvars and Dataform metadata."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from odcs_control.domain.compile import CompiledContract, compile_contract
from odcs_control.settings import find_repo_root

SHOWCASE_GLOB = "showcase/*/contract.odcs.yaml"
TFVARS_PATH = "terraform/examples/quickstart/generated_contracts.auto.tfvars.json"
DATAFORM_PATH = "dataform/includes/contracts.json"

# Committed outputs must always be fresh; git-ignored build artefacts are
# regenerated on demand so fresh clones pass `contracts compile --check`.
COMMITTED_PATHS = (DATAFORM_PATH,)


def showcase_path(root: Path) -> Path:
    paths = sorted((root / "contracts").glob(SHOWCASE_GLOB))
    if len(paths) != 1:
        raise ValueError("The quickstart expects exactly one showcase contract")
    return paths[0]


def _contracts_json(contract: CompiledContract) -> dict[str, Any]:
    return {
        "contracts": [
            {
                "dataset": contract.dataset,
                "tables": [
                    {
                        "name": table.name,
                        "businessKeys": list(table.business_keys),
                        "recordSource": table.record_source,
                        "hub": table.dv_hub,
                        "satellite": table.dv_satellite,
                        "link": table.dv_link,
                        "columns": [{"name": column.name} for column in table.columns],
                    }
                    for table in contract.tables
                ],
            }
        ]
    }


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
    contract = compile_contract(showcase_path(root), environ, root)

    outputs = {
        root / TFVARS_PATH: _render(_tfvars_json(contract)),
        root / DATAFORM_PATH: _render(_contracts_json(contract)),
    }

    written: list[str] = []
    stale: list[str] = []
    for path, content in outputs.items():
        relative = str(path.relative_to(root))
        current = path.read_text(encoding="utf-8") if path.exists() else None
        if current == content:
            continue
        if check and relative in COMMITTED_PATHS:
            stale.append(relative)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
            written.append(relative)

    return {
        "contracts": [contract.name],
        "tables": [table.name for table in contract.tables],
        "written": written,
        "stale": stale,
        "check": check,
    }
