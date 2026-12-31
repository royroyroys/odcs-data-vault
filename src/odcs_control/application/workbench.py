"""Session-scoped contract workbench built from real showcase application services."""

from __future__ import annotations

import difflib
import hashlib
import shutil
from dataclasses import dataclass, field
from decimal import Decimal
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Literal

import yaml

from odcs_control.adapters.datacontract_adapter import CommandResult, DataContractAdapter
from odcs_control.adapters.showcase_sources import Payloads, read_payloads
from odcs_control.application.compile_contracts import (
    TFVARS_PATH,
    compile_showcase,
    showcase_contracts,
)
from odcs_control.application.inspect_warehouse import inspect_warehouse
from odcs_control.application.run_sandbox import _load_append_only
from odcs_control.application.run_transformation import run_transformation
from odcs_control.application.verify_alignment import verify_products, verify_raw
from odcs_control.settings import ContractLocation, find_repo_root, showcase_settings

SOURCE_ROLE = "commerce_pos"
TABLE = "pos_orders"
FIELD = "pickup_store"
PROPOSED_YAML = """      - name: pickup_store
        logicalType: string
        required: false
        description: Store that fulfils a Click & Collect order.
"""

Scenario = Literal["agreed", "drift", "approved", "bad", "loyalty", "quarantine"]


@dataclass(frozen=True)
class WorkbenchResult:
    scenario: Scenario
    status: Literal["pass", "review", "stop", "quarantine", "failed"]
    headline: str
    detail: str
    facts: tuple[tuple[str, str], ...]
    report: dict[str, Any]
    stages: dict[str, CommandResult]
    diffs: dict[str, str] = field(default_factory=dict)
    history: tuple[dict[str, Any], ...] = ()
    evidence: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class _Batch:
    stages: dict[str, CommandResult]
    report: dict[str, Any]

    @property
    def published(self) -> bool:
        return all(stage.succeeded for stage in self.stages.values()) and len(self.stages) == 3


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        text = " ".join(data.split())
        if text:
            self.parts.append(text)


def _diff(before: str, after: str, before_name: str, after_name: str) -> str:
    return "".join(
        difflib.unified_diff(
            before.splitlines(keepends=True),
            after.splitlines(keepends=True),
            fromfile=before_name,
            tofile=after_name,
        )
    )


def _html_text(path: Path) -> str:
    parser = _TextExtractor()
    parser.feed(path.read_text(encoding="utf-8"))
    return "\n".join(parser.parts) + "\n"


def _money(value: object) -> str:
    if value is None:
        return "Unavailable"
    if isinstance(value, Decimal | int | float):
        return f"A${value:,.2f}"
    return str(value)


def _total(report: dict[str, Any]) -> dict[str, Any]:
    return next((row for row in report.get("totals", []) if row["channel"] is None), {})


