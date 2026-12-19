from __future__ import annotations

from collections.abc import Sequence

import typer

from odcs_control.adapters.datacontract_adapter import CommandResult
from odcs_control.application.verify_alignment import verify_products, verify_raw, verify_source
from odcs_control.cli.common import command_errors, emit_result

app = typer.Typer(no_args_is_help=True)


def _run(ctx: typer.Context, results: Sequence[CommandResult]) -> None:
    failed = False
    for result in results:
        emit_result(ctx, result)
        failed = failed or not result.succeeded
    if failed:
        raise typer.Exit(code=4)


@app.command("source")
@command_errors
def source(ctx: typer.Context, pipeline: str) -> None:
    _run(ctx, [verify_source(pipeline)])


@app.command("raw")
@command_errors
def raw(ctx: typer.Context, pipeline: str) -> None:
    _run(ctx, [verify_raw(pipeline)])


@app.command("products")
@command_errors
def products(ctx: typer.Context, pipeline: str = "retail_postgres") -> None:
    _run(ctx, [verify_products(pipeline)])


@app.command("all")
@command_errors
def all_contracts(ctx: typer.Context, pipeline: str = "retail_postgres") -> None:
    results = [verify_source(pipeline)]
    if results[-1].succeeded:
        results.append(verify_raw(pipeline))
    if results[-1].succeeded:
        results.append(verify_products(pipeline))
    _run(ctx, results)
