from __future__ import annotations

from pathlib import Path

from odcs_control.adapters.datacontract_adapter import CommandResult, DataContractAdapter
from odcs_control.settings import contract_locations, find_repo_root


def lint_contracts(contract_name: str | None = None) -> list[CommandResult]:
    locations = contract_locations()
    selected = [locations[contract_name]] if contract_name else list(locations.values())
    adapter = DataContractAdapter()
    return [adapter.lint(contract) for contract in selected]


def test_contract(contract_name: str, server: str, checks: str | None = None) -> CommandResult:
    contract = contract_locations()[contract_name]
    return DataContractAdapter().test(contract, server, checks)


def export_contracts_html(root: Path | None = None) -> list[CommandResult]:
    """Export every registered contract to a static HTML catalog under .artifacts/."""
    root = root or find_repo_root()
    adapter = DataContractAdapter()
    catalog_dir = root / ".artifacts" / "contract-catalog"
    return [
        adapter.export_html(contract, catalog_dir / f"{name}.html")
        for name, contract in contract_locations(root).items()
    ]


def compare_contract(
    contract_name: str, against: str, breaking: bool = False, root: Path | None = None
) -> CommandResult:
    root = root or find_repo_root()
    contract = contract_locations(root)[contract_name]
    adapter = DataContractAdapter()
    if breaking:
        return adapter.breaking(contract, against, root)
    return adapter.changelog(contract, against, root)
