from __future__ import annotations

import json
from pathlib import Path

import pytest

from odcs_control.application.compile_contracts import compile_showcase
from odcs_control.domain.compile import (
    TECHNICAL_COLUMNS,
    bigquery_type,
    compile_contract,
    interpolate,
    sanitize_label,
)

SHOWCASE = Path("contracts/showcase/sandbox_retail/contract.odcs.yaml")


def test_interpolate_defaults_and_environment():
    assert interpolate("${GCP_PROJECT}", {}) == "${GCP_PROJECT}"
    assert interpolate("${GCP_PROJECT}", {"GCP_PROJECT": "demo-123"}) == "demo-123"
    assert interpolate("${ENV:-sandbox}", {}) == "sandbox"
    assert interpolate("${ENV:-sandbox}", {"ENV": "dev"}) == "dev"


def test_bigquery_type_mapping():
    assert bigquery_type("integer") == "INT64"
    assert bigquery_type("number") == "NUMERIC"
    assert bigquery_type("timestamp") == "TIMESTAMP"
    assert bigquery_type("boolean") == "BOOL"
    assert bigquery_type("string") == "STRING"
    assert bigquery_type("something-else") == "STRING"


def test_sanitize_label_rules():
    assert sanitize_label("Sandbox Retail!") == "sandbox_retail"
    assert sanitize_label("  Mixed-Case_Value ") == "mixed-case_value"
    assert len(sanitize_label("x" * 100)) == 63


def test_compile_contract_reads_showcase():
    compiled = compile_contract(SHOWCASE, environ={})
    assert compiled.name == "sandbox_retail"
    assert compiled.dataset == "odcs_demo"
    assert compiled.project == "${GCP_PROJECT}"
    assert {table.name for table in compiled.tables} == {"customers", "orders"}

    customers = next(table for table in compiled.tables if table.name == "customers")
    assert customers.business_keys == ("customer_id",)
    assert customers.dv_hub == "hub_customer"
    assert customers.record_source == "sandbox_landing"

    orders = next(table for table in compiled.tables if table.name == "orders")
    assert orders.dv_link == "link_customer_order"
    assert orders.columns[0].mode == "REQUIRED"


def test_technical_columns_appended_not_mutating_source():
    before = SHOWCASE.read_text(encoding="utf-8")
    compiled = compile_contract(SHOWCASE, environ={})
    customers = next(table for table in compiled.tables if table.name == "customers")

    source_names = [column.name for column in customers.columns]
    landing_names = [column.name for column in customers.landing_columns]
    technical = [name for name, _ in TECHNICAL_COLUMNS]

    assert all(name not in source_names for name in technical)
    assert landing_names == source_names + technical
    assert SHOWCASE.read_text(encoding="utf-8") == before


def _showcase_root(tmp_path: Path) -> Path:
    target = tmp_path / "contracts" / "showcase" / "sandbox_retail"
    target.mkdir(parents=True)
    (target / "contract.odcs.yaml").write_bytes(SHOWCASE.read_bytes())
    return tmp_path


def test_compile_showcase_is_deterministic(tmp_path):
    root = _showcase_root(tmp_path)

    first = compile_showcase(root=root, environ={})
    outputs = [
        root / "terraform/examples/quickstart/generated_contracts.auto.tfvars.json",
        root / "dataform/includes/contracts.json",
    ]
    snapshot = [path.read_bytes() for path in outputs]

    second = compile_showcase(root=root, environ={})
    assert [path.read_bytes() for path in outputs] == snapshot
    assert first["written"] and not second["written"]

    assert compile_showcase(root=root, check=True, environ={})["stale"] == []

    # Committed artefacts are flagged stale in check mode...
    outputs[1].write_text("{}", encoding="utf-8")
    assert compile_showcase(root=root, check=True, environ={})["stale"]
    outputs[1].write_bytes(snapshot[1])

    # ...while git-ignored build artefacts are regenerated, never flagged.
    outputs[0].write_text("{}", encoding="utf-8")
    regenerated = compile_showcase(root=root, check=True, environ={})
    assert regenerated["stale"] == []
    assert outputs[0].read_bytes() == snapshot[0]
    outputs[0].unlink()
    fresh_clone = compile_showcase(root=root, check=True, environ={})
    assert fresh_clone["stale"] == []
    assert outputs[0].read_bytes() == snapshot[0]

    tfvars = json.loads(snapshot[0])
    assert tfvars["landing_dataset"] == "odcs_demo"
    customers_schema = tfvars["landing_tables"]["customers"]["schema"]
    assert customers_schema[-1] == {"mode": "NULLABLE", "name": "_op_type", "type": "STRING"}

    contracts = json.loads(snapshot[1])
    orders = next(
        table for table in contracts["contracts"][0]["tables"] if table["name"] == "orders"
    )
    assert orders["businessKeys"] == ["order_id"]
    assert orders["link"] == "link_customer_order"


def test_read_payloads_validation(tmp_path):
    from odcs_control.application.run_sandbox import read_payloads

    with pytest.raises(ValueError, match="not found"):
        read_payloads(tmp_path / "missing")
    with pytest.raises(ValueError, match="No \*.json payloads"):
        read_payloads(tmp_path)

    (tmp_path / "orders.json").write_text('[{"order_id": 1}]', encoding="utf-8")
    (tmp_path / "bad.json").write_text('{"not": "a list"}', encoding="utf-8")
    with pytest.raises(ValueError, match="JSON array"):
        read_payloads(tmp_path)

    (tmp_path / "bad.json").unlink()
    assert read_payloads(tmp_path) == {"orders": [{"order_id": 1}]}
