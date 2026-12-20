from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
import yaml

from odcs_control.application.compile_contracts import compile_showcase
from odcs_control.application.preview import load_samples, preview_violations
from odcs_control.domain.compile import (
    bigquery_type,
    compile_contract,
    interpolate,
    sanitize_label,
)

SHOWCASE = Path("contracts/sources/shopify/contract.odcs.yaml")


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
    assert compiled.name == "shopify_orders"
    assert compiled.dataset == "odcs_demo"
    assert {table.name for table in compiled.tables} == {"shopify_orders", "shopify_order_lines"}

    orders, lines = compiled.tables
    assert lines.business_keys == ("order_line_id",)
    assert lines.hub_key == "sku"
    assert lines.dv_hub == "hub_product"
    assert orders.record_source == "SHOP"
    assert orders.related_hub == "hub_customer"
    assert orders.dv_link == "lnk_order_customer"
    assert orders.columns[0].mode == "REQUIRED"
    assert orders.columns[0].type == "BIGINT"
    assert compile_contract(SHOWCASE, target="bigquery").tables[1].columns[0].type == "INT64"


def _showcase_root(tmp_path: Path) -> Path:
    shutil.copytree("contracts/sources", tmp_path / "contracts/sources")
    shutil.copytree("config/policies", tmp_path / "config/policies")
    shutil.copy("config/showcase.yaml", tmp_path / "config/showcase.yaml")
    return tmp_path


def test_preview_uses_the_reviewed_threshold_not_the_sample_colour(tmp_path: Path) -> None:
    root = _showcase_root(tmp_path)
    shutil.copytree("sample_data", root / "sample_data")
    path = root / SHOWCASE
    contract = yaml.safe_load(path.read_text(encoding="utf-8"))
    orders = next(obj for obj in contract["schema"] if obj["name"] == "shopify_orders")
    total = next(prop for prop in orders["properties"] if prop["name"] == "gross_order_total_aud")
    total["logicalTypeOptions"]["minimum"] = 90
    path.write_text(yaml.safe_dump(contract), encoding="utf-8")

    compiled, samples = load_samples(root)
    issues = preview_violations(compiled, samples["green"])
    assert [(issue.key, issue.value) for issue in issues] == [
        ("order_id=5004", 88),
        ("order_id=5005", 88),
    ]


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
    tables = tfvars["landing_tables"]
    assert len(tables) == 6
    assert tables["shopify_order_lines"]["labels"]["contract"] == "shopify_orders"
    assert tables["sap_material_cogs"]["labels"]["domain"] == "supply_chain"
    customers_schema = tables["salesforce_customers"]["schema"]
    assert customers_schema[-1]["name"] == "marketing_opt_in"
    assert all(not column["name"].startswith("_") for column in customers_schema)

    source = yaml.safe_load(snapshot[1])["sources"][0]
    assert {t["name"] for t in source["tables"]} == tables.keys()
    header = next(t for t in source["tables"] if t["name"] == "pos_orders")
    assert header["config"]["meta"]["role"] == "commerce_pos"
    assert header["config"]["meta"]["collision_code"] == "POS"
    assert len(outputs) == 29
    models = {model["name"]: model for model in yaml.safe_load(snapshot[-1])["models"]}
    link = models["lnk_order_customer"]
    assert link["columns"][0]["data_tests"] == ["not_null", "unique"]
    assert len(link["columns"]) == 3
    assert (
        "dv_fingerprint(['order_id']"
        in (root / "dbt/models/staging/stg_shopify_orders.sql").read_text()
    )

    # A removed mapping must not leave executable stale SQL behind.
    orphan = root / "dbt/models/raw_vault/hub_old.sql"
    orphan.write_bytes(snapshot[2])
    assert compile_showcase(root, check=True)["stale"] == [str(orphan.relative_to(root))]
    compile_showcase(root)
    assert not orphan.exists()


def test_registry_cannot_override_reviewed_policy_or_identity(tmp_path: Path) -> None:
    root = _showcase_root(tmp_path)
    path = root / "config/showcase.yaml"
    original = path.read_text()
    for before, after in [("strict", "controlled"), ("SAP", "ALT")]:
        path.write_text(original.replace(before, after))
        with pytest.raises(ValueError, match="differs from ODCS"):
            compile_showcase(root)
    assert not (root / "dbt").exists()


def test_replacing_cost_provider_changes_only_the_edge(tmp_path: Path) -> None:
    root = _showcase_root(tmp_path)
    compile_showcase(root)
    models = root / "dbt/models"
    old = models / "raw_vault/sat_product_sap.sql"
    assert old.is_file()
    source = root / "contracts/sources/sap/contract.odcs.yaml"
    replacement = root / "contracts/sources/alternative/contract.odcs.yaml"
    replacement.parent.mkdir()
    registry = root / "config/showcase.yaml"
    for path, dest in [(source, replacement), (registry, registry)]:
        dest.write_text(path.read_text().replace("sap", "alternative").replace("SAP", "ALT"))
    compile_showcase(root)
    assert not old.exists()
    assert "sat_product_alternative" in (models / "staging/int_costs.sql").read_text()
    assert "'ALT'" in (models / "staging/stg_alternative_material_cogs.sql").read_text()
    assert "sap_material_cogs" not in (models / "sources.yml").read_text()
