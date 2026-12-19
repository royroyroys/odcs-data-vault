import os

import pytest

from odcs_control.application.plan_drift import plan_drift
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
