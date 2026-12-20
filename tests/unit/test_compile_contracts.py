from __future__ import annotations

import json
import shutil
from pathlib import Path

import yaml

from odcs_control.application.compile_contracts import compile_showcase
from odcs_control.application.preview import load_samples, preview_violations
from odcs_control.domain.compile import (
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
    assert {table.name for table in compiled.tables} == {"customers", "orders"}

    customers = next(table for table in compiled.tables if table.name == "customers")
    assert customers.business_keys == ("customer_id",)
    assert customers.dv_hub == "hub_customer"
    assert customers.record_source == "sandbox_landing"

    orders = next(table for table in compiled.tables if table.name == "orders")
    assert orders.dv_link == "link_customer_order"
    assert orders.columns[0].mode == "REQUIRED"
    assert orders.columns[0].type == "BIGINT"
    assert compile_contract(SHOWCASE, target="bigquery").tables[1].columns[0].type == "INT64"


def _showcase_root(tmp_path: Path) -> Path:
    target = tmp_path / "contracts" / "showcase" / "sandbox_retail"
    target.mkdir(parents=True)
    (target / "contract.odcs.yaml").write_bytes(SHOWCASE.read_bytes())
    shutil.copytree("config/policies", tmp_path / "config/policies")
    return tmp_path


def test_preview_uses_the_reviewed_threshold_not_the_sample_colour(tmp_path: Path) -> None:
    root = _showcase_root(tmp_path)
    shutil.copytree("sample_data", root / "sample_data")
    path = root / SHOWCASE
    contract = yaml.safe_load(path.read_text(encoding="utf-8"))
    orders = next(obj for obj in contract["schema"] if obj["name"] == "orders")
    total = next(prop for prop in orders["properties"] if prop["name"] == "order_total")
    total["logicalTypeOptions"]["minimum"] = 50
    path.write_text(yaml.safe_dump(contract), encoding="utf-8")

    compiled, samples = load_samples(root)
    issues = preview_violations(compiled, samples["green"])
    assert [(issue.key, issue.value) for issue in issues] == [("order_id=5002", 45.5)]


def test_compile_showcase_is_deterministic(tmp_path):
    root = _showcase_root(tmp_path)

    first = compile_showcase(root=root, environ={})
    outputs = [
        root / "terraform/examples/quickstart/generated_contracts.auto.tfvars.json",
        root / "dbt/models/sources.yml",
        *sorted((root / "dbt/models").rglob("*.sql")),
        root / "dbt/models/raw_vault/schema.yml",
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
    assert customers_schema[-1]["name"] == "created_at"
    assert all(not column["name"].startswith("_") for column in customers_schema)

    source = yaml.safe_load(snapshot[1])["sources"][0]
    assert source["tables"] == [{"name": "customers"}, {"name": "orders"}]
    assert len(outputs) == 10
    models = {model["name"]: model for model in yaml.safe_load(snapshot[-1])["models"]}
    link = models["link_customer_order"]
    assert link["columns"][0]["data_tests"] == ["not_null", "unique"]
    assert len(link["columns"]) == 3
    assert "dv_fingerprint(['order_id']" in (root / "dbt/models/staging/stg_orders.sql").read_text()

    # A removed mapping must not leave executable stale SQL behind.
    orphan = root / "dbt/models/raw_vault/hub_old.sql"
    orphan.write_bytes(snapshot[2])
    assert compile_showcase(root, check=True)["stale"] == [str(orphan.relative_to(root))]
    compile_showcase(root)
    assert not orphan.exists()
