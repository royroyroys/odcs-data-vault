from __future__ import annotations

from pathlib import Path

from odcs_control.adapters.datacontract_adapter import CommandResult
from odcs_control.adapters.dbt_adapter import DbtAdapter
from odcs_control.settings import load_pipeline, showcase_settings


def run_transformation(
    pipeline_name: str | None = None,
    compile_only: bool = False,
    target: str = "duckdb",
    root: Path | None = None,
    *,
    database: Path | None = None,
) -> CommandResult:
    dbt = (
        load_pipeline(pipeline_name, root).dbt
        if pipeline_name
        else showcase_settings(root).consumer
    )
    adapter = DbtAdapter(dbt.project_dir)
    return adapter.run(
        target, compile_only=compile_only, curated=pipeline_name is not None, database=database
    )
