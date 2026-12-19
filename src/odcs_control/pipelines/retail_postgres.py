from __future__ import annotations

from typing import Any

from odcs_control.settings import PipelineSettings, PolicySettings, source_connection_url


def run(pipeline_settings: PipelineSettings, policy: PolicySettings) -> Any:
    try:
        import dlt
        from dlt.sources.sql_database import sql_database
    except ImportError as exc:
        raise RuntimeError(
            "dlt ingestion requires the pipeline extra: uv sync --extra pipeline"
        ) from exc

    source = sql_database(
        credentials=source_connection_url(pipeline_settings),
        schema=pipeline_settings.source.source_schema,
    ).with_resources(*pipeline_settings.source.tables)
    for table in pipeline_settings.source.tables:
        # Raw landing is append-only; destructive merge or replace is never allowed.
        source.resources[table].apply_hints(write_disposition="append")
    destination_pipeline = dlt.pipeline(
        pipeline_name="retail_postgres_to_bigquery",
        destination="bigquery",
        dataset_name=pipeline_settings.destination.dataset,
        progress="log",
    )
    return destination_pipeline.run(
        source,
        schema_contract=policy.dlt_schema_contract,
    )
