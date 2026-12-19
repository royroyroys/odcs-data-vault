from __future__ import annotations

from odcs_control.adapters.datacontract_adapter import CommandResult
from odcs_control.adapters.dataform_adapter import DataformAdapter
from odcs_control.settings import load_pipeline


def run_transformation(pipeline_name: str, compile_only: bool = False) -> CommandResult:
    pipeline = load_pipeline(pipeline_name)
    adapter = DataformAdapter(pipeline.dataform.project_dir)
    return adapter.compile() if compile_only else adapter.run()
