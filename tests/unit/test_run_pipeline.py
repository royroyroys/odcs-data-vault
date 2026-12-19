from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from odcs_control.adapters.datacontract_adapter import CommandResult
from odcs_control.application.run_pipeline import PipelineVerificationError, run_pipeline

MODULE = "odcs_control.application.run_pipeline"


def _drift(blocked: bool) -> SimpleNamespace:
    return SimpleNamespace(blocked=blocked, record=SimpleNamespace(run_id="drift-test"))


def test_blocked_drift_stops_before_ingestion(tmp_path: Path) -> None:
    with (
        patch(f"{MODULE}.load_environment", return_value=SimpleNamespace(artifacts_dir=tmp_path)),
        patch(f"{MODULE}.plan_drift", return_value=_drift(blocked=True)),
        patch(f"{MODULE}.run_ingestion") as ingest,
        patch(f"{MODULE}.run_transformation") as transform,
    ):
        with pytest.raises(PipelineVerificationError, match="blocked"):
            run_pipeline("retail_postgres", "strict", "local", tmp_path)

    ingest.assert_not_called()
    transform.assert_not_called()


def test_raw_contract_failure_stops_before_dataform(tmp_path: Path) -> None:
    failed = CommandResult(command=("datacontract", "test"), returncode=4, output="raw failed")
    with (
        patch(f"{MODULE}.load_environment", return_value=SimpleNamespace(artifacts_dir=tmp_path)),
        patch(f"{MODULE}.plan_drift", return_value=_drift(blocked=False)),
        patch(f"{MODULE}.run_ingestion", return_value={"run_id": "ingest-test"}),
        patch(f"{MODULE}.verify_raw", return_value=failed),
        patch(f"{MODULE}.run_transformation") as transform,
        patch(f"{MODULE}.verify_products") as verify_products,
    ):
        with pytest.raises(PipelineVerificationError, match="raw contract verification"):
            run_pipeline("retail_postgres", "controlled", "local", tmp_path)

    transform.assert_not_called()
    verify_products.assert_not_called()