class ContractWorkbench:
    """Own a disposable repository copy and DuckDB file for one browser session."""

    def __init__(
        self,
        root: Path | None = None,
        session_id: str = "local",
        *,
        workspace: Path | None = None,
    ) -> None:
        self.reviewed_root = (root or find_repo_root()).resolve()
        self.token = hashlib.sha256(session_id.encode()).hexdigest()[:16]
        default = self.reviewed_root / ".artifacts" / "ui_workbench" / self.token
        self.workspace = (workspace or default).resolve()
        if self.workspace == self.reviewed_root or self.workspace in self.reviewed_root.parents:
            raise ValueError("Workbench workspace must not contain the reviewed repository")
        self.root = self.workspace / "repository"
        self.database = self.workspace / "workbench.duckdb"
        self.pipelines_dir = self.workspace / "dlt"
        self.evidence_dir = self.workspace / "evidence"
        self.state = "ready"
        self._reset_workspace()

    def _reset_workspace(self) -> None:
        if self.workspace.exists():
            shutil.rmtree(self.workspace)
        self.root.mkdir(parents=True)
        for name in ("config", "contracts", "sample_data"):
            shutil.copytree(self.reviewed_root / name, self.root / name)
        shutil.copytree(
            self.reviewed_root / "dbt",
            self.root / "dbt",
            ignore=shutil.ignore_patterns("logs", "target", "dbt_packages", ".user.yml"),
        )
        self.evidence_dir.mkdir(parents=True)
        compile_showcase(self.root)

    @property
    def contract_path(self) -> Path:
        return showcase_settings(self.root).sources[SOURCE_ROLE].contract

    @property
    def staging_path(self) -> Path:
        return self.root / "dbt/models/staging/stg_pos_orders.sql"

    @property
    def tfvars_path(self) -> Path:
        return self.root / TFVARS_PATH

    def reset(self) -> None:
        self._reset_workspace()
        self.state = "ready"

    def agreement_excerpt(self) -> str:
        document = yaml.safe_load(self.contract_path.read_text(encoding="utf-8"))
        table = next(item for item in document["schema"] if item["name"] == TABLE)
        mapped = {"ingestion.driftPolicy", "dv.hub", "dv.satellite", "dv.recordSource"}
        selected = {
            "name": TABLE,
            "customProperties": [
                item for item in table["customProperties"] if item["property"] in mapped
            ],
            "properties": [
                item
                for item in table["properties"]
                if item["name"] in {"order_id", "customer_id", "updated_at", FIELD}
            ],
        }
        excerpt = {"apiVersion": document["apiVersion"], "schema": [selected]}
        return "# Selected fields from the session scratch contract\n" + yaml.safe_dump(
            excerpt, sort_keys=False, width=88
        )

    def proposal(self) -> str:
        return PROPOSED_YAML

    def _samples(self, name: str = "green") -> Payloads:
        registry = showcase_settings(self.root)
        return read_payloads(self.root / "sample_data" / name, registry)

    def _green(self, *, pickup_store: bool) -> Payloads:
        payloads = self._samples()
        if not pickup_store:
            for row in payloads[TABLE]:
                row.pop(FIELD, None)
        return payloads

    def _run_batch(self, payloads: Payloads) -> _Batch:
        registry = showcase_settings(self.root)
        # Generate only inside the session copy before using the same loader and gates as the CLI.
        compile_showcase(self.root)
        compiled = showcase_contracts(self.root, registry)
        _load_append_only(
            payloads,
            compiled[0].dataset,
            self.root,
            "duckdb",
            registry,
            database=self.database,
            pipelines_dir=self.pipelines_dir,
            pipeline_name="odcs_contract_workbench",
        )
        stages: dict[str, CommandResult] = {}
        stages["source_gate"] = verify_raw(None, "duckdb", self.root, database=self.database)
        if stages["source_gate"].succeeded:
            stages["dbt_build"] = run_transformation(
                target="duckdb", root=self.root, database=self.database
            )
        if stages.get("dbt_build", CommandResult((), 1, "")).succeeded:
            stages["consumer_gate"] = verify_products(
                None, "duckdb", self.root, database=self.database
            )
        report = inspect_warehouse(self.root, database=self.database)
        return _Batch(stages, report)

    def _fresh_batch(self, payloads: Payloads) -> _Batch:
        self._reset_workspace()
        self.state = "ready"
        return self._run_batch(payloads)

    def _projection_has_field(self) -> bool:
        import duckdb

        report = inspect_warehouse(self.root, database=self.database)
        relation = f"{report['dataset']}_staging.stg_{TABLE}"
        with duckdb.connect(str(self.database), read_only=True) as connection:
            return FIELD in connection.table(relation).columns

    def _landing_values(self) -> tuple[str, ...]:
        import duckdb

        report = inspect_warehouse(self.root, database=self.database)
        with duckdb.connect(str(self.database), read_only=True) as connection:
            relation = connection.table(f"{report['dataset']}.{TABLE}")
            if FIELD not in relation.columns:
                return ()
            rows = connection.sql(
                f'select distinct "{FIELD}" from {report["dataset"]}.{TABLE} '
                f'where "{FIELD}" is not null order by 1'
            ).fetchall()
        return tuple(str(row[0]) for row in rows)

    def _loyalty_history(self) -> tuple[dict[str, Any], ...]:
        import duckdb

        report = inspect_warehouse(self.root, database=self.database)
        with duckdb.connect(str(self.database), read_only=True) as connection:
            rows = connection.sql(f"""
                select loyalty_tier, _record_source, _load_dts
                from {report["dataset"]}_raw_vault.sat_customer_salesforce
                where shopify_customer_ref = 1002
                order by _load_id
            """).fetchall()
        return tuple(
            {"version": index, "loyalty_tier": row[0], "record_source": row[1], "at": row[2]}
            for index, row in enumerate(rows, 1)
        )

    def _satellite_versions(self) -> int:
        import duckdb

        report = inspect_warehouse(self.root, database=self.database)
        with duckdb.connect(str(self.database), read_only=True) as connection:
            return int(
                connection.sql(
                    f"select count(*) from {report['dataset']}_raw_vault.sat_order_pos"
                ).fetchall()[0][0]
            )

    def run_agreed_batch(self) -> WorkbenchResult:
        batch = self._fresh_batch(self._green(pickup_store=False))
        if not batch.published:
            return self._unexpected_failure("agreed", batch)
        self.state = "agreed"
        total = _total(batch.report)
        return WorkbenchResult(
            scenario="agreed",
            status="pass",
            headline="The agreed batch is fit to publish",
            detail=(
                "Six feeds passed the source agreements, dbt built the vault and mart, and "
                "the consumer agreement passed. The unreviewed store field is not present."
            ),
            facts=(
                ("Landing", f"{sum(batch.report['landing'].values())} rows across six feeds"),
                ("Source gate", "PASS"),
                ("Consumer gate", "PASS"),
                ("Net merchandise sales", _money(total.get("sales"))),
                ("Gross margin", _money(total.get("margin"))),
                ("Generated staging", f"{FIELD} absent"),
            ),
            report=batch.report,
            stages=batch.stages,
        )

    def introduce_unexpected_field(self) -> WorkbenchResult:
        self._require("agreed")
        batch = self._run_batch(self._green(pickup_store=True))
        if not batch.published:
            return self._unexpected_failure("drift", batch)
        self.state = "drift"
        values = ", ".join(self._landing_values())
        projected = self._projection_has_field()
        if projected:
            raise RuntimeError(f"{FIELD} entered staging before scratch approval")
        total = _total(batch.report)
        return WorkbenchResult(
            scenario="drift",
            status="review",
            headline="The new field landed for review, not for publication",
            detail=(
                "The controlled policy preserved the new value in Landing. The reviewed dbt "
                "projection still excludes it, so existing margin results remain stable."
            ),
            facts=(
                ("Unexpected value", f"{FIELD} = {values}"),
                ("Landing", "KEPT FOR REVIEW"),
                ("Generated staging", f"{FIELD} absent"),
                ("Source and consumer gates", "PASS"),
                ("Gross margin", f"{_money(total.get('margin'))}, unchanged"),
                ("Next decision", "Review the small YAML addition"),
            ),
            report=batch.report,
            stages=batch.stages,
        )

    def approve_field(self) -> WorkbenchResult:
        self._require("drift")
        before_contract = self.contract_path.read_text(encoding="utf-8")
        before_sql = self.staging_path.read_text(encoding="utf-8")
        before_tfvars = self.tfvars_path.read_text(encoding="utf-8")
        before_html = self.evidence_dir / "pos_orders.before.html"
        after_html = self.evidence_dir / "pos_orders.html"
        self._export_contract(before_html)

        text = self.contract_path.read_text(encoding="utf-8")
        marker = "\n  - name: pos_order_lines\n"
        before, separator, after = text.partition(marker)
        properties = yaml.safe_load(text)["schema"][0]["properties"]
        if not separator or any(item["name"] == FIELD for item in properties):
            raise ValueError(f"Could not locate the unapproved {TABLE} property list")
        self.contract_path.write_text(
            before + "\n" + PROPOSED_YAML + separator + after, encoding="utf-8"
        )
        compile_showcase(self.root)
        self._export_contract(after_html)

        diffs = {
            "ODCS agreement": _diff(
                before_contract,
                self.contract_path.read_text(encoding="utf-8"),
                "reviewed/contract.odcs.yaml",
                "scratch/contract.odcs.yaml",
            ),
            "Generated dbt SQL": _diff(
                before_sql,
                self.staging_path.read_text(encoding="utf-8"),
                "reviewed/stg_pos_orders.sql",
                "scratch/stg_pos_orders.sql",
            ),
            "Technical documentation": _diff(
                _html_text(before_html), _html_text(after_html), "before.html", "after.html"
            ),
            "Infrastructure metadata": _diff(
                before_tfvars,
                self.tfvars_path.read_text(encoding="utf-8"),
                "reviewed/generated.tfvars.json",
                "scratch/generated.tfvars.json",
            ),
        }
        batch = self._run_batch(self._green(pickup_store=True))
        self.state = "approved"
        if not batch.published:
            result = self._unexpected_failure("approved", batch)
            return WorkbenchResult(
                scenario=result.scenario,
                status=result.status,
                headline=result.headline,
                detail=result.detail,
                facts=result.facts,
                report=result.report,
                stages=result.stages,
                diffs=diffs,
                evidence={"Generated technical HTML": "pos_orders.html"},
            )
        if not self._projection_has_field():
            raise RuntimeError(f"{FIELD} did not enter staging after scratch approval")
        total = _total(batch.report)
        return WorkbenchResult(
            scenario="approved",
            status="pass",
            headline="Scratch approval changed the real generated projection",
            detail=(
                "The session contract, dbt staging, technical HTML and infrastructure metadata "
                "changed together. Reviewed repository files were not modified."
            ),
            facts=(
                ("ODCS property", f"{FIELD} approved in scratch only"),
                ("Landing value", ", ".join(self._landing_values())),
                ("Generated staging", f"{FIELD} present"),
                ("POS Satellite", f"{self._satellite_versions()} versions, including this change"),
                ("Gross margin", f"{_money(total.get('margin'))}, unchanged"),
                ("Repository contracts", "UNCHANGED"),
            ),
            report=batch.report,
            stages=batch.stages,
            diffs=diffs,
            evidence={"Generated technical HTML": "pos_orders.html"},
        )

    def send_bad_batch(self) -> WorkbenchResult:
        batch = self._fresh_batch(self._samples("red"))
        self.state = "bad"
        source = batch.stages["source_gate"]
        if source.succeeded or "dbt_build" in batch.stages:
            raise RuntimeError("The invalid sample unexpectedly passed the source gate")
        return WorkbenchResult(
            scenario="bad",
            status="stop",
            headline="The source gate stopped invalid data before modelling",
            detail=(
                "An unknown payment status and a discount greater than its line total failed "
                "the agreement. Landing retains the evidence; dbt did not run."
            ),
            facts=(
                ("Source gate", "STOP"),
                ("Unknown status", "captured is outside the reviewed enum"),
                ("Voucher rule", "A$50 discount exceeds the A$45 line total"),
                ("dbt build", "NOT RUN"),
                ("Consumer Mart", "NOT PUBLISHED"),
            ),
            report=batch.report,
            stages=batch.stages,
        )

    def change_loyalty_tier(self) -> WorkbenchResult:
        initial = self._fresh_batch(self._green(pickup_store=True))
        if not initial.published:
            return self._unexpected_failure("loyalty", initial)
        changed = self._green(pickup_store=True)
        changed["salesforce_customers"][0]["loyalty_tier"] = "Platinum"
        batch = self._run_batch(changed)
        self.state = "loyalty"
        if not batch.published:
            return self._unexpected_failure("loyalty", batch)
        history = self._loyalty_history()
        if tuple(row["loyalty_tier"] for row in history) != ("Silver", "Platinum"):
            raise RuntimeError("The loyalty change did not append the expected Satellite history")
        stages = {f"initial_{name}": value for name, value in initial.stages.items()}
        stages.update({f"change_{name}": value for name, value in batch.stages.items()})
        total = _total(batch.report)
        return WorkbenchResult(
            scenario="loyalty",
            status="pass",
            headline="A loyalty change appended history without rewriting the past",
            detail=(
                "Replaying the batch left existing identities intact. The CRM Satellite gained "
                "a Platinum version and the current mart reflects it."
            ),
            facts=(
                ("Satellite history", "Silver → Platinum"),
                ("Previous version", "PRESERVED"),
                ("Current mart", "Line 104 now shows Platinum"),
                ("Gross margin", f"{_money(total.get('margin'))}, unchanged"),
            ),
            report=batch.report,
            stages=stages,
            history=history,
        )

    def remove_product_cost(self) -> WorkbenchResult:
        payloads = self._green(pickup_store=True)
        line = next(row for row in payloads["shopify_order_lines"] if row["order_line_id"] == 101)
        line["sku"] = "SEASONAL-NEW"
        batch = self._fresh_batch(payloads)
        self.state = "quarantine"
        if not batch.stages["source_gate"].succeeded or not batch.stages["dbt_build"].succeeded:
            return self._unexpected_failure("quarantine", batch)
        consumer = batch.stages["consumer_gate"]
        if consumer.succeeded:
            raise RuntimeError("The missing-cost sample unexpectedly passed the consumer gate")
        missing = [row for row in batch.report.get("lines") or [] if row.get("margin") is None]
        if not missing:
            raise RuntimeError("The quarantined mart has no missing-margin evidence")
        return WorkbenchResult(
            scenario="quarantine",
            status="quarantine",
            headline="The mart built, but publication is quarantined",
            detail=(
                "A seasonal SKU has sales but no landed cost. dbt preserves the row with an "
                "unknown margin; the consumer agreement prevents it being treated as profit."
            ),
            facts=(
                ("Source gate", "PASS"),
                ("dbt build", "PASS"),
                ("Missing product cost", "SEASONAL-NEW"),
                ("Consumer gate", "QUARANTINED"),
                ("Gross margin", "UNKNOWN, NOT ZERO"),
            ),
            report=batch.report,
            stages=batch.stages,
        )

    def _export_contract(self, output: Path) -> None:
        contract = ContractLocation(name=TABLE, path=self.contract_path)
        result = DataContractAdapter().export_html(contract, output)
        if not result.succeeded:
            raise RuntimeError(f"Technical HTML export failed: {result.output}")

    def _require(self, expected: str) -> None:
        if self.state != expected:
            raise RuntimeError(
                f"This step requires the {expected!r} state; reset and follow the guide"
            )

    def _unexpected_failure(self, scenario: Scenario, batch: _Batch) -> WorkbenchResult:
        return WorkbenchResult(
            scenario=scenario,
            status="failed",
            headline="The local run did not complete as expected",
            detail="Open the technical evidence for the failing stage, then reset and retry.",
            facts=tuple(
                (name.replace("_", " ").title(), "PASS" if stage.succeeded else "FAIL")
                for name, stage in batch.stages.items()
            ),
            report=batch.report,
            stages=batch.stages,
        )
