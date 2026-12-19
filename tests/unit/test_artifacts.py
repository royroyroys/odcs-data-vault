from pathlib import Path

import pytest

from odcs_control.artifacts.local import LocalArtifactStore
from odcs_control.domain.runs import RunStatus


def test_run_lifecycle_and_evidence(tmp_path: Path) -> None:
    store = LocalArtifactStore(tmp_path)
    record = store.start_run("drift", "local", "retail_postgres", "controlled")
    store.write_json(record.run_id, "drift.json", {"decisions": []})
    store.write_text(record.run_id, "summary.md", "# No drift\n")
    finished = record.finish(RunStatus.SUCCEEDED, "complete")
    store.finish_run(finished)

    assert store.get_run(record.run_id).status == RunStatus.SUCCEEDED
    assert store.list_runs()[0].run_id == record.run_id
    assert (store.run_path(record.run_id) / "summary.md").read_text() == "# No drift\n"


def test_run_id_cannot_escape_artifact_directory(tmp_path: Path) -> None:
    store = LocalArtifactStore(tmp_path)
    with pytest.raises(ValueError, match="Invalid run ID"):
        store.run_path("../outside")
