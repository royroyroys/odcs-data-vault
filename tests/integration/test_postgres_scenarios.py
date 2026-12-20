import os
from decimal import Decimal
from pathlib import Path

import pytest

from odcs_control.application.plan_drift import plan_drift
from odcs_control.application.run_pipeline import run_pipeline
from odcs_control.application.run_scenario import reset_scenarios, run_scenario
from odcs_control.settings import ConfigurationError

pytestmark = pytest.mark.integration

pytest.importorskip("psycopg")

if not os.environ.get("RETAIL_POSTGRES_URL"):
    pytest.skip("RETAIL_POSTGRES_URL is required", allow_module_level=True)


@pytest.fixture(scope="module", autouse=True)
def reset_source() -> None:
    reset_scenarios("local")


def test_aligned_source_has_no_drift() -> None:
    plan = plan_drift("retail_postgres", "local", "controlled")
    assert plan.decisions == []
    assert plan.blocked is False


def test_checkout_loads_reviewed_decimal_and_builds_curated_mart(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import duckdb

    path = tmp_path / "checkout.duckdb"
    monkeypatch.setenv("DUCKDB_PATH", str(path))
    result = run_pipeline("retail_postgres")
    assert result["status"] == "succeeded"
    with duckdb.connect(str(path), read_only=True) as db:
        row = db.execute(
            "select count(*), sum(order_total) from information_marts.customer_orders"
        ).fetchone()
        assert row == (5, Decimal("508.24"))


@pytest.mark.parametrize(
    ("scenario", "policy"),
    [
        ("additive-attribute", "controlled"),
        ("additive-attribute", "strict"),
        ("additive-attribute", "availability"),
        ("removed-attribute", "controlled"),
        ("incompatible-type", "controlled"),
        ("business-key-change", "controlled"),
    ],
)
def test_scenario_meets_policy_expectation(scenario: str, policy: str) -> None:
    result = run_scenario(scenario, policy, "local")
    assert result["passed"] is True, result
    assert plan_drift("retail_postgres", "local", "controlled").decisions == []


def test_scenario_reverts_after_policy_error() -> None:
    with pytest.raises(ConfigurationError, match="unknown-policy"):
        run_scenario("additive-attribute", "unknown-policy", "local")
    assert plan_drift("retail_postgres", "local", "controlled").decisions == []
