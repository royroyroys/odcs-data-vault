"""Apply pure ODCS projections to dlt resources at the integration boundary."""

from __future__ import annotations

import os
from collections.abc import Sequence
from pathlib import Path
from typing import Any, cast

from odcs_control.domain.ingestion import DltResourceConfig
from odcs_control.settings import duckdb_path, resolve_project


def load(
    root: Path,
    target: str,
    dataset: str,
    name: str,
    data: Any,
    schema: Any,
    *,
    database: Path | None = None,
    pipelines_dir: Path | None = None,
) -> Any:
    """Close the writer before the contract and dbt processes open the same file."""
    import dlt

    state_dir = pipelines_dir or (root / ".dlt-pipelines")

    def run(destination: Any) -> Any:
        pipeline = dlt.pipeline(
            pipeline_name=f"{name}_to_{target}",
            pipelines_dir=str(state_dir),
            destination=destination,
            dataset_name=dataset,
        )
        return pipeline.run(data, schema=schema)

    if target == "bigquery":
        return run(
            dlt.destinations.bigquery(
                project_id=resolve_project(), location=os.environ.get("GCP_LOCATION", "US")
            )
        )
    if target != "duckdb":
        raise ValueError(f"Unknown destination: {target}")

    import duckdb

    path = database.resolve() if database is not None else duckdb_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    # DuckDB 2 writes a newer storage format than the dbt-oss 2.0 driver can open.
    with duckdb.connect(str(path), config={"storage_compatibility_version": "v1.5.0"}) as db:
        return run(dlt.destinations.duckdb(db))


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
