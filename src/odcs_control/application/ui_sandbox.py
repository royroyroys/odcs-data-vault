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
from odcs_control.settings import duckdb_path, find_repo_root, policy_names, showcase_settings

SANDBOX_DATASET = "odcs_demo"
POS_TABLES = ("pos_orders", "pos_order_lines")


@dataclass(frozen=True)
class DriftOutcome:
    policy: str
    succeeded: bool
    action: str
    columns: tuple[str, ...]
    pickup_store_values: tuple[str, ...]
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
    shutil.rmtree(sandbox_pipelines_dir(database), ignore_errors=True)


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


def load_pos_policy(
    payloads: Payloads,
    policy: str,
    root: Path | None = None,
    database: Path | None = None,
) -> DriftOutcome:
    """Load Store POS rows with the selected policy and report landing columns."""
    root = root or find_repo_root()
    database = database or sandbox_database(root)
    if policy not in policy_names(root):
        raise ValueError(f"Unknown drift policy: {policy}")
    reset_sandbox(database, root)
    registry = showcase_settings(root)
    pos_payloads = {table: payloads[table] for table in POS_TABLES}
    try:
        _load_append_only(
            pos_payloads,
            SANDBOX_DATASET,
            root,
            "duckdb",
            registry,
            database=database,
            pipelines_dir=sandbox_pipelines_dir(database),
            pipeline_name="odcs_ui_sandbox",
            policy_overrides={table: policy for table in POS_TABLES},
        )
    except Exception as exc:
        return DriftOutcome(
            policy=policy,
            succeeded=False,
            action="block",
            columns=(),
            pickup_store_values=(),
            detail=_short_load_error(exc),
        )
    columns, values = _pos_landing(database)
    landed = "pickup_store" in columns
    action = "review" if landed else "discard"
    detail = (
        "pickup_store landed for review."
        if landed
        else "pickup_store was discarded before landing."
    )
    return DriftOutcome(
        policy=policy,
        succeeded=True,
        action=action,
        columns=columns,
        pickup_store_values=values,
        detail=detail,
    )


def _pos_landing(database: Path) -> tuple[tuple[str, ...], tuple[str, ...]]:
    import duckdb

    with duckdb.connect(str(database), read_only=True) as connection:
        columns = tuple(connection.table(f"{SANDBOX_DATASET}.pos_orders").columns)
        if "pickup_store" not in columns:
            return columns, ()
        values = tuple(
            str(row[0])
            for row in connection.sql(
                f"select distinct pickup_store from {SANDBOX_DATASET}.pos_orders "
                "where pickup_store is not null order by 1"
            ).fetchall()
        )
        return columns, values


def _short_load_error(exc: Exception) -> str:
    text = str(exc)
    for line in text.splitlines():
        stripped = line.strip()
        if "pickup_store" in stripped or "contract_mode" in stripped:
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
