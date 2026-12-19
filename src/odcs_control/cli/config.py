from __future__ import annotations

import typer

from odcs_control.cli.common import command_errors, emit
from odcs_control.settings import find_repo_root, validate_repository

app = typer.Typer(no_args_is_help=True)


@app.command("validate")
@command_errors
def validate(ctx: typer.Context) -> None:
    emit(ctx, validate_repository())


@app.command("show")
@command_errors
def show(ctx: typer.Context) -> None:
    root = find_repo_root()
    emit(ctx, {"root": str(root), **validate_repository(root)})
