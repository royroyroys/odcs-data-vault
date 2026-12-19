from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import StrEnum

from odcs_control.domain.drift import DriftItem, DriftKind
from odcs_control.settings import PolicySettings


class DriftAction(StrEnum):
    ALLOW = "allow"
    REVIEW = "review"
    DISCARD = "discard"
    BLOCK = "block"


@dataclass(frozen=True)
class DriftDecision:
    item: DriftItem
    action: DriftAction
    requires_architectural_review: bool

    def as_dict(self) -> dict[str, object]:
        result = asdict(self.item)
        result["kind"] = self.item.kind.value
        result["action"] = self.action.value
        result["requires_architectural_review"] = self.requires_architectural_review
        return result


_POLICY_KEYS = {
    DriftKind.ADDED_TABLE: "added_tables",
    DriftKind.REMOVED_TABLE: "removed_tables",
    DriftKind.ADDED_COLUMN: "added_columns",
    DriftKind.REMOVED_COLUMN: "removed_columns",
    DriftKind.TYPE_CHANGED: "changed_types",
    DriftKind.NULLABILITY_CHANGED: "changed_nullability",
}


def evaluate_drift(items: list[DriftItem], policy: PolicySettings) -> list[DriftDecision]:
    decisions: list[DriftDecision] = []
    for item in items:
        key = _POLICY_KEYS[item.kind]
        default = "block" if item.kind != DriftKind.ADDED_TABLE else "review"
        configured = policy.drift.get(key, default)
        if item.business_key:
            configured = policy.drift.get("business_key_changes", "block")
        try:
            action = DriftAction(configured)
        except ValueError as exc:
            raise ValueError(f"Unknown drift action {configured!r} for {key}") from exc
        decisions.append(
            DriftDecision(
                item=item,
                action=action,
                requires_architectural_review=item.business_key,
            )
        )
    return decisions


def should_block(decisions: list[DriftDecision]) -> bool:
    return any(decision.action == DriftAction.BLOCK for decision in decisions)
