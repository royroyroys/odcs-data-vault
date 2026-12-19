from odcs_control.domain.contracts import normalise_logical_type, read_contract_tables
from odcs_control.settings import find_repo_root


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
