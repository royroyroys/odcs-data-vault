from __future__ import annotations

import typer

from odcs_control.application.inspect_run import read_drift_report
from odcs_control.application.plan_drift import plan_drift
from odcs_control.cli.common import command_errors, emit, get_state

app = typer.Typer(no_args_is_help=True)


@app.command("scan")
@command_errors
def scan(
    ctx: typer.Context,
    pipeline: str,
    policy: str = typer.Option("controlled"),
) -> None:
    state = get_state(ctx)
    plan = plan_drift(pipeline, state.environment, policy)
    emit(
        ctx,
        {
            "run_id": plan.record.run_id,
            "status": plan.record.status,
            "blocked": plan.blocked,
            "report": str(plan.report_path),
            "decisions": [decision.as_dict() for decision in plan.decisions],
        },
    )
    if plan.blocked:
        raise typer.Exit(code=4)
    if plan.review_required:
        raise typer.Exit(code=3)


@app.command("explain")
@command_errors
def explain(ctx: typer.Context, run_id: str) -> None:
    state = get_state(ctx)
    emit(ctx, read_drift_report(run_id, state.environment))
