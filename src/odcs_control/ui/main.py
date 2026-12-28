from __future__ import annotations

import asyncio
import logging
import re
from collections.abc import Awaitable, Callable
from copy import deepcopy
from typing import Any

from odcs_control.adapters.datacontract_adapter import CommandResult
from odcs_control.application.inspect_run import list_runs
from odcs_control.application.preview import load_samples, preview_violations
from odcs_control.application.ui_sandbox import (
    DriftOutcome,
    check_payloads,
    load_source_policy,
    sandbox_database,
)
from odcs_control.domain.compile import CompiledContract
from odcs_control.settings import (
    SourceBinding,
    contract_locations,
    find_repo_root,
    load_environment,
    policy_names,
    showcase_settings,
    validate_repository,
)

logger = logging.getLogger(__name__)
TITLE = "ODCS Contract-Led Warehouse Playground"


def _plain_output(output: str) -> str:
    return re.sub(r"\x1b\[[0-9;]*m", "", output)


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
        ui.query("body").classes("bg-slate-50 text-slate-900")
        with ui.header().classes("items-center justify-between"):
            ui.label(TITLE).classes("text-xl font-semibold")
            ui.badge(environment.name, color="white", text_color="primary")
        with ui.column().classes("w-full max-w-6xl mx-auto sm:p-6 gap-5"):
            try:
                guide = root / "sample_data" / "playground.md"
                if guide.is_file():
                    ui.markdown(guide.read_text(encoding="utf-8")).classes(
                        "w-full rounded-lg bg-cyan-50 text-slate-800 px-5 py-2"
                    )
                _preview(ui)
            except (OSError, ValueError) as exc:
                ui.label(f"Sample preview unavailable: {exc}").classes("text-red-800")

            ui.label("Workspace").classes("text-xl font-semibold")
            ui.label(
                f"Pipeline: {', '.join(repository['pipelines'])}  |  "
                f"Policies: {', '.join(repository['policies'])}"
            ).classes("text-slate-600")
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
            if not runs:
                ui.label("No recorded runs. Sandbox checks are not saved.").classes(
                    "text-slate-600"
                )
                return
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

    ui.run(host=host, port=port, title=TITLE, reload=False, show=False)


def _contract_viewer(ui: Any, source: SourceBinding, contract: CompiledContract) -> None:
    with ui.expansion(source.platform, icon="description").classes("w-full min-w-0"):
        ui.label(f"ingestion.driftPolicy: {source.drift_policy}").classes("font-mono text-cyan-900")
        for table in contract.tables:
            if table.name not in source.feeds.values():
                continue
            for column in table.columns:
                if column.allowed_values and len(column.allowed_values) > 1:
                    ui.label(
                        f"{column.name} enum: {', '.join(map(str, column.allowed_values))}"
                    ).classes("font-mono text-cyan-900")
            for field, limit in table.upper_bounds:
                ui.label(f"SQL rejects: {field} > {limit}").classes("font-mono text-cyan-900")
        ui.code(source.contract.read_text(encoding="utf-8"), language="yaml").classes(
            "w-full max-h-96 overflow-auto text-xs"
        )


