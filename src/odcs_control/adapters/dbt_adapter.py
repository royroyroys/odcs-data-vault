from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

from odcs_control.adapters.datacontract_adapter import CommandResult
from odcs_control.settings import duckdb_path, resolve_project


class DbtAdapter:
    def __init__(self, project_dir: Path):
        self.project_dir = project_dir

    def run(
        self,
        target: str = "duckdb",
        *,
        compile_only: bool = False,
        curated: bool = False,
        database: Path | None = None,
    ) -> CommandResult:
        executable = shutil.which("dbt")
        action = "compile" if compile_only else "build"
        if not executable:
            return CommandResult(("dbt", action), 127, "dbt-oss not found. Run `make setup`.")
        command = (executable, action, "--target", target)
        if curated:
            command += ("--vars", '{"curated":true}')
        env = os.environ.copy()
        if target == "duckdb":
            env["DUCKDB_PATH"] = str(database or duckdb_path(self.project_dir.parent))
        elif not compile_only:
            env["GCP_PROJECT"] = resolve_project()
        result = subprocess.run(
            command, cwd=self.project_dir, env=env, capture_output=True, text=True, check=False
        )
        return CommandResult(command, result.returncode, (result.stdout + result.stderr).strip())
