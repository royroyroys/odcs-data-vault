from __future__ import annotations

import json
import shutil
import socket
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch

import pytest

from odcs_control.adapters.datacontract_adapter import CommandResult
from odcs_control.adapters.showcase_sources import mock_api, read_payloads
from odcs_control.application.preview import load_samples, preview_violations
from odcs_control.application.run_sandbox import run_sandbox
from odcs_control.settings import find_repo_root, resolve_project, showcase_settings


def test_preview_rechecks_corrected_values_and_accepts_the_minimum() -> None:
    contract, samples = load_samples()
    batch = samples["red"]
    batch["shopify_orders"][1]["financial_status"] = "paid"
    batch["shopify_order_lines"][0]["discount_amount_aud"] = 0
    assert not preview_violations(contract, batch)

    del batch["salesforce_customers"][0]["email_sha256"]
    batch["shopify_order_lines"][0]["discount_amount_aud"] = False
    assert [v.field for v in preview_violations(contract, batch)] == [
        "discount_amount_aud",
        "email_sha256",
    ]


def test_resolve_project_prefers_gcp_project() -> None:
    assert resolve_project({"GCP_PROJECT": "one", "GCP_PROJECT_ID": "two"}) == "one"
    assert resolve_project({"GCP_PROJECT_ID": "two"}) == "two"


def test_incomplete_export_cannot_reuse_previous_landing_rows(tmp_path: Path) -> None:
    (tmp_path / "shopify_orders.json").write_text('[{"order_id": 1}]')
    with (
        patch("odcs_control.application.run_sandbox._load_append_only") as load,
        pytest.raises(ValueError, match="Missing fixture"),
    ):
        run_sandbox(str(tmp_path), root=find_repo_root())
    load.assert_not_called()


def test_preview_hides_restricted_values_and_enforces_positive_costs() -> None:
    contract, samples = load_samples()
    batch = samples["green"]
    batch["salesforce_customers"][0]["email_sha256"] = "invalid"
    batch["sap_material_cogs"][0]["landed_unit_cogs_aud"] = 0
    issues = preview_violations(contract, batch)
    assert [(issue.field, issue.value) for issue in issues] == [
        ("landed_unit_cogs_aud", 0),
        ("email_sha256", "[restricted]"),
    ]


def test_resolve_project_rejects_missing_or_placeholder() -> None:
    with pytest.raises(ValueError, match="GCP_PROJECT"):
        resolve_project({})
    with pytest.raises(ValueError, match="GCP_PROJECT"):
        resolve_project({"GCP_PROJECT": "your-gcp-project"})


def test_read_payloads_validation(tmp_path: Path) -> None:
    registry = showcase_settings()
    with pytest.raises(ValueError, match="not found"):
        read_payloads(tmp_path / "missing", registry)
    shutil.copytree("sample_data/green", tmp_path, dirs_exist_ok=True)
    (tmp_path / "shopify_orders.json").write_text('{"not": "a list"}', encoding="utf-8")
    with pytest.raises(ValueError, match="JSON array"):
        read_payloads(tmp_path, registry)


@pytest.mark.parametrize(
    ("file", "bad", "error"),
    [
        ("salesforce_customers.ndjson", "{}\n[1]", ":2: expected a JSON object"),
        ("salesforce_customers.ndjson", "{}\n{", ":2: invalid NDJSON"),
        ("sap_material_cogs.csv", "sku,sku\n1,2", "duplicate CSV headers"),
        ("sap_material_cogs.csv", "sku,cost\n1", "inconsistent CSV width"),
        ("sap_material_cogs.csv", 'sku,cost\n1,"unterminated', "invalid CSV"),
        ("unexpected.csv", "x\n1", "Unregistered fixture"),
    ],
)
def test_invalid_drop(tmp_path: Path, file: str, bad: str, error: str) -> None:
    shutil.copytree("sample_data/green", tmp_path, dirs_exist_ok=True)
    (tmp_path / file).write_text(bad)
    with pytest.raises(ValueError, match=error):
        read_payloads(tmp_path, showcase_settings())


def test_local_pagination_and_cleanup() -> None:
    route = "/api/v1/orders"
    with mock_api({route: [{"id": 1}, {"id": 2}]}, 1) as port:
        connection = HTTPConnection("127.0.0.1", port, timeout=3)
        for page in (1, 2):
            connection.request("GET", f"{route}?page={page}")
            assert json.loads(connection.getresponse().read()) == {
                "items": [{"id": page}],
                "next_page": 2 if page == 1 else None,
            }
        connection.request("GET", f"{route}?page=0")
        assert connection.getresponse().status == 400
        connection.close()
    with pytest.raises(OSError):
        socket.create_connection(("127.0.0.1", port), timeout=1)


def test_postgres_is_opt_in_and_never_silently_falls_back(monkeypatch) -> None:
    registry = showcase_settings()
    monkeypatch.delenv("RETAIL_POSTGRES_URL", raising=False)
    fixture = Path("sample_data/green")
    payloads = read_payloads(fixture, registry)
    assert len(payloads["shopify_order_lines"]) == 5
    assert payloads["sap_material_cogs"][0]["matnr"] == "000000000000104829"
    with pytest.raises(ValueError, match="RETAIL_POSTGRES_URL"):
        read_payloads(fixture, registry, postgres=True)
    monkeypatch.setenv("RETAIL_POSTGRES_URL", "postgresql://example.invalid/retail")
    with pytest.raises(ValueError, match="loopback"):
        read_payloads(fixture, registry, postgres=True)
    monkeypatch.setenv("RETAIL_POSTGRES_URL", "host=/tmp,example.invalid dbname=retail")
    with pytest.raises(ValueError, match="loopback"):
        read_payloads(fixture, registry, postgres=True)


def test_failed_contract_gate_never_runs_dbt() -> None:
    failed = CommandResult(command=("datacontract", "test"), returncode=4, output="invalid")
    with (
        patch(
            "odcs_control.application.run_sandbox._load_append_only",
            return_value=["shopify_orders", "shopify_order_lines"],
        ),
        patch("odcs_control.application.run_sandbox.verify_raw", return_value=failed),
        patch("odcs_control.application.run_sandbox.run_transformation") as transform,
    ):
        result = run_sandbox("sample_data/red", root=find_repo_root())

    assert result["status"] == "failed"
    assert result["stages"]["halted"] == "Contract test failed; dbt was not executed."
    assert "dbt_build" not in result["stages"]
    transform.assert_not_called()
