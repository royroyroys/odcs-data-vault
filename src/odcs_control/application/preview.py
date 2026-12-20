"""Read-only preview of selected ODCS field rules, not a warehouse contract test."""

from dataclasses import dataclass
from math import isfinite
from pathlib import Path

from odcs_control.application.compile_contracts import showcase_path
from odcs_control.application.run_sandbox import Payloads, read_payloads
from odcs_control.domain.compile import CompiledColumn, CompiledContract, compile_contract
from odcs_control.settings import find_repo_root


@dataclass(frozen=True)
class Violation:
    table: str
    index: int
    key: str
    field: str
    value: object
    expected: str


def load_samples(root: Path | None = None) -> tuple[CompiledContract, dict[str, Payloads]]:
    root = root or find_repo_root()
    contract = compile_contract(showcase_path(root), root=root)
    tables = {table.name for table in contract.tables}
    samples = {}
    for name in ("green", "red"):
        directory = root / "sample_data" / name
        payloads = read_payloads(directory)
        if tables != payloads.keys() or not all(payloads.values()):
            expected = ", ".join(sorted(tables))
            raise ValueError(f"Expected non-empty samples for {expected} in {directory}")
        samples[name] = payloads
    return contract, samples


def _expectation(column: CompiledColumn, value: object) -> str | None:
    if value is None:
        return "a non-null value" if column.mode == "REQUIRED" else None
    if column.allowed_values and value not in column.allowed_values:
        return "one of " + ", ".join(map(str, column.allowed_values))
    if column.minimum is not None:
        if not isinstance(column.minimum, int | float) or isinstance(column.minimum, bool):
            raise ValueError(f"Invalid numeric minimum for {column.name}: {column.minimum!r}")
        if (
            not isinstance(value, int | float)
            or isinstance(value, bool)
            or (isinstance(value, float) and not isfinite(value))
            or value < column.minimum
        ):
            return f"a number >= {column.minimum}"
    return None


def preview_violations(contract: CompiledContract, payloads: Payloads) -> list[Violation]:
    issues = []
    for table in contract.tables:
        for index, row in enumerate(payloads[table.name]):
            for column in table.columns:
                value = row.get(column.name)
                expected = _expectation(column, value)
                if not expected:
                    continue
                key = ", ".join(f"{k}={row.get(k)}" for k in table.business_keys)
                key = key or f"row {index + 1}"
                issues.append(Violation(table.name, index, key, column.name, value, expected))
    return issues
