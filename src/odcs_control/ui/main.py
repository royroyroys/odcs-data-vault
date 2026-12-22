from __future__ import annotations

import re
from copy import deepcopy
from typing import Any

from odcs_control.application.inspect_run import list_runs
from odcs_control.application.preview import load_samples
from odcs_control.application.ui_sandbox import (
    check_payloads,
    load_pos_policy,
    reset_sandbox,
    sandbox_database,
)
from odcs_control.settings import (
    contract_locations,
    find_repo_root,
    load_environment,
    load_policy,
    policy_names,
    showcase_settings,
    validate_repository,
)


def _business_impact(table: str, field: str) -> str | None:
    return {
        ("shopify_orders", "financial_status"): (
            "Why retail cares: an unmapped captured status distorts sales lines, "
            "so marketing could kill a working promo or overspend on a broken one."
        ),
        ("shopify_order_lines", "discount_amount_aud"): (
            "Why retail cares: an unsplit A$50 voucher on a A$45 tee understates "
            "promo performance and can send spend to the wrong offer."
        ),
    }.get((table, field))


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
            ui.label("ODCS Data Vault").classes("text-xl font-semibold")
            ui.badge(environment.name, color="white", text_color="primary")
        with ui.column().classes("w-full max-w-6xl mx-auto sm:p-6 gap-5"):
            try:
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

    ui.run(host=host, port=port, title="ODCS Data Vault", reload=False, show=False)


