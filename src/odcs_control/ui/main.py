from __future__ import annotations

import asyncio
import logging
import re
from pathlib import Path
from typing import Any

from odcs_control.application.check_contracts import CATALOG_DIR, export_contracts_html
from odcs_control.application.inspect_run import list_runs
from odcs_control.application.workbench import ContractWorkbench, WorkbenchResult
from odcs_control.settings import (
    contract_locations,
    find_repo_root,
    load_environment,
    validate_repository,
)

logger = logging.getLogger(__name__)
TITLE = "ODCS Contract Workbench"


def _plain_output(output: str) -> str:
    return re.sub(r"\x1b\[[0-9;]*m", "", output)


def _money(value: object) -> str:
    return "Unavailable" if value is None else f"A${value:,.2f}"


def _serve_pwa(app: Any, static: Path) -> None:
    from fastapi.responses import FileResponse

    routes = {
        "/sw.js": ("sw.js", "application/javascript"),
        "/manifest.webmanifest": ("manifest.webmanifest", "application/manifest+json"),
        "/workbench-icon.svg": ("icon.svg", "image/svg+xml"),
    }
    for route, (filename, media_type) in routes.items():

        def response(filename: str = filename, media_type: str = media_type) -> FileResponse:
            return FileResponse(static / filename, media_type=media_type)

        app.get(route, include_in_schema=False)(response)


