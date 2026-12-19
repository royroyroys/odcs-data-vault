"""Apply pure ODCS projections to dlt resources at the integration boundary."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, cast

from odcs_control.domain.ingestion import DltResourceConfig


def apply_resource_config(resource: Any, config: DltResourceConfig) -> None:
    """Translate a projected resource into dlt hints without changing ODCS."""
    columns = {column.name: column.as_dlt_hint() for column in config.columns}
    hints: dict[str, Any] = {
        "table_name": config.name,
        "write_disposition": config.write_disposition,
        "columns": columns,
        "schema_contract": dict(config.schema_contract),
    }
    if config.cursor_column:
        try:
            import dlt
        except ImportError as exc:
            raise RuntimeError(
                "Incremental loading requires the pipeline extra: uv sync --extra pipeline"
            ) from exc
        hints["incremental"] = dlt.sources.incremental(config.cursor_column)
    resource.apply_hints(**hints)


def schema_from_resource_configs(schema_name: str, configs: Sequence[DltResourceConfig]) -> Any:
    """Seed reviewed tables so a frozen table policy still permits their first load."""
    try:
        from dlt.common.schema import Schema
        from dlt.common.schema.typing import TColumnSchema, TSchemaContract
        from dlt.common.schema.utils import new_table
    except ImportError as exc:
        raise RuntimeError(
            "Schema projection requires the pipeline extra: uv sync --extra pipeline"
        ) from exc

    schema = Schema(schema_name)
    for config in configs:
        columns = cast(
            "list[TColumnSchema]",
            [{"name": column.name, **column.as_dlt_hint()} for column in config.columns],
        )
        table = new_table(
            config.name,
            write_disposition=config.write_disposition,
            columns=columns,
            schema_contract=cast("TSchemaContract", dict(config.schema_contract)),
        )
        schema.update_table(table)
    return schema
