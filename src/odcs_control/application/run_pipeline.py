from __future__ import annotations

from pathlib import Path
from typing import Any

from odcs_control.adapters.datacontract_adapter import CommandResult
from odcs_control.application.plan_drift import plan_drift
from odcs_control.application.run_ingestion import run_ingestion
from odcs_control.application.run_transformation import run_transformation
from odcs_control.application.verify_alignment import verify_products, verify_raw
from odcs_control.artifacts.local import LocalArtifactStore
from odcs_control.domain.runs import RunStatus
from odcs_control.settings import find_repo_root, load_environment


class PipelineVerificationError(RuntimeError):
    pass


def run_pipeline(
    pipeline_name: str,
    policy_name: str = "controlled",
    environment_name: str = "local",
    root: Path | None = None,
    target: str = "duckdb",
) -> dict[str, Any]:
    root = root or find_repo_root()
    environment = load_environment(environment_name, root)
    store = LocalArtifactStore(environment.artifacts_dir)
    record = store.start_run("pipeline", environment_name, pipeline_name, policy_name)
    stages: dict[str, Any] = {}
    try:
        drift = plan_drift(pipeline_name, environment_name, policy_name, root)
        stages["drift_run_id"] = drift.record.run_id
        if drift.blocked:
            raise PipelineVerificationError(
                f"Drift policy {policy_name} blocked the pipeline. See {drift.record.run_id}."
            )

        stages["ingestion"] = run_ingestion(
            pipeline_name, policy_name, environment_name, root, target
        )
        raw_result = verify_raw(pipeline_name, target)
        stages["raw_contract"] = _result(raw_result)
        _require_success("raw contract verification", raw_result)

        transform_result = run_transformation(pipeline_name, target=target)
        stages["dbt"] = _result(transform_result)
        _require_success("dbt execution", transform_result)

        product_result = verify_products(pipeline_name, target)
        stages["product_contract"] = _result(product_result)
        if not product_result.succeeded:
            raise PipelineVerificationError(
                "Consumer contract verification failed; mart QUARANTINED (untrusted). "
                f"Do not publish.\n{product_result.output}"
            )

        record = record.finish(RunStatus.SUCCEEDED, "Pipeline and verification completed")
        store.write_json(record.run_id, "stages.json", stages)
        store.finish_run(record)
        return {"run_id": record.run_id, "status": record.status, "stages": stages}
    except Exception as exc:
        store.write_json(record.run_id, "stages.json", stages)
        store.write_text(record.run_id, "error.txt", str(exc))
        record = record.finish(RunStatus.FAILED, str(exc))
        store.finish_run(record)
        raise


def _result(result: CommandResult) -> dict[str, Any]:
    return {"returncode": result.returncode, "output": result.output, "command": result.command}


def _require_success(stage: str, result: CommandResult) -> None:
    if not result.succeeded:
        raise PipelineVerificationError(f"{stage} failed:\n{result.output}")
