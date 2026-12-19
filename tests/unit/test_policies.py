import pytest

from odcs_control.domain.drift import DriftItem, DriftKind
from odcs_control.domain.policies import DriftAction, evaluate_drift, should_block
from odcs_control.settings import load_policy


def additive_column() -> DriftItem:
    return DriftItem("customers", DriftKind.ADDED_COLUMN, "loyalty_tier", None, "string")


@pytest.mark.parametrize(
    ("policy_name", "expected"),
    [
        ("controlled", DriftAction.REVIEW),
        ("strict", DriftAction.BLOCK),
        ("availability", DriftAction.DISCARD),
    ],
)
def test_policy_maps_additive_drift(policy_name: str, expected: DriftAction) -> None:
    decisions = evaluate_drift([additive_column()], load_policy(policy_name))
    assert decisions[0].action == expected
    assert should_block(decisions) is (expected == DriftAction.BLOCK)


def test_business_key_change_always_requires_architectural_review() -> None:
    item = DriftItem(
        "customers", DriftKind.REMOVED_COLUMN, "customer_id", "integer", None, business_key=True
    )
    decision = evaluate_drift([item], load_policy("controlled"))[0]
    assert decision.action == DriftAction.BLOCK
    assert decision.requires_architectural_review is True
