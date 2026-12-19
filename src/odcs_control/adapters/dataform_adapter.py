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
        dataform = shutil.which("dataform")
        local_dataform = self.project_dir.parent / "node_modules" / ".bin" / "dataform"
        if not dataform and local_dataform.is_file():
            dataform = str(local_dataform)
        if not dataform:
            return CommandResult(
                ("dataform", action),
                127,
                "Dataform CLI not found. Run `make setup` to install repository tooling.",
            )
        command = (dataform, action)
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
