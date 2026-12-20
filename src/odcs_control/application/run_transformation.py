from __future__ import annotations

from pathlib import Path

from odcs_control.adapters.datacontract_adapter import CommandResult
from odcs_control.adapters.dbt_adapter import DbtAdapter
from odcs_control.settings import load_pipeline


def run_transformation(
    pipeline_name: str | None = None,
    compile_only: bool = False,
    target: str = "duckdb",
    root: Path | None = None,
) -> CommandResult:
    pipeline = load_pipeline(pipeline_name or "retail_postgres", root)
    adapter = DbtAdapter(pipeline.dbt.project_dir)
    return adapter.run(target, compile_only=compile_only, curated=pipeline_name is not None)
