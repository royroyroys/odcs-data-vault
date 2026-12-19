import os

import pytest

from odcs_control.application.run_pipeline import run_pipeline

pytestmark = pytest.mark.gcp

pytestmark = pytest.mark.skipif(
    os.environ.get("ODCS_RUN_GCP_E2E") != "true",
    reason="Set ODCS_RUN_GCP_E2E=true after configuring the GCP environment",
)


def test_real_gcp_pipeline() -> None:
    result = run_pipeline("retail_postgres", "controlled", "dev")
    assert result["status"] == "succeeded"
