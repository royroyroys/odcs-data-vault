from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from odcs_control.domain.ingestion import parse_odcs_contract
from odcs_control.settings import ContractLocation, duckdb_path, find_repo_root, resolve_project

LANDING_DIMENSIONS = (
    "accuracy",
    "completeness",
    "conformity",
    "coverage",
    "consistency",
    "timeliness",
)


def _check_landing_rules(contract: ContractLocation) -> None:
    """Never silently filter out an authored rule when selecting landing checks."""
    document = parse_odcs_contract(contract.path).document
    for table in document.schema_ or []:
        for item in (table, *(table.properties or [])):
            for rule in item.quality or []:
                if rule.dimension not in LANDING_DIMENSIONS:
                    raise ValueError(
                        f"{contract.name}.{item.name}: landing quality rules require a "
                        f"dimension in {', '.join(LANDING_DIMENSIONS)}"
                    )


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

    def test(
        self,
        contract: ContractLocation,
        server: str,
        checks: str | None = None,
        *,
        landing: bool = False,
        mart_dataset: str | None = None,
        duckdb_database: Path | None = None,
        dataset_prefix: str | None = None,
    ) -> CommandResult:
        arguments = ["test", "--server", server]
        if checks:
            arguments += ["--checks", checks]
        if landing:
            # Business keys repeat between loads. Keep quality rules and type/value
            # checks; global primary-key uniqueness belongs at source and product.
            _check_landing_rules(contract)
            arguments += ["--dimension", ",".join(LANDING_DIMENSIONS)]
        env = os.environ.copy()
        if server == "duckdb":
            env["DUCKDB_PATH"] = str(
                duckdb_database.resolve()
                if duckdb_database is not None
                else duckdb_path(find_repo_root(contract.path))
            )
            if dataset_prefix:
                env["DATASET_PREFIX"] = dataset_prefix
        elif server == "bigquery" and "GCP_PROJECT_ID" in env:
            env["GCP_PROJECT"] = resolve_project()
        if mart_dataset:
            env["BQ_MARTS_DATASET"] = mart_dataset
        return self._run(*arguments, str(contract.path), env=env)

    def export_html(self, contract: ContractLocation, output: Path) -> CommandResult:
        output.parent.mkdir(parents=True, exist_ok=True)
        return self._run("export", "html", str(contract.path), "--output", str(output))

    def changelog(self, contract: ContractLocation, against: str, root: Path) -> CommandResult:
        with _BaseContract(contract, against, root) as base:
            return self._run("changelog", str(base), str(contract.path))

    def breaking(self, contract: ContractLocation, against: str, root: Path) -> CommandResult:
        with _BaseContract(contract, against, root) as base:
            return self._run("breaking", str(base), str(contract.path))

    def _run(self, *arguments: str, env: dict[str, str] | None = None) -> CommandResult:
        if not self.executable:
            return CommandResult(
                command=("datacontract", *arguments),
                returncode=127,
                output=(
                    "datacontract executable not found. Run `make setup` to install the "
                    "isolated uv tool."
                ),
            )
        command = (self.executable, *arguments)
        completed = subprocess.run(
            command,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        return CommandResult(
            command=command,
            returncode=completed.returncode,
            output=(completed.stdout + completed.stderr).strip(),
        )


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
