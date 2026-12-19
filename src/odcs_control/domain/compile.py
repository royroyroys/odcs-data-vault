"""Deterministic compilation of ODCS contracts into consumer-ready metadata."""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

_INTERPOLATION = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)(?::-([^}]*))?\}")

BQ_TYPE_MAP = {
    "integer": "INT64",
    "number": "NUMERIC",
    "string": "STRING",
    "boolean": "BOOL",
    "timestamp": "TIMESTAMP",
    "date": "DATE",
    "time": "TIME",
    "object": "JSON",
    "array": "JSON",
    "bytes": "BYTES",
}

TECHNICAL_COLUMNS = (
    ("_load_dts", "TIMESTAMP"),
    ("_record_source", "STRING"),
    ("_op_type", "STRING"),
)

_LABEL_CHARS = re.compile(r"[^a-z0-9_-]+")


def interpolate(value: str, environ: Mapping[str, str] | None = None) -> str:
    """Expand ${VAR} and ${VAR:-default} placeholders using the process environment."""
    env = os.environ if environ is None else environ

    def replace(match: re.Match[str]) -> str:
        name, default = match.group(1), match.group(2)
        if name in env:
            return env[name]
        if default is not None:
            return default
        return match.group(0)

    return _INTERPOLATION.sub(replace, value)


def bigquery_type(logical_type: str) -> str:
    """Map an ODCS logical type onto a BigQuery column type."""
    return BQ_TYPE_MAP.get(logical_type.strip().lower(), "STRING")


def sanitize_label(value: str) -> str:
    """Coerce a value into a valid GCP label value (lowercase, <=63 chars)."""
    cleaned = _LABEL_CHARS.sub("_", value.strip().lower()).strip("_")
    return cleaned[:63]


@dataclass(frozen=True)
class CompiledColumn:
    name: str
    type: str
    mode: str
    description: str = ""

    def as_tfvars(self) -> dict[str, str]:
        entry = {"name": self.name, "type": self.type, "mode": self.mode}
        if self.description:
            entry["description"] = self.description
        return entry


@dataclass(frozen=True)
class CompiledTable:
    name: str
    description: str
    business_keys: tuple[str, ...]
    columns: tuple[CompiledColumn, ...]
    record_source: str
    dv_hub: str = ""
    dv_satellite: str = ""
    dv_link: str = ""

    @property
    def landing_columns(self) -> tuple[CompiledColumn, ...]:
        technical = tuple(
            CompiledColumn(name=name, type=column_type, mode="NULLABLE")
            for name, column_type in TECHNICAL_COLUMNS
        )
        return self.columns + technical


@dataclass(frozen=True)
class CompiledContract:
    name: str
    domain: str
    dataset: str
    project: str
    location: str
    environment: str
    tables: tuple[CompiledTable, ...]

    @property
    def labels(self) -> dict[str, str]:
        return {
            "contract": sanitize_label(self.name),
            "domain": sanitize_label(self.domain),
            "managed_by": "odcs",
        }


def _custom_property_map(properties: Any) -> dict[str, str]:
    result: dict[str, str] = {}
    for item in properties or []:
        key = getattr(item, "property", None)
        value = getattr(item, "value", None)
        if key and value is not None:
            result[str(key)] = str(value)
    return result


def compile_contract(path: Path, environ: Mapping[str, str] | None = None) -> CompiledContract:
    """Parse an ODCS contract with the official v3.2.0 model and compile metadata."""
    from open_data_contract_standard.model import OpenDataContractStandard

    contract = OpenDataContractStandard.from_file(str(path))
    servers = [s for s in (contract.servers or []) if s.type == "bigquery"]
    if not servers:
        raise ValueError(f"Contract {path} has no BigQuery server to compile against")
    server = servers[0]

    tables: list[CompiledTable] = []
    for obj in contract.schema_ or []:
        custom = _custom_property_map(obj.customProperties)
        columns = tuple(
            CompiledColumn(
                name=str(prop.physicalName or prop.name),
                type=bigquery_type(str(prop.logicalType or "string")),
                mode="REQUIRED" if prop.required else "NULLABLE",
                description=str(prop.description or ""),
            )
            for prop in obj.properties or []
        )
        business_keys = tuple(
            str(prop.physicalName or prop.name) for prop in obj.properties or [] if prop.primaryKey
        )
        tables.append(
            CompiledTable(
                name=str(obj.physicalName or obj.name),
                description=str(obj.description or ""),
                business_keys=business_keys,
                columns=columns,
                record_source=custom.get("dvRecordSource", "unknown"),
                dv_hub=custom.get("dvHub", ""),
                dv_satellite=custom.get("dvSatellite", ""),
                dv_link=custom.get("dvLink", ""),
            )
        )

    return CompiledContract(
        name=str(contract.name),
        domain=str(contract.domain or "sandbox"),
        dataset=interpolate(str(server.dataset or ""), environ),
        project=interpolate(str(server.project or ""), environ),
        location=interpolate(str(server.location or "US"), environ),
        environment=interpolate(str(server.environment or "sandbox"), environ),
        tables=tuple(tables),
    )
