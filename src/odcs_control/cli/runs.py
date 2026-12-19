from __future__ import annotations

import typer

from odcs_control.application.inspect_run import list_runs, show_run
from odcs_control.cli.common import command_errors, emit, get_state

app = typer.Typer(no_args_is_help=True)


@app.command("list")
@command_errors
def list_command(ctx: typer.Context) -> None:
    emit(ctx, {"runs": list_runs(get_state(ctx).environment)})


@app.command("show")
@command_errors
def show(ctx: typer.Context, run_id: str) -> None:
    emit(ctx, show_run(run_id, get_state(ctx).environment))
