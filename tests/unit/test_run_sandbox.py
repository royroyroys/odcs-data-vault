from __future__ import annotations

import json
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest
import yaml

from odcs_control.adapters.datacontract_adapter import CommandResult
from odcs_control.adapters.dataform_adapter import DataformAdapter
from odcs_control.application.preview import load_samples, preview_violations
from odcs_control.application.run_sandbox import (
    configure_dataform,
    read_payloads,
    resolve_project,
    run_sandbox,
    sandbox_actions,
)
from odcs_control.settings import find_repo_root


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


def _dataform_root(tmp_path: Path) -> Path:
    dataform = tmp_path / "dataform"
    dataform.mkdir()
    (dataform / "workflow_settings.yaml").write_text(
        "defaultProject: your-gcp-project\n"
        "defaultLocation: US\n"
        "defaultDataset: raw_vault\n"
        "defaultAssertionDataset: raw_vault\n"
        "dataformCoreVersion: 3.2.1\n",
        encoding="utf-8",
    )
    return tmp_path


def test_configure_dataform_writes_credentials_and_patches_project(tmp_path: Path) -> None:
    root = _dataform_root(tmp_path)

    result = configure_dataform(root, "demo-project", "EU")

    credentials = json.loads((root / "dataform/.df-credentials.json").read_text())
    assert credentials == {"projectId": "demo-project", "location": "EU"}
    settings = yaml.safe_load((root / "dataform/workflow_settings.yaml").read_text())
    assert settings["defaultProject"] == "demo-project"
    assert settings["defaultLocation"] == "EU"
    assert settings["defaultDataset"] == "raw_vault"
    assert result["settings_changed"] is True

    again = configure_dataform(root, "demo-project", "EU")
    assert again["settings_changed"] is False


def test_sandbox_actions_are_fully_qualified(tmp_path: Path) -> None:
    root = _dataform_root(tmp_path)
    (root / "dataform/includes").mkdir()
    (root / "dataform/includes/contracts.json").write_text(
        json.dumps(
            {
                "contracts": [
                    {
                        "dataset": "odcs_demo",
                        "tables": [
                            {
                                "name": "customers",
                                "hub": "hub_customer",
                                "satellite": "sat_customer_details",
                                "link": "",
                            },
                            {
                                "name": "orders",
                                "hub": "hub_order",
                                "satellite": "sat_order_details",
                                "link": "link_customer_order",
                            },
                        ],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    actions = sandbox_actions(root, "demo-project")

    assert len(actions) == 11
    assert "demo-project.odcs_demo_staging.stg_customers" in actions
    assert "demo-project.odcs_demo_raw_vault.link_customer_order" in actions
    assert "demo-project.odcs_demo_raw_vault.hub_order_hk_not_null" in actions
    assert all(action.startswith("demo-project.") for action in actions)
    # Only generated sandbox models are targeted, never the curated retail example.
    assert all("odcs_demo_" in action for action in actions)


def test_dataform_run_scopes_actions(tmp_path: Path) -> None:
    project_dir = tmp_path / "dataform"
    project_dir.mkdir()
    executable = tmp_path / "node_modules" / ".bin" / "dataform"
    executable.parent.mkdir(parents=True)
    executable.touch()
    completed = subprocess.CompletedProcess(("dataform", "run"), 0, "ran", "")

    with (
        patch("odcs_control.adapters.dataform_adapter.shutil.which", return_value=None),
        patch(
            "odcs_control.adapters.dataform_adapter.subprocess.run", return_value=completed
        ) as run,
    ):
        result = DataformAdapter(project_dir).run(["proj.dataset.table"])

    assert result.succeeded
    assert run.call_args.args[0] == (
        str(executable),
        "run",
        "--actions",
        "proj.dataset.table",
    )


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


def test_failed_contract_gate_never_runs_dataform() -> None:
    failed = CommandResult(command=("datacontract", "test"), returncode=4, output="invalid")
    with (
        patch("odcs_control.application.run_sandbox.resolve_project", return_value="demo"),
        patch("odcs_control.application.run_sandbox.configure_dataform", return_value={}),
        patch(
            "odcs_control.application.run_sandbox._load_append_only",
            return_value=["customers", "orders"],
        ),
        patch("odcs_control.application.run_sandbox.DataContractAdapter") as contract_adapter,
        patch("odcs_control.application.run_sandbox.DataformAdapter") as dataform_adapter,
    ):
        contract_adapter.return_value.test.return_value = failed
        result = run_sandbox("sample_data/red", root=find_repo_root())

    assert result["status"] == "failed"
    assert result["stages"]["halted"] == "Contract test failed; Dataform was not executed."
    assert "dataform_run" not in result["stages"]
    dataform_adapter.return_value.run.assert_not_called()
