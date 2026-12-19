from __future__ import annotations

import json
import os
import tempfile
import uuid
from pathlib import Path
from typing import Any

from odcs_control.domain.runs import RunRecord


class LocalArtifactStore:
    def __init__(self, root: Path):
        self.root = root
        self.runs_dir = root / "runs"

    def start_run(
        self,
        kind: str,
        environment: str,
        pipeline: str | None = None,
        policy: str | None = None,
    ) -> RunRecord:
        run_id = f"{kind}-{uuid.uuid4().hex[:12]}"
        record = RunRecord(
            run_id=run_id, kind=kind, environment=environment, pipeline=pipeline, policy=policy
        )
        self._write_json_atomic(self.run_path(run_id) / "run.json", record.model_dump(mode="json"))
        return record

    def finish_run(self, record: RunRecord) -> None:
        path = self.run_path(record.run_id) / "run.json"
        self._write_json_atomic(path, record.model_dump(mode="json"))

    def write_json(self, run_id: str, name: str, content: Any) -> Path:
        path = self.run_path(run_id) / name
        self._write_json_atomic(path, content)
        return path

    def write_text(self, run_id: str, name: str, content: str) -> Path:
        path = self.run_path(run_id) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def run_path(self, run_id: str) -> Path:
        if not run_id or "/" in run_id or "\\" in run_id or run_id in {".", ".."}:
            raise ValueError("Invalid run ID")
        return self.runs_dir / run_id

    def get_run(self, run_id: str) -> RunRecord:
        path = self.run_path(run_id) / "run.json"
        if not path.is_file():
            raise FileNotFoundError(f"Run not found: {run_id}")
        return RunRecord.model_validate_json(path.read_text(encoding="utf-8"))

    def list_runs(self) -> list[RunRecord]:
        if not self.runs_dir.is_dir():
            return []
        records = [self.get_run(path.parent.name) for path in self.runs_dir.glob("*/run.json")]
        return sorted(records, key=lambda record: record.started_at, reverse=True)

    @staticmethod
    def _write_json_atomic(path: Path, content: Any) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        serialised = json.dumps(content, indent=2, sort_keys=True, default=str) + "\n"
        descriptor, temporary_name = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                handle.write(serialised)
            Path(temporary_name).replace(path)
        finally:
            if Path(temporary_name).exists():
                Path(temporary_name).unlink()