def serve_dashboard(environment_name: str, host: str, port: int) -> None:
    try:
        from nicegui import app, ui
    except ImportError as exc:
        raise RuntimeError("NiceGUI requires the UI extra: uv sync --extra ui") from exc

    environment = load_environment(environment_name)
    validate_repository()
    root = find_repo_root()
    contracts = contract_locations(root)
    exports = export_contracts_html(root)
    failures = [result.output for result in exports if not result.succeeded]
    if failures:
        raise RuntimeError("Could not build the visual contract guide: " + "\n".join(failures))
    app.add_static_files("/visual-guide", root / CATALOG_DIR)
    _serve_pwa(app, Path(__file__).with_name("static"))
    evidence_routes: set[str] = set()

    @ui.page("/")
    def overview() -> None:
        ui.colors(primary="#C42121")
        ui.query("body").classes("workbench-body")
        ui.add_head_html(
            '<link rel="manifest" href="/manifest.webmanifest">'
            '<meta name="theme-color" content="#FAF7F1">'
            '<link rel="icon" href="/workbench-icon.svg" type="image/svg+xml">'
        )
        ui.add_head_html(
            """<script>
            window.addEventListener('load', () => {
              if ('serviceWorker' in navigator) {
                navigator.serviceWorker.register('/sw.js').catch(() => {});
              }
            });
            </script>"""
        )
        ui.add_css(
            """
            :root {
              --ink: #210C02; --cream: #FAF7F1; --cream-deep: #F6F1EA;
              --line: #E5E2DA; --muted: #7B6556; --signal: #C42121;
              --safe: #276749; --warning: #8A4B0F;
            }
            .workbench-body { background: var(--cream); color: var(--ink); }
            .workbench-shell { max-width: 1600px; margin: 0 auto; }
            .workbench-grid { display: grid; grid-template-columns: minmax(230px, .78fr)
              minmax(300px, 1fr) minmax(380px, 1.35fr); border-top: 1px solid var(--line);
              border-bottom: 1px solid var(--line); }
            .workbench-panel { min-width: 0; padding: 24px; border-right: 1px solid var(--line); }
            .workbench-panel:last-child { border-right: 0; }
            .eyebrow { font-family: 'JetBrains Mono', ui-monospace, monospace; font-size: 11px;
              letter-spacing: .14em; text-transform: uppercase; color: var(--muted); }
            .display-title { font-size: clamp(30px, 4vw, 52px); line-height: 1.05;
              letter-spacing: -.035em; font-weight: 650; }
            .body-copy { font-size: 16px; line-height: 1.55; color: var(--muted); }
            .panel-title { font-size: 20px; line-height: 1.25; font-weight: 650; }
            .mono { font-family: 'JetBrains Mono', ui-monospace, monospace; }
            .scenario-button { width: 100%; justify-content: flex-start; border-radius: 0;
              border-bottom: 1px solid var(--line); padding: 14px 0; }
            .scenario-button.q-btn--outline:before { border: 0; }
            .fact-row { display: grid; grid-template-columns: minmax(110px, .8fr) 1.2fr;
              gap: 12px; padding: 9px 0; border-bottom: 1px solid var(--line); }
            .fact-label { color: var(--muted); font-size: 13px; }
            .fact-value { font-family: 'JetBrains Mono', ui-monospace, monospace;
              font-size: 13px; overflow-wrap: anywhere; }
            .diff-block { max-height: 360px; overflow: auto; }
            .q-field__native, .q-table { font-family: 'JetBrains Mono', ui-monospace, monospace; }
            .q-table th { color: var(--muted); font-size: 11px; text-transform: uppercase;
              letter-spacing: .06em; }
            @media (max-width: 1100px) {
              .workbench-grid { grid-template-columns: 1fr 1fr; }
              .workbench-panel:nth-child(2) { border-right: 0; }
              .workbench-panel:last-child { grid-column: 1 / -1;
                border-top: 1px solid var(--line); }
            }
            @media (max-width: 700px) {
              .workbench-grid { grid-template-columns: 1fr; }
              .workbench-panel { border-right: 0; border-bottom: 1px solid var(--line);
                padding: 20px 16px; }
              .workbench-panel:last-child { grid-column: auto; border-top: 0; }
              .fact-row { grid-template-columns: 1fr; gap: 4px; }
            }
            @media (prefers-reduced-motion: reduce) {
              *, *::before, *::after { scroll-behavior: auto !important;
                transition-duration: .01ms !important; animation-duration: .01ms !important; }
            }
            """
        )
        with ui.column().classes("workbench-shell w-full px-4 sm:px-8 py-6 gap-6"):
            with ui.row().classes("w-full items-start justify-between gap-4"):
                with ui.column().classes("gap-2 max-w-4xl"):
                    ui.label("HUMAN-READABLE AGREEMENT / MACHINE-ENFORCED OUTCOMES").classes(
                        "eyebrow"
                    )
                    ui.label("One agreement. Every downstream decision.").classes("display-title")
                    ui.label(
                        "Change a scratch ODCS contract and see ingestion, quality, generated "
                        "dbt models, infrastructure metadata and documentation respond together."
                    ).classes("body-copy")
                with ui.column().classes("items-end gap-2"):
                    ui.badge(environment.name, color="white", text_color="primary")
                    ui.link("Visual guide", "/visual-guide/index.html", new_tab=True).classes(
                        "mono text-sm"
                    )
            if not environment.allow_scenarios:
                ui.label(
                    f"Workbench scenarios are disabled for the {environment.name!r} environment. "
                    "Run locally or in the ephemeral CI environment."
                ).classes("text-red-800")
                return
            workbench = ContractWorkbench(root, session_id=_session_id(ui))
            evidence_url = f"/workbench-evidence/{workbench.token}"
            if evidence_url not in evidence_routes:
                app.add_static_files(evidence_url, workbench.evidence_dir)
                evidence_routes.add(evidence_url)
            _workbench(ui, workbench, evidence_url)
            _advanced_workspace(ui, root, workbench, contracts, environment_name)

    ui.run(host=host, port=port, title=TITLE, reload=False, show=False)


