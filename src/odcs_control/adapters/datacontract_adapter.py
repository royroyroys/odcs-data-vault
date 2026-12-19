from __future__ import annotations

import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from odcs_control.settings import ContractLocation


@dataclass(frozen=True)
class CommandResult:
    command: tuple[str, ...]
    returncode: int
    output: str

    @property
    def succeeded(self) -> bool:
        return self.returncode == 0


class DataContractAdapter:
    def __init__(self, executable: str | None = None):
        self.executable = executable or shutil.which("datacontract")

    def lint(self, contract: ContractLocation) -> CommandResult:
        return self._run("lint", str(contract.path))

    def test(self, contract: ContractLocation, server: str) -> CommandResult:
        return self._run("test", "--server", server, str(contract.path))

    def changelog(self, contract: ContractLocation, against: str, root: Path) -> CommandResult:
        with self._base_contract(contract, against, root) as base:
            return self._run("changelog", str(base), str(contract.path))

    def breaking(self, contract: ContractLocation, against: str, root: Path) -> CommandResult:
        with self._base_contract(contract, against, root) as base:
            return self._run("breaking", str(base), str(contract.path))

    def _run(self, *arguments: str) -> CommandResult:
        if not self.executable:
            return CommandResult(
                command=("datacontract", *arguments),
                returncode=127,
                output=(
                    "datacontract executable not found. Install the contracts extra with "
                    "`uv sync --extra contracts`."
                ),
            )
        command = (self.executable, *arguments)
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=False,
        )
        return CommandResult(
            command=command,
            returncode=completed.returncode,
            output=(completed.stdout + completed.stderr).strip(),
        )

    @staticmethod
    def _base_contract(contract: ContractLocation, against: str, root: Path) -> _BaseContract:
        return _BaseContract(contract, against, root)


class _BaseContract:
    def __init__(self, contract: ContractLocation, against: str, root: Path):
        self.contract = contract
        self.against = against
        self.root = root
        self.temporary: tempfile.TemporaryDirectory[str] | None = None
        self.path: Path | None = None

    def __enter__(self) -> Path:
        relative = self.contract.path.relative_to(self.root)
        completed = subprocess.run(
            ("git", "show", f"{self.against}:{relative.as_posix()}"),
            cwd=self.root,
            capture_output=True,
            text=True,
            check=False,
        )
        if completed.returncode != 0:
            raise RuntimeError(
                f"Could not read {relative} from {self.against}: {completed.stderr.strip()}"
            )
        self.temporary = tempfile.TemporaryDirectory(prefix="odcs-contract-")
        self.path = Path(self.temporary.name) / relative.name
        self.path.write_text(completed.stdout, encoding="utf-8")
        return self.path

    def __exit__(self, *args: object) -> None:
        if self.temporary:
            self.temporary.cleanup()
