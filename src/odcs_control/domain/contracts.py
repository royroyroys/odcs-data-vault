from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


@dataclass(frozen=True)
class ColumnSchema:
    name: str
    logical_type: str
    required: bool = False
    primary_key: bool = False


@dataclass(frozen=True)
class TableSchema:
    name: str
    columns: tuple[ColumnSchema, ...]

    @property
    def business_keys(self) -> frozenset[str]:
        return frozenset(column.name for column in self.columns if column.primary_key)


def read_contract_tables(
    path: Path, selected_tables: tuple[str, ...] = ()
) -> dict[str, TableSchema]:
    document = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(document, dict):
        raise ValueError(f"Expected an ODCS mapping in {path}")
    objects = document.get("schema", [])
    if not isinstance(objects, list):
        raise ValueError(f"ODCS schema must be a list in {path}")

    selected = frozenset(selected_tables)
    tables: dict[str, TableSchema] = {}
    for item in objects:
        if not isinstance(item, dict):
            continue
        name = str(item.get("physicalName") or item.get("name"))
        if selected and name not in selected:
            continue
        properties = item.get("properties", [])
        columns = tuple(_read_column(column) for column in properties)
        tables[name] = TableSchema(name=name, columns=columns)

    missing = selected.difference(tables)
    if missing:
        raise ValueError(f"Selected tables missing from {path}: {', '.join(sorted(missing))}")
    return tables


def _read_column(item: dict[str, Any]) -> ColumnSchema:
    return ColumnSchema(
        name=str(item.get("physicalName") or item.get("name")),
        logical_type=normalise_logical_type(str(item.get("logicalType", "unknown"))),
        required=bool(item.get("required", False)),
        primary_key=bool(item.get("primaryKey", False)),
    )


def normalise_logical_type(value: str) -> str:
    normalised = value.strip().lower().replace(" ", "")
    aliases = {
        "int": "integer",
        "int2": "integer",
        "int4": "integer",
        "int8": "integer",
        "smallint": "integer",
        "bigint": "integer",
        "serial": "integer",
        "bigserial": "integer",
        "numeric": "number",
        "decimal": "number",
        "float": "number",
        "float4": "number",
        "float8": "number",
        "doubleprecision": "number",
        "text": "string",
        "varchar": "string",
        "character": "string",
        "charactervarying": "string",
        "uuid": "string",
        "bool": "boolean",
        "timestamptz": "timestamp",
        "timestampwithtimezone": "timestamp",
        "timestampwithouttimezone": "timestamp",
        "datetime": "timestamp",
    }
    return aliases.get(normalised, normalised)
