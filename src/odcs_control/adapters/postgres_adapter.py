from __future__ import annotations

from collections import defaultdict
from typing import LiteralString, cast

from odcs_control.domain.contracts import ColumnSchema, TableSchema, normalise_logical_type
from odcs_control.settings import PipelineSettings, source_connection_url


def observe_selected_schema(pipeline: PipelineSettings) -> dict[str, TableSchema]:
    try:
        import psycopg
    except ImportError as exc:
        raise RuntimeError(
            "Postgres inspection requires the pipeline extra: uv sync --extra pipeline"
        ) from exc

    columns: dict[str, list[ColumnSchema]] = defaultdict(list)
    query = """
        SELECT table_name, column_name, data_type, udt_name, is_nullable
        FROM information_schema.columns
        WHERE table_schema = %s AND table_name = ANY(%s)
        ORDER BY table_name, ordinal_position
    """
    with psycopg.connect(source_connection_url(pipeline)) as connection:
        with connection.cursor() as cursor:
            cursor.execute(query, (pipeline.source.source_schema, list(pipeline.source.tables)))
            for table_name, column_name, data_type, udt_name, is_nullable in cursor:
                logical_type = normalise_logical_type(str(udt_name or data_type))
                columns[str(table_name)].append(
                    ColumnSchema(
                        name=str(column_name),
                        logical_type=logical_type,
                        required=str(is_nullable) == "NO",
                    )
                )
    return {
        table: TableSchema(name=table, columns=tuple(table_columns))
        for table, table_columns in columns.items()
    }


def execute_sql_script(connection_url: str, script: str) -> None:
    try:
        import psycopg
        from psycopg import sql
    except ImportError as exc:
        raise RuntimeError(
            "Scenario execution requires the pipeline extra: uv sync --extra pipeline"
        ) from exc
    # Scripts are read only from reviewed repository fixtures and scenarios.
    trusted_script = cast(LiteralString, script)
    with psycopg.connect(connection_url, autocommit=True) as connection:
        connection.execute(sql.SQL(trusted_script))
