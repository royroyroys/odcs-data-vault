from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from odcs_control.adapters.datacontract_adapter import CommandResult


class DataformAdapter:
    def __init__(self, project_dir: Path):
        self.project_dir = project_dir

    def compile(self) -> CommandResult:
        return self._run("compile")

    def run(self) -> CommandResult:
        return self._run("run")

    def _run(self, action: str) -> CommandResult:
        npm = shutil.which("npm")
        if not npm:
            return CommandResult(("npm", action), 127, "npm is required to run Dataform")
        command = (npm, "run", action)
        completed = subprocess.run(
            command,
            cwd=self.project_dir,
            capture_output=True,
            text=True,
            check=False,
        )
        return CommandResult(
            command=command,
            returncode=completed.returncode,
            output=(completed.stdout + completed.stderr).strip(),
        )
