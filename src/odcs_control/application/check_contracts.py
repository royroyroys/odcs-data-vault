from __future__ import annotations

import shutil
from pathlib import Path

from odcs_control.adapters.datacontract_adapter import CommandResult, DataContractAdapter
from odcs_control.domain.ingestion import ContractSemanticError, parse_odcs_contract
from odcs_control.settings import ContractLocation, contract_locations, find_repo_root

CATALOG_DIR = Path(".artifacts/contract-catalog")


def lint_contracts(
    contract_name: str | None = None, root: Path | None = None
) -> list[CommandResult]:
    root = root or find_repo_root()
    locations = contract_locations(root)
    selected = [locations[contract_name]] if contract_name else list(locations.values())
    adapter = DataContractAdapter()
    return [_lint(contract, adapter, root) for contract in selected]


def _lint(contract: ContractLocation, adapter: DataContractAdapter, root: Path) -> CommandResult:
    """Run datacontract-cli schema lint and strict reserved-namespace semantics together."""
    result = adapter.lint(contract)
    try:
        parse_odcs_contract(contract.path, root)
    except ContractSemanticError as exc:
        output = "\n\n".join(
            part for part in (f"Semantic validation failed:\n{exc}", result.output) if part
        )
        return CommandResult(result.command, result.returncode or 4, output)
    return result


def test_contract(contract_name: str, server: str, checks: str | None = None) -> CommandResult:
    contract = contract_locations()[contract_name]
    return DataContractAdapter().test(contract, server, checks)


def export_contracts_html(root: Path | None = None) -> list[CommandResult]:
    """Export technical pages and assemble the visual catalogue under .artifacts/."""
    root = root or find_repo_root()
    adapter = DataContractAdapter()
    catalog_dir = root / CATALOG_DIR
    results = [
        adapter.export_html(contract, catalog_dir / f"{name}.html")
        for name, contract in contract_locations(root).items()
    ]
    if all(result.succeeded for result in results):
        shutil.copyfile(root / "docs" / "index.html", catalog_dir / "index.html")
    return results


def compare_contract(
    contract_name: str, against: str, breaking: bool = False, root: Path | None = None
) -> CommandResult:
    root = root or find_repo_root()
    contract = contract_locations(root)[contract_name]
    adapter = DataContractAdapter()
    if breaking:
        return adapter.breaking(contract, against, root)
    return adapter.changelog(contract, against, root)
