from __future__ import annotations

import typer

from odcs_control.application.run_ingestion import run_ingestion
from odcs_control.cli.common import command_errors, emit, get_state

app = typer.Typer(no_args_is_help=True)


@app.command("run")
@command_errors
def run(
    ctx: typer.Context,
    pipeline: str,
    policy: str = typer.Option("controlled"),
) -> None:
    state = get_state(ctx)
    emit(ctx, run_ingestion(pipeline, policy, state.environment))


@app.command("schema-export")
@command_errors
def schema_export(ctx: typer.Context, pipeline: str) -> None:
    raise RuntimeError(
        "Observed dlt schema export is a Phase 3 capability. Use `drift scan` for the "
        "currently implemented contract-to-source comparison."
    )