def _workbench(ui: Any, workbench: ContractWorkbench, evidence_url: str) -> None:
    lock = asyncio.Lock()
    result: WorkbenchResult | None = None
    error: str | None = None
    busy = False

    actions = {
        "agreed": workbench.run_agreed_batch,
        "drift": workbench.introduce_unexpected_field,
        "approve": workbench.approve_field,
        "bad": workbench.send_bad_batch,
        "loyalty": workbench.change_loyalty_tier,
        "quarantine": workbench.remove_product_cost,
    }

    @ui.refreshable
    def agreement_view() -> None:
        ui.code(workbench.agreement_excerpt(), language="yaml").classes("w-full text-xs")
        if workbench.state == "drift":
            ui.label("PROPOSED ADDITION").classes("eyebrow mt-4")
            ui.code(workbench.proposal(), language="yaml").classes("w-full text-xs")
            ui.label("Review first. Approval changes this session only.").classes("body-copy")
        elif workbench.state == "approved":
            ui.label("APPROVED IN SCRATCH / REVIEWED FILES UNCHANGED").classes("eyebrow mt-4")

    @ui.refreshable
    def scenario_view() -> None:
        steps = (
            ("01", "Run the agreed batch", "agreed", True),
            ("02", "Introduce an unexpected field", "drift", workbench.state == "agreed"),
            ("03", "Approve in scratch contract", "approve", workbench.state == "drift"),
        )
        for number, label, action, enabled in steps:
            button = (
                ui.button(f"{number}  {label}", on_click=lambda _, name=action: perform(name))
                .props("flat no-caps align=left")
                .classes("scenario-button")
            )
            if busy or not enabled:
                button.disable()
        ui.label("MORE CONTRACT CONSEQUENCES").classes("eyebrow mt-6")
        for label, action in (
            ("Send a bad batch", "bad"),
            ("Change a loyalty tier", "loyalty"),
            ("Remove a product cost", "quarantine"),
        ):
            button = (
                ui.button(label, on_click=lambda _, name=action: perform(name))
                .props("outline no-caps align=left")
                .classes("scenario-button")
            )
            if busy:
                button.disable()
        reset = (
            ui.button("Reset the workbench", on_click=lambda: perform("reset"))
            .props("flat no-caps align=left")
            .classes("scenario-button")
        )
        if busy:
            reset.disable()
        ui.label(
            "Supporting experiments start cleanly. Everything runs against local sample data "
            "and a disposable DuckDB file."
        ).classes("body-copy mt-4")

    @ui.refreshable
    def result_view() -> None:
        if busy:
            with ui.row().classes("items-center gap-3").props("aria-live=polite"):
                ui.spinner(size="sm", color="primary")
                ui.label("Running the real local pipeline…")
            return
        if error:
            ui.badge("FAILED", color="red-8")
            ui.label("The scenario could not complete").classes("panel-title")
            ui.label(error).classes("text-red-800 whitespace-pre-wrap break-all")
            ui.label("Reset the workbench before trying again.").classes("body-copy")
            return
        if result is None:
            ui.label("Start with the agreed batch").classes("panel-title")
            ui.label(
                "You will see gate decisions, margin outcomes, Satellite history and generated "
                "changes here. No scenario runs until you choose it."
            ).classes("body-copy")
            return
        colours = {
            "pass": "green-8",
            "review": "orange-9",
            "stop": "red-8",
            "quarantine": "orange-10",
            "failed": "red-8",
        }
        scenario_labels = {
            "agreed": "BASELINE",
            "drift": "NEW FIELD",
            "approved": "SCRATCH APPROVAL",
            "bad": "INVALID BATCH",
            "loyalty": "HISTORY",
            "quarantine": "MISSING COST",
        }
        status = "QUARANTINED" if result.status == "quarantine" else result.status.upper()
        with ui.row().classes("items-center gap-3").props("aria-live=polite"):
            ui.badge(status, color=colours[result.status])
            ui.label(scenario_labels[result.scenario]).classes("eyebrow")
        ui.label(result.headline).classes("panel-title")
        ui.label(result.detail).classes("body-copy")
        with ui.column().classes("w-full gap-0 mt-2"):
            for label, value in result.facts:
                with ui.element("div").classes("fact-row w-full"):
                    ui.label(label).classes("fact-label")
                    ui.label(value).classes("fact-value")
        if result.diffs:
            ui.label("GENERATED CHANGES").classes("eyebrow mt-5")
            for name, text in result.diffs.items():
                with (
                    ui.expansion(name)
                    .classes("w-full")
                    .props("default-opened" if name == "Generated dbt SQL" else "")
                ):
                    if text:
                        ui.code(text, language="diff").classes("w-full text-xs diff-block")
                    else:
                        ui.label("No textual change detected.").classes("body-copy")
        if result.history:
            ui.label("SATELLITE HISTORY").classes("eyebrow mt-5")
            ui.table(
                columns=_columns(
                    ("version", "Version"),
                    ("loyalty_tier", "Tier"),
                    ("record_source", "Source"),
                    ("at", "Observed"),
                ),
                rows=[{key: str(value) for key, value in row.items()} for row in result.history],
            ).classes("w-full").props("dense wrap-cells")
        _margin_view(ui, result.report)
        for label, filename in result.evidence.items():
            ui.link(label, f"{evidence_url}/{filename}", new_tab=True).classes("mono text-sm")
        with ui.expansion("Technical run evidence").classes("w-full"):
            for name, stage in result.stages.items():
                ui.label(name.replace("_", " ").upper()).classes("eyebrow mt-3")
                ui.label("$ " + " ".join(stage.command)).classes("mono text-xs break-all")
                ui.code(_plain_output(stage.output) or "No output").classes(
                    "w-full text-xs diff-block"
                )

    def refresh() -> None:
        agreement_view.refresh()
        scenario_view.refresh()
        result_view.refresh()

    async def perform(action: str) -> None:
        nonlocal result, error, busy
        async with lock:
            busy = True
            error = None
            result = None
            refresh()
            try:
                if action == "reset":
                    await asyncio.to_thread(workbench.reset)
                else:
                    result = await asyncio.to_thread(actions[action])
            except Exception as exc:
                logger.exception("Workbench scenario failed: %s", action)
                error = str(exc) or type(exc).__name__
            finally:
                busy = False
                refresh()

    with ui.element("div").classes("workbench-grid w-full"):
        with (
            ui.element("section")
            .classes("workbench-panel")
            .props('aria-label="Readable agreement"')
        ):
            ui.label("01 / AGREEMENT").classes("eyebrow")
            ui.label("POS orders").classes("panel-title")
            ui.label(
                "A selected excerpt from the actual session contract. The generator reads the "
                "complete file, not this summary."
            ).classes("body-copy")
            agreement_view()
        with ui.element("section").classes("workbench-panel").props('aria-label="Scenarios"'):
            ui.label("02 / SCENARIOS").classes("eyebrow")
            ui.label("Make a change").classes("panel-title")
            scenario_view()
        with ui.element("section").classes("workbench-panel").props('aria-label="Consequences"'):
            ui.label("03 / CONSEQUENCES").classes("eyebrow")
            result_view()


