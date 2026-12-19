from __future__ import annotations

from typing import Any

from odcs_control.application.inspect_run import list_runs
from odcs_control.settings import (
    contract_locations,
    find_repo_root,
    load_environment,
    validate_repository,
)


def serve_dashboard(environment_name: str, host: str, port: int) -> None:
    try:
        from nicegui import ui
    except ImportError as exc:
        raise RuntimeError("NiceGUI requires the UI extra: uv sync --extra ui") from exc

    environment = load_environment(environment_name)
    repository = validate_repository()
    root = find_repo_root()
    contracts = contract_locations(root)

    @ui.page("/")
    def overview() -> None:
        ui.colors(primary="#155e75")
        with ui.header().classes("items-center justify-between"):
            ui.label("ODCS Data Vault").classes("text-xl font-semibold")
            ui.badge(environment.name, color="slate")
        with ui.column().classes("w-full max-w-7xl mx-auto p-6 gap-6"):
            ui.label("Contract and pipeline control centre").classes("text-2xl font-medium")
            ui.label(
                "Read-only foundation view. Use the same application services through "
                "odcs-control for ingestion, scenarios and deployment."
            ).classes("text-slate-600")

            with ui.row().classes("gap-4 flex-wrap"):
                _metric(ui, "Pipelines", len(repository["pipelines"]))
                _metric(ui, "Policies", len(repository["policies"]))
                _metric(ui, "Contracts", len(repository["contracts"]))

            ui.label("Registered contracts").classes("text-lg font-medium")
            ui.table(
                columns=[
                    {"name": "name", "label": "Contract", "field": "name", "align": "left"},
                    {
                        "name": "path",
                        "label": "Current ODCS file",
                        "field": "path",
                        "align": "left",
                        "classes": "break-all",
                    },
                ],
                rows=[
                    {"name": name, "path": location.path.relative_to(root).as_posix()}
                    for name, location in contracts.items()
                ],
            ).classes("w-full").props("wrap-cells")

            ui.label("Recent runs").classes("text-lg font-medium")
            runs = list_runs(environment_name)
            ui.table(
                columns=[
                    {"name": "run_id", "label": "Run ID", "field": "run_id", "align": "left"},
                    {"name": "kind", "label": "Kind", "field": "kind"},
                    {"name": "status", "label": "Status", "field": "status"},
                    {"name": "pipeline", "label": "Pipeline", "field": "pipeline"},
                    {"name": "started_at", "label": "Started", "field": "started_at"},
                ],
                rows=runs,
            ).classes("w-full")

    ui.run(host=host, port=port, title="ODCS Data Vault", reload=False, show=False)


def _metric(ui: Any, label: str, value: int) -> None:
    with ui.card().classes("min-w-40"):
        ui.label(str(value)).classes("text-3xl font-semibold")
        ui.label(label).classes("text-slate-600")
