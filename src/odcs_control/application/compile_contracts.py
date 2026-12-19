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


def _contracts_json(contracts: list[CompiledContract]) -> dict[str, Any]:
    return {
        "contracts": [
            {
                "name": contract.name,
                "domain": contract.domain,
                "dataset": contract.dataset,
                "location": contract.location,
                "environment": contract.environment,
                "labels": contract.labels,
                "tables": [
                    {
                        "name": table.name,
                        "description": table.description,
                        "businessKeys": list(table.business_keys),
                        "recordSource": table.record_source,
                        "hub": table.dv_hub,
                        "satellite": table.dv_satellite,
                        "link": table.dv_link,
                        "columns": [
                            {"name": column.name, "type": column.type} for column in table.columns
                        ],
                        "technicalColumns": [
                            {"name": column.name, "type": column.type}
                            for column in table.landing_columns[len(table.columns) :]
                        ],
                    }
                    for table in contract.tables
                ],
            }
            for contract in contracts
        ]
    }


def _tfvars_json(contracts: list[CompiledContract]) -> dict[str, Any]:
    if len(contracts) != 1:
        raise ValueError("The quickstart expects exactly one showcase contract")
    contract = contracts[0]
    return {
        "landing_dataset": contract.dataset,
        "landing_tables": {
            table.name: {
                "description": table.description,
                "schema": [column.as_tfvars() for column in table.landing_columns],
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
    contracts_dir = root / "contracts"
    paths = sorted(contracts_dir.glob(SHOWCASE_GLOB))
    if not paths:
        raise ValueError(f"No showcase contracts found under {contracts_dir / 'showcase'}")
    contracts = [compile_contract(path, environ) for path in paths]

    outputs = {
        root / TFVARS_PATH: _render(_tfvars_json(contracts)),
        root / DATAFORM_PATH: _render(_contracts_json(contracts)),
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
        "contracts": [contract.name for contract in contracts],
        "tables": [table.name for contract in contracts for table in contract.tables],
        "written": written,
        "stale": stale,
        "check": check,
    }