def _columns(*items: tuple[str, str]) -> list[dict[str, str]]:
    return [{"name": name, "label": label, "field": name, "align": "left"} for name, label in items]


def _margin_view(ui: Any, report: dict[str, Any]) -> None:
    if report.get("lines") is None:
        return
    ui.label("MARGIN BY CHANNEL AND LOYALTY").classes("eyebrow mt-5")
    totals = []
    for row in report.get("totals", []):
        totals.append(
            {
                "channel": row["channel"] or "All channels",
                "loyalty_tier": row["loyalty_tier"] or "All tiers",
                "lines": str(row["lines"]),
                "sales": _money(row["sales"]),
                "margin": _money(row["margin"]),
            }
        )
    ui.table(
        columns=_columns(
            ("channel", "Channel"),
            ("loyalty_tier", "Tier"),
            ("lines", "Lines"),
            ("sales", "Net sales"),
            ("margin", "Gross margin"),
        ),
        rows=totals,
    ).classes("w-full").props("dense wrap-cells")


def _advanced_workspace(
    ui: Any,
    root: Path,
    workbench: ContractWorkbench,
    contracts: dict[str, Any],
    environment_name: str,
) -> None:
    with ui.expansion("Advanced / paths and CLI run history").classes("w-full"):
        ui.label("SESSION SCRATCH PATHS").classes("eyebrow")
        for label, path in (
            ("Scratch agreement", workbench.contract_path),
            ("Scratch DuckDB", workbench.database),
            ("Generated dbt model", workbench.staging_path),
        ):
            ui.label(f"{label}: {path}").classes("mono text-xs break-all")
        ui.label("REVIEWED CONTRACT PATHS").classes("eyebrow mt-4")
        ui.table(
            columns=_columns(("name", "Contract"), ("path", "Path")),
            rows=[
                {"name": name, "path": location.path.relative_to(root).as_posix()}
                for name, location in contracts.items()
            ],
        ).classes("w-full").props("dense wrap-cells")
        ui.label("RECENT CLI RUNS").classes("eyebrow mt-4")
        runs = list_runs(environment_name)
        if not runs:
            message = "No recorded CLI runs. Workbench scenarios are not saved as CLI runs."
            ui.label(message).classes("body-copy")
            return
        ui.table(
            columns=_columns(
                ("run_id", "Run ID"),
                ("kind", "Kind"),
                ("status", "Status"),
                ("pipeline", "Pipeline"),
                ("started_at", "Started"),
            ),
            rows=runs,
        ).classes("w-full").props("dense wrap-cells")


def _session_id(ui: Any) -> str:
    client = getattr(getattr(ui, "context", None), "client", None)
    identifier = getattr(client, "id", None)
    return str(identifier or "local")
