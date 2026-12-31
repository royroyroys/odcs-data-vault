from pathlib import Path

import pytest

from odcs_control.adapters.datacontract_adapter import CommandResult, DataContractAdapter
from odcs_control.application.check_contracts import export_contracts_html
from odcs_control.domain.contracts import normalise_logical_type, read_contract_tables
from odcs_control.settings import ContractLocation, find_repo_root


def test_source_contract_contains_only_selected_tables() -> None:
    root = find_repo_root()
    tables = read_contract_tables(
        root / "contracts" / "sources" / "retail_postgres" / "contract.odcs.yaml",
        ("customers", "orders"),
    )
    assert set(tables) == {"customers", "orders"}
    assert tables["customers"].business_keys == frozenset({"customer_id"})
    assert tables["orders"].business_keys == frozenset({"order_id"})


def test_postgres_types_map_to_odcs_logical_types() -> None:
    assert normalise_logical_type("int4") == "integer"
    assert normalise_logical_type("numeric") == "number"
    assert normalise_logical_type("timestamptz") == "timestamp"
    assert normalise_logical_type("character varying") == "string"


def test_html_export_assembles_the_visual_catalogue(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "docs").mkdir()
    homepage = "<html><body>Visual contract guide</body></html>"
    (tmp_path / "docs/index.html").write_text(homepage, encoding="utf-8")
    location = ContractLocation(name="example", path=tmp_path / "contract.yaml")
    monkeypatch.setattr(
        "odcs_control.application.check_contracts.contract_locations",
        lambda _root: {"example": location},
    )

    def export(_adapter: DataContractAdapter, _contract: ContractLocation, output: Path):
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text("technical", encoding="utf-8")
        return CommandResult(("datacontract", "export"), 0, "exported")

    monkeypatch.setattr(DataContractAdapter, "export_html", export)
    results = export_contracts_html(tmp_path)

    assert all(result.succeeded for result in results)
    catalogue = tmp_path / ".artifacts/contract-catalog"
    assert (catalogue / "example.html").read_text(encoding="utf-8") == "technical"
    assert (catalogue / "index.html").read_text(encoding="utf-8") == homepage
