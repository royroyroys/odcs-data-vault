"""Read-only preview of selected ODCS field rules, not a warehouse contract test."""

import re
from dataclasses import dataclass
from math import isfinite
from pathlib import Path

from odcs_control.application.compile_contracts import showcase_contracts
from odcs_control.application.run_sandbox import Payloads, read_payloads
from odcs_control.domain.compile import CompiledColumn, CompiledContract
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
    contracts = showcase_contracts(root)
    contract = CompiledContract(
        name=" + ".join(c.name for c in contracts),
        dataset=contracts[0].dataset,
        domain="showcase",
        tables=tuple(table for c in contracts for table in c.tables),
    )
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
    if column.pattern and (not isinstance(value, str) or not re.search(column.pattern, value)):
        return f"a value matching {column.pattern}"
    bound = column.minimum if column.minimum is not None else column.exclusive_minimum
    if bound is not None:
        if not isinstance(bound, int | float) or isinstance(bound, bool):
            raise ValueError(f"Invalid numeric minimum for {column.name}: {bound!r}")
        if (
            not isinstance(value, int | float)
            or isinstance(value, bool)
            or (isinstance(value, float) and not isfinite(value))
            or value < bound
            or value == column.exclusive_minimum
        ):
            return f"a number {'>' if column.exclusive_minimum is not None else '>='} {bound}"
    return None


def preview_violations(contract: CompiledContract, payloads: Payloads) -> list[Violation]:
    issues = []
    for table in contract.tables:
        bounds = dict(table.upper_bounds)
        for index, row in enumerate(payloads[table.name]):
            for column in table.columns:
                value = row.get(column.name)
                expected = _expectation(column, value)
                if not expected and column.name in bounds:
                    other = bounds[column.name]
                    limit = row.get(other)
                    if (
                        isinstance(value, int | float)
                        and isinstance(limit, int | float)
                        and value > limit
                    ):
                        expected = f"a number <= {other} ({limit})"
                if not expected:
                    continue
                key = ", ".join(f"{k}={row.get(k)}" for k in table.business_keys)
                key = key or f"row {index + 1}"
                shown = "[restricted]" if column.restricted else value
                issues.append(Violation(table.name, index, key, column.name, shown, expected))
    return issues
