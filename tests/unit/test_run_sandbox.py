from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from odcs_control.adapters.datacontract_adapter import CommandResult
from odcs_control.application.preview import load_samples, preview_violations
from odcs_control.application.run_sandbox import (
    read_payloads,
    run_sandbox,
)
from odcs_control.settings import find_repo_root, resolve_project


def test_preview_rechecks_corrected_values_and_accepts_the_minimum() -> None:
    contract, samples = load_samples()
    batch = samples["red"]
    batch["orders"][0]["order_status"] = "processing"
    batch["orders"][1]["order_total"] = 0
    assert not preview_violations(contract, batch)

    del batch["customers"][0]["email"]
    batch["orders"][1]["order_total"] = False
    assert [v.field for v in preview_violations(contract, batch)] == ["email", "order_total"]


def test_resolve_project_prefers_gcp_project() -> None:
    assert resolve_project({"GCP_PROJECT": "one", "GCP_PROJECT_ID": "two"}) == "one"
    assert resolve_project({"GCP_PROJECT_ID": "two"}) == "two"


def test_resolve_project_rejects_missing_or_placeholder() -> None:
    with pytest.raises(ValueError, match="GCP_PROJECT"):
        resolve_project({})
    with pytest.raises(ValueError, match="GCP_PROJECT"):
        resolve_project({"GCP_PROJECT": "your-gcp-project"})


def test_read_payloads_validation(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="not found"):
        read_payloads(tmp_path / "missing")
    with pytest.raises(ValueError, match=r"No \*\.json payloads"):
        read_payloads(tmp_path)

    (tmp_path / "orders.json").write_text('[{"order_id": 1}]', encoding="utf-8")
    (tmp_path / "bad.json").write_text('{"not": "a list"}', encoding="utf-8")
    with pytest.raises(ValueError, match="JSON array"):
        read_payloads(tmp_path)

    (tmp_path / "bad.json").unlink()
    assert read_payloads(tmp_path) == {"orders": [{"order_id": 1}]}


def test_failed_contract_gate_never_runs_dbt() -> None:
    failed = CommandResult(command=("datacontract", "test"), returncode=4, output="invalid")
    with (
        patch(
            "odcs_control.application.run_sandbox._load_append_only",
            return_value=["customers", "orders"],
        ),
        patch("odcs_control.application.run_sandbox.verify_raw", return_value=failed),
        patch("odcs_control.application.run_sandbox.run_transformation") as transform,
    ):
        result = run_sandbox("sample_data/red", root=find_repo_root())

    assert result["status"] == "failed"
    assert result["stages"]["halted"] == "Contract test failed; dbt was not executed."
    assert "dbt_build" not in result["stages"]
    transform.assert_not_called()
