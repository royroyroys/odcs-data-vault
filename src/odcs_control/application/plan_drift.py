from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from odcs_control.adapters.postgres_adapter import observe_selected_schema
from odcs_control.artifacts.local import LocalArtifactStore
from odcs_control.domain.contracts import read_contract_tables
from odcs_control.domain.drift import classify_drift
from odcs_control.domain.policies import DriftDecision, evaluate_drift, should_block
from odcs_control.domain.runs import RunRecord, RunStatus
from odcs_control.settings import (
    find_repo_root,
    load_environment,
    load_pipeline,
    load_policy,
)


@dataclass(frozen=True)
class DriftPlan:
    record: RunRecord
    decisions: list[DriftDecision]
    report_path: Path

    @property
    def blocked(self) -> bool:
        return should_block(self.decisions)

    @property
    def review_required(self) -> bool:
        return bool(self.decisions) and not self.blocked


def plan_drift(
    pipeline_name: str,
    environment_name: str = "local",
    policy_name: str = "controlled",
    root: Path | None = None,
) -> DriftPlan:
    root = root or find_repo_root()
    environment = load_environment(environment_name, root)
    pipeline = load_pipeline(pipeline_name, root)
    policy = load_policy(policy_name, root)
    contracted = read_contract_tables(pipeline.contract.path, pipeline.source.tables)
    observed = observe_selected_schema(pipeline)
    decisions = evaluate_drift(classify_drift(contracted, observed), policy)

    store = LocalArtifactStore(environment.artifacts_dir)
    record = store.start_run("drift", environment_name, pipeline_name, policy_name)
    blocked = should_block(decisions)
    status = (
        RunStatus.FAILED
        if blocked
        else (RunStatus.REVIEW_REQUIRED if decisions else RunStatus.SUCCEEDED)
    )
    message = (
        f"Detected {len(decisions)} drift item(s); policy {policy_name} blocks this run."
        if blocked
        else f"Detected {len(decisions)} drift item(s)."
    )
    record = record.finish(status, message)
    report = {
        "run_id": record.run_id,
        "pipeline": pipeline_name,
        "policy": policy_name,
        "contract": str(pipeline.contract.path.relative_to(root)),
        "selected_tables": list(pipeline.source.tables),
        "blocked": blocked,
        "decisions": [decision.as_dict() for decision in decisions],
    }
    report_path = store.write_json(record.run_id, "drift.json", report)
    store.write_text(record.run_id, "drift.md", _markdown_report(report))
    store.write_text(record.run_id, "summary.md", _markdown_report(report))
    store.finish_run(record)
    return DriftPlan(record=record, decisions=decisions, report_path=report_path)


def _markdown_report(report: Mapping[str, object]) -> str:
    decisions = report["decisions"]
    assert isinstance(decisions, list)
    lines = [
        f"# Drift report: {report['pipeline']}",
        "",
        f"Run ID: `{report['run_id']}`",
        f"Policy: `{report['policy']}`",
        f"Blocked: `{str(report['blocked']).lower()}`",
        "",
    ]
    if not decisions:
        lines.append("No schema drift detected across the selected contracted tables.")
        return "\n".join(lines) + "\n"
    lines.extend(
        [
            "| Table | Column | Change | Expected | Observed | Action | Review |",
            "| --- | --- | --- | --- | --- | --- | --- |",
        ]
    )
    template = "| {table} | {column} | {kind} | {expected} | {observed} | {action} | {review} |"
    for item in decisions:
        lines.append(
            template.format(
                table=item["table"],
                column=item["column"] or "",
                kind=item["kind"],
                expected=item["expected"] if item["expected"] is not None else "",
                observed=item["observed"] if item["observed"] is not None else "",
                action=item["action"],
                review="yes" if item["requires_architectural_review"] else "no",
            )
        )
    return "\n".join(lines) + "\n"
