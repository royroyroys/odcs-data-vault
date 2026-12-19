from __future__ import annotations

import typer

from odcs_control.application.run_transformation import run_transformation
from odcs_control.cli.common import command_errors, emit_result

app = typer.Typer(no_args_is_help=True)


def _execute(ctx: typer.Context, compile_only: bool) -> None:
    result = run_transformation("retail_postgres", compile_only=compile_only)
    emit_result(ctx, result)
    if not result.succeeded:
        raise typer.Exit(code=5)


@app.command("compile")
@command_errors
def compile(ctx: typer.Context) -> None:
    _execute(ctx, compile_only=True)


@app.command("run")
@command_errors
def run(ctx: typer.Context) -> None:
    _execute(ctx, compile_only=False)
