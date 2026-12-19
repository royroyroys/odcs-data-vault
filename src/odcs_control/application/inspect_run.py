from __future__ import annotations

from pathlib import Path
from typing import Any

from odcs_control.artifacts.local import LocalArtifactStore
from odcs_control.settings import find_repo_root, load_environment


def list_runs(environment_name: str = "local", root: Path | None = None) -> list[dict[str, Any]]:
    root = root or find_repo_root()
    environment = load_environment(environment_name, root)
    store = LocalArtifactStore(environment.artifacts_dir)
    return [record.model_dump(mode="json") for record in store.list_runs()]


def show_run(
    run_id: str, environment_name: str = "local", root: Path | None = None
) -> dict[str, Any]:
    root = root or find_repo_root()
    environment = load_environment(environment_name, root)
    store = LocalArtifactStore(environment.artifacts_dir)
    path = store.run_path(run_id)
    return {
        "run": store.get_run(run_id).model_dump(mode="json"),
        "artifacts": sorted(
            item.name for item in path.iterdir() if item.is_file()
        ),
    }


def read_drift_report(run_id: str, environment_name: str = "local") -> str:
    environment = load_environment(environment_name)
    path = LocalArtifactStore(environment.artifacts_dir).run_path(run_id) / "drift.md"
    if not path.is_file():
        raise FileNotFoundError(f"No drift.md report found for {run_id}")
    return path.read_text(encoding="utf-8")
