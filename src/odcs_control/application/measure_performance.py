from __future__ import annotations

import math
import platform
import statistics
import subprocess
import sys
import time
import tracemalloc
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any

from odcs_control.artifacts.local import LocalArtifactStore
from odcs_control.domain.contracts import ColumnSchema, TableSchema, read_contract_tables
from odcs_control.domain.drift import classify_drift
from odcs_control.domain.runs import RunStatus
from odcs_control.settings import (
    find_repo_root,
    load_environment,
    load_pipeline,
    validate_repository,
)


def measure_performance(
    environment_name: str = "local", repeat: int = 12, root: Path | None = None
) -> dict[str, Any]:
    if not 3 <= repeat <= 100:
        raise ValueError("Performance repeat must be between 3 and 100")
    root = root or find_repo_root()
    environment = load_environment(environment_name, root)
    pipeline = load_pipeline("retail_postgres", root)
    store = LocalArtifactStore(environment.artifacts_dir)
    record = store.start_run("performance", environment_name, pipeline.name)
    try:
        command = (sys.executable, "-m", "odcs_control.cli.main", "version")

        def cli_start() -> None:
            subprocess.run(command, cwd=root, capture_output=True, check=True)

        contracted, observed = _schemas()
        classify = partial(classify_drift, contracted, observed)
        validate = partial(validate_repository, root)
        parse = partial(read_contract_tables, pipeline.contract.path, pipeline.source.tables)
        classification = _measure(classify, repeat)
        classification["columns_per_second"] = round(2_000 / (classification["median_ms"] / 1_000))
        measurements = {
            "cli_version_process_start": _measure(cli_start, max(3, repeat // 2)),
            "repository_validation": _with_memory(validate, repeat),
            "source_contract_parse": _with_memory(parse, repeat),
            "drift_classification_2000_columns": classification | {"peak_kib": _peak_kib(classify)},
        }
        report = {
            "run_id": record.run_id,
            "python": platform.python_version(),
            "platform": platform.platform(),
            "repeat": repeat,
            "process_cache": "new Python process with a warm operating-system cache",
            "measurements": measurements,
        }
        store.write_json(record.run_id, "performance.json", report)
        record = record.finish(RunStatus.SUCCEEDED, "Local performance smoke test completed")
        store.finish_run(record)
        return report | {"status": record.status}
    except Exception as exc:
        store.write_text(record.run_id, "error.txt", str(exc))
        store.finish_run(record.finish(RunStatus.FAILED, str(exc)))
        raise


def _measure(operation: Callable[[], Any], repeat: int) -> dict[str, float | int]:
    operation()
    samples = []
    for _ in range(repeat):
        started = time.perf_counter()
        operation()
        samples.append((time.perf_counter() - started) * 1_000)
    ordered = sorted(samples)
    return {
        "iterations": repeat,
        "median_ms": round(statistics.median(samples), 3),
        "p95_ms": round(ordered[math.ceil(len(ordered) * 0.95) - 1], 3),
        "min_ms": round(min(samples), 3),
    }


def _with_memory(operation: Callable[[], Any], repeat: int) -> dict[str, float | int]:
    return _measure(operation, repeat) | {"peak_kib": _peak_kib(operation)}


def _peak_kib(operation: Callable[[], Any]) -> float:
    tracemalloc.start()
    try:
        operation()
        return round(tracemalloc.get_traced_memory()[1] / 1024, 1)
    finally:
        tracemalloc.stop()


def _schemas() -> tuple[dict[str, TableSchema], dict[str, TableSchema]]:
    contracted = {}
    observed = {}
    for table_number in range(100):
        name = f"table_{table_number:03}"
        columns = tuple(
            ColumnSchema(
                f"column_{column_number:02}",
                "string",
                required=column_number == 0,
                primary_key=column_number == 0,
            )
            for column_number in range(20)
        )
        contracted[name] = TableSchema(name, columns)
        if table_number % 10 == 0:
            columns = columns[:5] + (ColumnSchema("column_05", "number"),) + columns[6:]
        observed[name] = TableSchema(name, columns)
    return contracted, observed
