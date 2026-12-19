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
