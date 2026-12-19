from __future__ import annotations

import os
import shutil

import typer

from odcs_control import __version__
from odcs_control.cli import (
    config,
    contracts,
    drift,
    ingest,
    pipeline,
    runs,
    scenarios,
    transform,
    ui,
    verify,
)
from odcs_control.cli.common import CliState, command_errors, emit
from odcs_control.settings import load_pipeline, validate_repository

app = typer.Typer(
    name="odcs-control",
    help="Coordinate ODCS contracts, dlt ingestion, Dataform and alignment checks.",
    no_args_is_help=True,
)


@app.callback()
def root(
    ctx: typer.Context,
    environment: str = typer.Option("local", "--env", help="Configuration environment."),
    output_format: str = typer.Option("text", "--format", help="Output format: text or json."),
) -> None:
    if output_format not in {"text", "json"}:
        raise typer.BadParameter("--format must be text or json")
    ctx.obj = CliState(environment=environment, output_format=output_format)


@app.command()
def version() -> None:
    typer.echo(__version__)


@app.command()
@command_errors
def doctor(ctx: typer.Context) -> None:
    """Check configuration, credentials and available executables."""
    state = ctx.ensure_object(CliState)
    repository = validate_repository()
    pipeline = load_pipeline("retail_postgres")
    source_url = os.environ.get(pipeline.source.connection_url_env)
    checks = {
        "repository": "ok",
        "source_url": "configured" if source_url else "missing",
        "gcp_project": "configured" if os.environ.get("GCP_PROJECT_ID") else "not configured",
    }
    executables = {
        name: shutil.which(name) or "not found"
        for name in ("datacontract", "dlt", "npm", "terraform", "docker")
    }
    emit(
        ctx,
        {
            "environment": state.environment,
            "checks": checks,
            "executables": executables,
            "repository": repository,
        },
    )


@app.command("config-validate", hidden=True)
@command_errors
def legacy_config_validate(ctx: typer.Context) -> None:
    emit(ctx, validate_repository())


app.add_typer(config.app, name="config")
app.add_typer(contracts.app, name="contracts")
app.add_typer(drift.app, name="drift")
app.add_typer(ingest.app, name="ingest")
app.add_typer(transform.app, name="transform")
app.add_typer(pipeline.app, name="pipeline")
app.add_typer(verify.app, name="verify")
app.add_typer(scenarios.app, name="scenarios")
app.add_typer(runs.app, name="runs")
app.add_typer(ui.app, name="ui")


if __name__ == "__main__":
    app()
