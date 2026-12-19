from __future__ import annotations

from collections.abc import Sequence

import typer

from odcs_control.adapters.datacontract_adapter import CommandResult
from odcs_control.application.check_contracts import (
    compare_contract,
    lint_contracts,
    test_contract,
)
from odcs_control.cli.common import command_errors, emit_result

app = typer.Typer(no_args_is_help=True)


def _finish(ctx: typer.Context, results: Sequence[CommandResult]) -> None:
    failed = False
    for result in results:
        emit_result(ctx, result)
        failed = failed or not result.succeeded
    if failed:
        raise typer.Exit(code=4)


@app.command("lint")
@command_errors
def lint(ctx: typer.Context, contract: str | None = typer.Option(None)) -> None:
    _finish(ctx, lint_contracts(contract))


@app.command("test")
@command_errors
def test(
    ctx: typer.Context,
    contract: str = typer.Option(...),
    server: str = typer.Option(...),
) -> None:
    _finish(ctx, [test_contract(contract, server)])


@app.command("changelog")
@command_errors
def changelog(
    ctx: typer.Context,
    contract: str = typer.Option(...),
    against: str = typer.Option(...),
) -> None:
    _finish(ctx, [compare_contract(contract, against, breaking=False)])


@app.command("breaking")
@command_errors
def breaking(
    ctx: typer.Context,
    contract: str = typer.Option(...),
    against: str = typer.Option(...),
) -> None:
    _finish(ctx, [compare_contract(contract, against, breaking=True)])
