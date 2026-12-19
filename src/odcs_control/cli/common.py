from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from functools import wraps
from typing import Any, TypeVar

import typer

from odcs_control.adapters.datacontract_adapter import CommandResult


@dataclass(frozen=True)
class CliState:
    environment: str
    output_format: str


T = TypeVar("T", bound=Callable[..., Any])


def get_state(ctx: typer.Context) -> CliState:
    return ctx.ensure_object(CliState)


def emit(ctx: typer.Context, content: Any) -> None:
    state = get_state(ctx)
    if state.output_format == "json":
        typer.echo(json.dumps(content, indent=2, default=str))
    elif isinstance(content, str):
        typer.echo(content)
    else:
        typer.echo(json.dumps(content, indent=2, default=str))


def emit_result(ctx: typer.Context, result: CommandResult) -> None:
    payload = {
        "command": result.command,
        "returncode": result.returncode,
        "output": result.output,
    }
    if get_state(ctx).output_format == "json":
        emit(ctx, payload)
    else:
        typer.echo(result.output)


def command_errors(function: T) -> T:
    @wraps(function)
    def wrapped(*args: Any, **kwargs: Any) -> Any:
        try:
            return function(*args, **kwargs)
        except (RuntimeError, ValueError, OSError, KeyError) as exc:
            if isinstance(exc, KeyError):
                message = f"Unknown configuration name: {exc.args[0]}"
            else:
                message = str(exc)
            typer.secho(f"Error: {message}", err=True, fg=typer.colors.RED)
            raise typer.Exit(code=1) from exc

    return wrapped  # type: ignore[return-value]
