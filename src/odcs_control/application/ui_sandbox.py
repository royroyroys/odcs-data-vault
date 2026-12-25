"""Run real ODCS, dlt and datacontract-cli checks on an isolated UI DuckDB file."""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from odcs_control.adapters.datacontract_adapter import CommandResult
from odcs_control.adapters.showcase_sources import Payloads
from odcs_control.application.run_sandbox import _load_append_only
from odcs_control.application.verify_alignment import verify_raw
from odcs_control.domain.compile import compile_contract
from odcs_control.settings import (
    duckdb_path,
    find_repo_root,
    load_policy,
    policy_names,
    showcase_settings,
)

SANDBOX_DATASET = "odcs_demo"


@dataclass(frozen=True)
class DriftOutcome:
    policy: str
    succeeded: bool
    action: str
    columns: tuple[str, ...]
    values: tuple[str, ...]
    detail: str


def sandbox_database(root: Path | None = None, session_id: str | None = None) -> Path:
    """Return the scratch DuckDB path. Never the CLI warehouse."""
    root = root or find_repo_root()
    directory = root / ".artifacts" / "ui_sandbox"
    name = f"{session_id}.duckdb" if session_id else "ui_sandbox.duckdb"
    path = (directory / name).resolve()
    _reject_cli_warehouse(path, root)
    return path


def sandbox_pipelines_dir(database: Path) -> Path:
    return database.parent / f"{database.stem}_dlt"


def reset_sandbox(database: Path, root: Path | None = None) -> None:
    """Delete the scratch DuckDB file and its isolated dlt state."""
    root = root or find_repo_root()
    _reject_cli_warehouse(database, root)
    for candidate in (database, Path(f"{database}.wal"), database.with_suffix(".duckdb.wal")):
        candidate.unlink(missing_ok=True)
    state_dir = sandbox_pipelines_dir(database)
    if state_dir.exists():
        shutil.rmtree(state_dir)


def check_payloads(
    payloads: Payloads,
    root: Path | None = None,
    database: Path | None = None,
) -> CommandResult:
    """Replace the scratch landing tables and run the reviewed source contracts."""
    root = root or find_repo_root()
    database = database or sandbox_database(root)
    reset_sandbox(database, root)
    registry = showcase_settings(root)
    _load_append_only(
        payloads,
        SANDBOX_DATASET,
        root,
        "duckdb",
        registry,
        database=database,
        pipelines_dir=sandbox_pipelines_dir(database),
        pipeline_name="odcs_ui_sandbox",
    )
    return verify_raw(
        None,
        "duckdb",
        root,
        database=database,
        dataset_prefix=SANDBOX_DATASET,
    )


def load_source_policy(
    payloads: Payloads,
    policy: str,
    source_role: str,
    table: str,
    field: str,
    root: Path | None = None,
    database: Path | None = None,
) -> DriftOutcome:
    """Load one source with the selected policy and report an uncontracted field."""
    from dlt.common.schema.exceptions import DataValidationError
    from dlt.pipeline.exceptions import PipelineStepFailed

    root = root or find_repo_root()
    database = database or sandbox_database(root)
    if policy not in policy_names(root):
        raise ValueError(f"Unknown drift policy: {policy}")
    registry = showcase_settings(root)
    if source_role not in registry.sources:
        raise ValueError(f"Unknown source: {source_role}")
    source = registry.sources[source_role]
    tables = tuple(source.feeds.values())
    if table not in tables:
        raise ValueError(f"{table} is not a feed of {source_role}")
    contract = compile_contract(source.contract, root=root)
    declared = {
        column.name for item in contract.tables if item.name == table for column in item.columns
    }
    if field in declared or not any(field in row for row in payloads[table]):
        raise ValueError(f"{table}.{field} is not an uncontracted sample field")
    reset_sandbox(database, root)
    source_payloads = {name: payloads[name] for name in tables}
    try:
        _load_append_only(
            source_payloads,
            SANDBOX_DATASET,
            root,
            "duckdb",
            registry,
            database=database,
            pipelines_dir=sandbox_pipelines_dir(database),
            pipeline_name="odcs_ui_sandbox",
            policy_overrides={name: policy for name in tables},
        )
    except PipelineStepFailed as exc:
        cause = exc.__context__
        if exc.step == "normalize" and cause is not None:
            cause = cause.__context__
        if not (
            isinstance(cause, DataValidationError)
            and cause.schema_entity == "columns"
            and cause.contract_mode == "freeze"
            and cause.table_name in tables
        ):
            raise
        return DriftOutcome(
            policy=policy,
            succeeded=False,
            action="block",
            columns=(),
            values=(),
            detail=_short_load_error(cause, cause.column_name or field),
        )
    columns, values = _landing_field(database, table, field)
    landed = field in columns
    if not landed and load_policy(policy, root).drift["added_columns"] != "discard":
        raise RuntimeError(
            f"{table}.{field} was not found in landing after a successful load; "
            "check dlt identifier normalisation"
        )
    action = "review" if landed else "discard"
    detail = f"{field} landed for review." if landed else f"{field} was discarded before landing."
    return DriftOutcome(
        policy=policy,
        succeeded=True,
        action=action,
        columns=columns,
        values=values,
        detail=detail,
    )


def _landing_field(
    database: Path, table: str, field: str
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    import duckdb

    with duckdb.connect(str(database), read_only=True) as connection:
        columns = tuple(connection.table(f"{SANDBOX_DATASET}.{table}").columns)
        if field not in columns:
            return columns, ()
        quoted_field = '"' + field.replace('"', '""') + '"'
        quoted_table = '"' + table.replace('"', '""') + '"'
        values = tuple(
            str(row[0])
            for row in connection.sql(
                f"select distinct {quoted_field} from {SANDBOX_DATASET}.{quoted_table} "
                f"where {quoted_field} is not null order by 1"
            ).fetchall()
        )
        return columns, values


def _short_load_error(exc: Exception, field: str) -> str:
    text = str(exc)
    for line in text.splitlines():
        stripped = line.strip()
        if field in stripped or "contract_mode" in stripped:
            return stripped
    return text.splitlines()[0] if text else type(exc).__name__


def warehouse_fingerprint(root: Path | None = None) -> dict[str, Any]:
    """Capture CLI warehouse identity so tests can prove the UI left it untouched."""
    root = root or find_repo_root()
    path = duckdb_path(root)
    wal = Path(f"{path}.wal")
    return {
        "path": str(path),
        "exists": path.exists(),
        "size": path.stat().st_size if path.exists() else None,
        "mtime_ns": path.stat().st_mtime_ns if path.exists() else None,
        "wal_exists": wal.exists(),
        "wal_size": wal.stat().st_size if wal.exists() else None,
    }


def _reject_cli_warehouse(path: Path, root: Path) -> None:
    warehouse = duckdb_path(root)
    resolved = path.resolve()
    if resolved == warehouse:
        raise RuntimeError("UI sandbox must not use the CLI warehouse")
    default_warehouse = (root / ".artifacts" / "warehouse.duckdb").resolve()
    if resolved == default_warehouse:
        raise RuntimeError("UI sandbox must not use .artifacts/warehouse.duckdb")
