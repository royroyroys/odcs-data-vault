from __future__ import annotations

import importlib
import json
from pathlib import Path
from typing import Any

from odcs_control.artifacts.local import LocalArtifactStore
from odcs_control.domain.runs import RunStatus
from odcs_control.settings import find_repo_root, load_environment, load_pipeline, load_policy


def run_ingestion(
    pipeline_name: str,
    policy_name: str = "controlled",
    environment_name: str = "local",
    root: Path | None = None,
) -> dict[str, Any]:
    root = root or find_repo_root()
    environment = load_environment(environment_name, root)
    pipeline = load_pipeline(pipeline_name, root)
    policy = load_policy(policy_name, root)
    store = LocalArtifactStore(environment.artifacts_dir)
    record = store.start_run("ingest", environment_name, pipeline_name, policy_name)
    try:
        module = importlib.import_module(f"odcs_control.pipelines.{pipeline_name}")
        load_info = module.run(pipeline, policy)
        serialised = _load_info(load_info)
        store.write_json(record.run_id, "dlt-load-info.json", serialised)
        record = record.finish(RunStatus.SUCCEEDED, "dlt ingestion completed")
        store.finish_run(record)
        return {"run_id": record.run_id, "status": record.status, "load_info": serialised}
    except Exception as exc:
        record = record.finish(RunStatus.FAILED, str(exc))
        store.write_text(record.run_id, "error.txt", str(exc))
        store.finish_run(record)
        raise


def _load_info(load_info: Any) -> Any:
    as_dict = getattr(load_info, "asdict", None)
    if callable(as_dict):
        return as_dict()
    as_dict = getattr(load_info, "dict", None)
    if callable(as_dict):
        return as_dict()
    return json.loads(json.dumps(load_info, default=str))
