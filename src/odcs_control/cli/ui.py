from __future__ import annotations

import typer

from odcs_control.cli.common import command_errors, get_state

app = typer.Typer(no_args_is_help=True)


@app.command("serve")
@command_errors
def serve(
    ctx: typer.Context,
    host: str = "127.0.0.1",
    port: int = 8080,
) -> None:
    state = get_state(ctx)
    try:
        from odcs_control.ui.main import serve_dashboard
    except ImportError as exc:
        raise RuntimeError("NiceGUI requires the UI extra: uv sync --extra ui") from exc
    serve_dashboard(state.environment, host=host, port=port)
