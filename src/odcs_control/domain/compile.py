"""Deterministic compilation of ODCS contracts into consumer-ready metadata."""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from odcs_control.domain.ingestion import parse_odcs_contract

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
DUCKDB_TYPE_MAP = {
    "integer": "BIGINT",
    "number": "DECIMAL(38,9)",
    "string": "VARCHAR",
    "boolean": "BOOLEAN",
    "timestamp": "TIMESTAMPTZ",
    "date": "DATE",
    "time": "TIME",
    "object": "JSON",
    "array": "JSON",
    "bytes": "BLOB",
}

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
    logical_type: str
    description: str = ""
    allowed_values: tuple[object, ...] = ()
    minimum: int | float | None = None
    exclusive_minimum: int | float | None = None
    pattern: str | None = None
    restricted: bool = False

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
    hub_key: str = ""
    related_hub: str = ""
    related_key: str = ""
    descriptor_satellite: str = ""
    descriptor_column: str = ""
    drift_policy: str = ""
    upper_bounds: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class CompiledContract:
    name: str
    domain: str
    dataset: str
    tables: tuple[CompiledTable, ...]
    purpose: str = ""

    @property
    def labels(self) -> dict[str, str]:
        return {
            "contract": sanitize_label(self.name),
            "domain": sanitize_label(self.domain),
            "managed_by": "odcs",
        }


def compile_contract(
    path: Path,
    environ: Mapping[str, str] | None = None,
    root: Path | None = None,
    target: str = "duckdb",
) -> CompiledContract:
    """Validate and compile a showcase ODCS contract into deterministic metadata."""
    parsed = parse_odcs_contract(path, root, require_data_vault=True)
    contract = parsed.document
    types = {"duckdb": DUCKDB_TYPE_MAP, "bigquery": BQ_TYPE_MAP}[target]
    servers = [s for s in (contract.servers or []) if s.type == target]
    if not servers:
        raise ValueError(f"Contract {path} has no {target} server to compile against")
    server = servers[0]
    dataset = server.schema_ if target == "duckdb" else server.dataset

    tables: list[CompiledTable] = []
    for obj, semantics in zip(contract.schema_ or [], parsed.objects, strict=True):
        data_vault = semantics.data_vault
        assert data_vault is not None
        for prop in obj.properties or []:
            if prop.logicalType not in types:
                raise ValueError(
                    f"{obj.name}.{prop.name}: unsupported logicalType {prop.logicalType}"
                )
        columns = tuple(
            CompiledColumn(
                name=prop_semantics.name,
                type=types[str(prop.logicalType)],
                mode="REQUIRED" if prop.required else "NULLABLE",
                logical_type=str(prop.logicalType),
                description=str(prop.description or ""),
                allowed_values=tuple(item.value for item in prop.enum or []),
                minimum=(prop.logicalTypeOptions or {}).get("minimum"),
                exclusive_minimum=(prop.logicalTypeOptions or {}).get("exclusiveMinimum"),
                pattern=(prop.logicalTypeOptions or {}).get("pattern"),
                restricted=prop.classification == "restricted",
            )
            for prop, prop_semantics in zip(obj.properties or [], semantics.properties, strict=True)
        )
        business_keys = tuple(prop.name for prop in semantics.properties if prop.primary_key)
        # Only preview simple zero-violation column comparisons; never execute SQL locally.
        bounds = []
        for rule in obj.quality or []:
            if rule.type != "sql" or rule.mustBe != 0:
                continue
            match = re.fullmatch(
                r"SELECT COUNT\(\*\) FROM \S+ WHERE (\w+) > (\w+)", rule.query or "", re.I
            )
            if match:
                bounds.append((match[1], match[2]))
        tables.append(
            CompiledTable(
                name=semantics.name,
                description=str(obj.description or ""),
                business_keys=business_keys,
                columns=columns,
                record_source=str(data_vault.record_source),
                dv_hub=str(data_vault.hub),
                dv_satellite=str(data_vault.satellite),
                dv_link=str(data_vault.link or ""),
                hub_key=data_vault.hub_key or "",
                related_hub=data_vault.related_hub or "",
                related_key=data_vault.related_key or "",
                descriptor_satellite=data_vault.descriptor_satellite or "",
                descriptor_column=data_vault.descriptor_column or "",
                drift_policy=semantics.ingestion.drift_policy if semantics.ingestion else "",
                upper_bounds=tuple(bounds),
            )
        )

    return CompiledContract(
        name=str(contract.name),
        domain=str(contract.domain or "sandbox"),
        dataset=interpolate(str(dataset or ""), environ),
        tables=tuple(tables),
        purpose=str(contract.description.purpose or "") if contract.description else "",
    )