def _preview(ui: Any) -> None:
    registry = showcase_settings()
    contract, samples = load_samples()
    batches = deepcopy(samples)
    root = find_repo_root()
    database = sandbox_database(root, session_id=_session_id(ui))

    lock = asyncio.Lock()
    controls: list[Any] = []
    experiment: tuple[str, SourceBinding, dict[str, tuple[str, str]]] | None = None
    columns = {table.name: {column.name for column in table.columns} for table in contract.tables}
    sources = sorted(
        registry.sources.items(),
        key=lambda item: item[1].transport.pattern != "postgres_sql",
    )
    for role, source in sources:
        field_pairs = sorted(
            (name, field)
            for name in source.feeds.values()
            for field in {key for row in samples["green"][name] for key in row} - columns[name]
        )
        if field_pairs:
            choices = {f"{name}.{field}": (name, field) for name, field in field_pairs}
            experiment = (role, source, choices)
            break

    def set_busy(busy: bool) -> None:
        for control in controls:
            if busy:
                control.disable()
            else:
                control.enable()

    refresh_drift: Callable[[], Awaitable[None]] | None = None
    if experiment is not None:
        source_role, source, fields = experiment
        outcome: DriftOutcome | None = None
        drift_error: str | None = None
        drift_working = False

        @ui.refreshable
        def drift_view() -> None:
            if drift_working:
                ui.label("Loading drift experiment…")
            elif drift_error:
                ui.label(f"Drift experiment failed: {drift_error}").classes("text-red-800")
            elif outcome is not None:
                ui.label(f"Last experiment: {outcome.policy} → {outcome.action}")
                if outcome.columns:
                    ui.label("Landing columns: " + ", ".join(outcome.columns)).classes(
                        "font-mono text-sm"
                    )
                if outcome.values:
                    ui.label("Field values: " + ", ".join(outcome.values))
                ui.label(_plain_output(outcome.detail)).classes(
                    "text-sm whitespace-pre-wrap "
                    + ("text-teal-800" if outcome.succeeded else "text-red-800")
                )

        async def run_drift() -> None:
            nonlocal outcome, drift_error, drift_working
            async with lock:
                set_busy(True)
                drift_working = True
                drift_error = None
                drift_view.refresh()
                try:
                    table, field = fields[field_choice.value]
                    outcome = await asyncio.to_thread(
                        load_source_policy,
                        deepcopy(samples["green"]),
                        choice.value,
                        source_role,
                        table,
                        field,
                        root,
                        database,
                    )
                except Exception as exc:
                    logger.exception("Drift experiment failed")
                    outcome = None
                    drift_error = str(exc) or type(exc).__name__
                finally:
                    drift_working = False
                    set_busy(False)
                    drift_view.refresh()

        refresh_drift = run_drift

    result: CommandResult | None = None
    check_error: str | None = None
    checking = False

    @ui.refreshable
    def check_view() -> None:
        if checking:
            ui.label("Loading and checking the sample…")
            return
        if check_error:
            ui.label(f"Sandbox check failed: {check_error}").classes("text-red-800")
            return
        if result is None:
            ui.label("Sandbox check has not run yet.")
            return
        rows = batches[selector.value]
        with ui.row().classes("items-center").props("aria-live=polite"):
            if result.succeeded:
                ui.badge("PASS", color="teal-8")
                ui.label("datacontract-cli accepted this batch").classes("font-semibold")
            else:
                ui.badge("STOP", color="red-8")
                ui.label("Inspect the contract output").classes("font-semibold")
            ui.label(f"{len(rows)} feeds · {sum(map(len, rows.values()))} rows")
        if selector.value == "red":
            _repair_fields(ui, contract, rows)
        with ui.expansion("Full datacontract-cli output").classes("w-full min-w-0"):
            ui.label(
                "The printed contract server template is overridden with the scratch file."
            ).classes("text-sm text-slate-600")
            ui.label(_plain_output(result.output)).classes(
                "text-sm whitespace-pre-wrap break-all font-mono w-full"
            )

    async def run_check() -> None:
        nonlocal result, check_error, checking
        async with lock:
            set_busy(True)
            checking = True
            check_error = None
            check_view.refresh()
            try:
                result = await asyncio.to_thread(
                    check_payloads, deepcopy(batches[selector.value]), root, database
                )
            except Exception as exc:
                logger.exception("Sandbox check failed")
                result = None
                check_error = str(exc) or type(exc).__name__
            finally:
                checking = False
                set_busy(False)
                check_view.refresh()

    async def reset() -> None:
        batches.update(deepcopy(samples))
        await run_check()

    async def initialise() -> None:
        if refresh_drift is not None:
            await refresh_drift()
        await run_check()

    with ui.grid().classes("w-full grid-cols-1 md:grid-cols-2 gap-5 items-start"):
        with ui.card().classes("w-full min-w-0 p-5 gap-4").props("flat bordered"):
            ui.label("Would this batch pass Landing?").classes("text-xl font-semibold")
            with ui.row().classes("w-full items-center justify-between"):
                selector = ui.toggle(
                    {"green": "Green sample", "red": "Red sample"},
                    value="red",
                    on_change=lambda _: run_check(),
                ).props("no-caps")
                reset_button = ui.button("Reset Sandbox", on_click=reset).props("outline no-caps")
                controls.extend((selector, reset_button))
            check_view()
            recheck_button = ui.button("Recheck batch", on_click=run_check).props(
                "no-caps unelevated"
            )
            controls.append(recheck_button)
            ui.label(
                "PASS covers Landing properties and quality only. This scratch check does not "
                "test rolling freshness or build the Raw Vault or Consumer Mart."
            ).classes("text-sm text-slate-600 mt-auto")
        with ui.column().classes("w-full min-w-0 gap-4"):
            if experiment is not None:
                with ui.card().props("flat bordered").classes("w-full min-w-0 p-5 gap-2"):
                    ui.label("What happens to an extra field?").classes("text-xl font-semibold")
                    field_choice = ui.select(
                        list(fields), value=next(iter(fields)), on_change=lambda _: run_drift()
                    ).classes("w-full")
                    choice = (
                        ui.toggle(
                            policy_names(),
                            value=source.drift_policy,
                            on_change=lambda _: run_drift(),
                        )
                        .props("no-caps")
                        .classes("max-w-full flex-wrap")
                    )
                    controls.extend((field_choice, choice))
                    ui.label(f"Green sample only. Reviewed policy: {source.drift_policy}.").classes(
                        "text-slate-600"
                    )
                    drift_view()
            with ui.card().props("flat bordered").classes("w-full min-w-0 p-5 gap-1"):
                ui.label("Inspect Contract YAML").classes("text-xl font-semibold")
                ui.label("Read the reviewed source files. No edits are saved.").classes(
                    "text-slate-600"
                )
                for binding in registry.sources.values():
                    if "orders" in binding.feeds:
                        _contract_viewer(ui, binding, contract)

    with ui.expansion("Source registry and warehouse plan", icon="account_tree").classes("w-full"):
        with ui.grid().classes("w-full grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3"):
            for role, binding in registry.sources.items():
                with ui.card().props("flat bordered").classes("gap-1 p-4"):
                    ui.label(role).classes("font-mono text-xs text-cyan-800")
                    ui.label(binding.platform).classes("font-semibold text-lg")
                    ui.label(binding.owner).classes("text-slate-600")
                    ui.label(binding.transport.pattern).classes("font-mono")
                    ui.label(f"{binding.collision_code} · {binding.drift_policy}")
                    if binding.transport.pattern == "postgres_sql":
                        ui.label("Sandbox uses the JSON fallback").classes("text-xs text-slate-600")
        consumer = registry.consumer
        ui.label(f"{consumer.platform}: {consumer.product_contract.parent.name} · {consumer.owner}")
        with ui.column().classes("w-full"):
            for table in contract.tables:
                ui.separator()
                ui.label(f"{table.name} / {', '.join(table.business_keys)}").classes(
                    "font-mono text-cyan-800"
                )
                ui.label(f"{table.record_source} · {table.drift_policy}")
                for plan_role, target in (
                    ("Identity", table.dv_hub),
                    ("Related", table.related_hub),
                    ("History", table.dv_satellite),
                    ("Descriptor", table.descriptor_satellite),
                    ("Relationship", table.dv_link),
                ):
                    if target:
                        with ui.row().classes("w-full items-center"):
                            ui.label(plan_role).classes("w-24 text-slate-600")
                            ui.label(target).classes("font-mono")
            ui.label(
                "ODCS defines the tables. Sandbox loads stay in the scratch DuckDB file."
            ).classes("text-sm text-slate-600 mt-auto")
    ui.timer(0.1, initialise, once=True)


def _repair_fields(
    ui: Any, contract: CompiledContract, rows: dict[str, list[dict[str, Any]]]
) -> None:
    columns = {
        (table.name, column.name): column for table in contract.tables for column in table.columns
    }
    for issue in preview_violations(contract, rows):
        column = columns[issue.table, issue.field]
        row = rows[issue.table][issue.index]
        label = f"{issue.table} ({issue.key}) / {issue.field}"
        with ui.column().classes("w-full gap-1"):
            if column.restricted:
                ui.label(f"{label} (restricted)")
            else:
                editor = ui.number if column.logical_type in {"integer", "number"} else ui.input
                editor(label).bind_value(row, issue.field).props("outlined").classes("w-full")
            ui.label(f"Expected {issue.expected}").classes("text-red-800")


def _session_id(ui: Any) -> str:
    client = getattr(getattr(ui, "context", None), "client", None)
    identifier = getattr(client, "id", None)
    return str(identifier or "local")
