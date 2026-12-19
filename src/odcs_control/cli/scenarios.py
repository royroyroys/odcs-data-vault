from __future__ import annotations

import typer

from odcs_control.application.run_scenario import (
    apply_scenario,
    reset_scenarios,
    revert_scenario,
    run_scenario,
    scenario_names,
)
from odcs_control.cli.common import command_errors, emit, get_state

app = typer.Typer(no_args_is_help=True)


@app.command("list")
@command_errors
def list_scenarios(ctx: typer.Context) -> None:
    emit(ctx, {"scenarios": scenario_names()})


@app.command("apply")
@command_errors
def apply(ctx: typer.Context, name: str) -> None:
    emit(ctx, apply_scenario(name, get_state(ctx).environment))


@app.command("revert")
@command_errors
def revert(ctx: typer.Context, name: str) -> None:
    emit(ctx, revert_scenario(name, get_state(ctx).environment))


@app.command("run")
@command_errors
def run(
    ctx: typer.Context,
    name: str,
    policy: str = typer.Option("controlled"),
) -> None:
    result = run_scenario(name, policy, get_state(ctx).environment)
    emit(ctx, result)
    if not result["passed"]:
        raise typer.Exit(code=1)


@app.command("reset")
@command_errors
def reset(ctx: typer.Context) -> None:
    emit(ctx, reset_scenarios(get_state(ctx).environment))