def _preview(ui: Any) -> None:
    registry = showcase_settings()
    contract, samples = load_samples()
    batches = deepcopy(samples)
    root = find_repo_root()
    database = sandbox_database(root, session_id=_session_id(ui))
    ui.label(f"LOCAL SANDBOX  /  {len(contract.tables)} landing feeds").classes(
        "font-mono text-cyan-800"
    )
    ui.label("Would this batch reach the vault?").classes("text-3xl font-semibold")
    ui.label(
        "This page loads the current sample into an isolated DuckDB file and runs the "
        "reviewed ODCS contracts with datacontract-cli. It never touches "
        ".artifacts/warehouse.duckdb or saved policy files."
    ).classes("text-slate-600")
    with ui.grid().classes("w-full grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3"):
        for role, source in registry.sources.items():
            with ui.card().props("flat bordered").classes("gap-1 p-4"):
                ui.label(role).classes("font-mono text-xs text-cyan-800")
                ui.label(source.platform).classes("font-semibold text-lg")
                ui.label(source.owner).classes("text-slate-600")
                ui.label(source.transport.pattern).classes("font-mono")
                ui.label(f"{source.collision_code} · {source.drift_policy}")
                if source.transport.pattern == "postgres_sql":
                    ui.label("Sandbox uses the JSON fallback").classes("text-xs text-slate-600")
    consumer = registry.consumer
    ui.label(f"{consumer.platform}: {consumer.product_contract.parent.name} · {consumer.owner}")

    for source in registry.sources.values():
        if source.transport.pattern != "postgres_sql":
            continue
        extra = sorted(
            {
                field
                for name in source.feeds.values()
                for row in samples["green"][name]
                for field in row
                if field == "pickup_store"
            }
        )
        if extra:
            with ui.column().classes("w-full gap-2"):
                with ui.row().classes("items-center"):
                    choice = ui.toggle(
                        policy_names(),
                        value=source.drift_policy,
                        on_change=lambda _event=None: drift.refresh(),
                    )
                    ui.label(
                        f"Sandbox only; reviewed POS policy stays {source.drift_policy}."
                    ).classes("text-slate-600")
                ui.label(
                    "Why retail cares: Store Ops can ship Click & Collect for review "
                    "without waiting on a warehouse sprint."
                ).classes("text-sm text-slate-600")

                @ui.refreshable
                def drift(choice=choice, extra=extra) -> None:
                    outcome = load_pos_policy(
                        samples["green"],
                        choice.value,
                        root,
                        database,
                    )
                    actions = {
                        name: load_policy(name).drift["added_columns"] for name in policy_names()
                    }
                    ui.label(
                        f"dlt loaded POS extra {', '.join(extra)} under {choice.value} "
                        f"→ {actions[choice.value]} / {outcome.action}"
                    )
                    if outcome.columns:
                        ui.label("Landing columns: " + ", ".join(outcome.columns)).classes(
                            "font-mono text-sm"
                        )
                    if outcome.pickup_store_values:
                        ui.label("pickup_store values: " + ", ".join(outcome.pickup_store_values))
                    ui.label(_plain_output(outcome.detail)).classes(
                        "text-sm whitespace-pre-wrap "
                        + ("text-teal-800" if outcome.succeeded else "text-red-800")
                    )

                drift()

    @ui.refreshable
    def check() -> None:
        rows = batches[selector.value]
        result = check_payloads(rows, root, database)
        with ui.row().classes("items-center").props("aria-live=polite"):
            if result.succeeded:
                ui.badge("PASS", color="teal-8")
                ui.label("datacontract-cli accepted this batch").classes("font-semibold")
            else:
                ui.badge("STOP", color="red-8")
                ui.label("Fix the highlighted values").classes("font-semibold")
            ui.label(" / ".join(f"{name}: {len(data)}" for name, data in rows.items()))
        ui.label(
            "datacontract-cli prints the contract server template. This sandbox "
            "overrides DUCKDB_PATH to the scratch file at runtime."
        ).classes("text-sm text-slate-600")
        ui.label(_plain_output(result.output)).classes(
            "text-sm whitespace-pre-wrap font-mono bg-white p-3 w-full"
        )
        if selector.value == "red":
            ui.label(
                "Why retail cares: a bad promo export can make marketing kill a working "
                "offer or overspend on a broken one."
            ).classes("text-sm text-slate-600")
            _repair_fields(ui, rows)
        ui.button("Recheck batch", on_click=check.refresh).props("no-caps unelevated")

    def reset() -> None:
        batches[selector.value] = deepcopy(samples[selector.value])
        reset_sandbox(database, root)
        check.refresh()

    with ui.grid().classes("w-full grid-cols-1 md:grid-cols-2 gap-5"):
        with ui.card().classes("w-full p-5 gap-4").props("flat bordered"):
            with ui.row().classes("w-full items-center justify-between"):
                selector = ui.toggle(
                    {"green": "Green sample", "red": "Red sample"},
                    value="red",
                    on_change=check.refresh,
                ).props("no-caps")
                ui.button("Reset Sandbox", on_click=reset).props("flat no-caps")
            check()
            ui.label(
                "Checks use the reviewed ODCS YAML files. Edits stay on this page until "
                "you recheck. The CLI warehouse is not used."
            ).classes("text-sm text-slate-600 mt-auto")
        with ui.card().classes("w-full p-5 gap-4").props("flat bordered"):
            ui.label("Warehouse plan").classes("text-xl font-semibold")
            for table in contract.tables:
                ui.separator()
                ui.label(f"{table.name} / {', '.join(table.business_keys)}").classes(
                    "font-mono text-cyan-800"
                )
                ui.label(f"{table.record_source} · {table.drift_policy}")
                for role, target in (
                    ("Identity", table.dv_hub),
                    ("Related", table.related_hub),
                    ("History", table.dv_satellite),
                    ("Descriptor", table.descriptor_satellite),
                    ("Relationship", table.dv_link),
                ):
                    if target:
                        with ui.row().classes("w-full items-center"):
                            ui.label(role).classes("w-24 text-slate-600")
                            ui.label(target).classes("font-mono")
            ui.label(
                "ODCS defines the tables. Sandbox loads stay in the scratch DuckDB file."
            ).classes("text-sm text-slate-600 mt-auto")


def _repair_fields(ui: Any, rows: dict[str, list[dict[str, Any]]]) -> None:
    repairs = (
        ("shopify_orders", "order_id", 9002, "financial_status"),
        ("shopify_order_lines", "order_line_id", 901, "discount_amount_aud"),
    )
    for table, key, identity, field in repairs:
        row = next(item for item in rows[table] if item[key] == identity)
        label = f"{table} ({key}={identity}) / {field}"
        editor = ui.number if field == "discount_amount_aud" else ui.input
        with ui.column().classes("w-full gap-1"):
            editor(label).bind_value(row, field).props("outlined").classes("w-full")
            impact = _business_impact(table, field)
            if impact:
                ui.label(impact).classes("text-sm text-slate-600")


def _session_id(ui: Any) -> str:
    client = getattr(getattr(ui, "context", None), "client", None)
    identifier = getattr(client, "id", None)
    return str(identifier or "local")
