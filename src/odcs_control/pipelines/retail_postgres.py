from __future__ import annotations

from typing import Any

from odcs_control.adapters.dlt_adapter import apply_resource_config, schema_from_resource_configs
from odcs_control.domain.ingestion import DltResourceConfig, project_dlt_resources
from odcs_control.settings import (
    ConfigurationError,
    PipelineSettings,
    PolicySettings,
    find_repo_root,
    source_connection_url,
)


def contracted_resources(
    pipeline_settings: PipelineSettings, policy: PolicySettings
) -> tuple[DltResourceConfig, ...]:
    """Resolve ODCS-owned resource intent and confirm the retained CLI policy selection."""
    root = find_repo_root(pipeline_settings.contract.path)
    resources = project_dlt_resources(
        pipeline_settings.contract.path,
        root,
        pipeline_settings.source.tables,
    )
    mismatched = sorted({resource.policy_name for resource in resources} - {policy.name})
    if mismatched:
        raise ConfigurationError(
            f"CLI policy {policy.name!r} does not match ODCS ingestion.driftPolicy "
            f"{', '.join(mismatched)}. Change the reviewed contract or select its policy."
        )
    return resources


def run(pipeline_settings: PipelineSettings, policy: PolicySettings) -> Any:
    try:
        import dlt
        from dlt.sources.sql_database import sql_database
    except ImportError as exc:
        raise RuntimeError(
            "dlt ingestion requires the pipeline extra: uv sync --extra pipeline"
        ) from exc

    resources = contracted_resources(pipeline_settings, policy)
    source = sql_database(
        credentials=source_connection_url(pipeline_settings),
        schema=pipeline_settings.source.source_schema,
    ).with_resources(*pipeline_settings.source.tables)
    for config in resources:
        apply_resource_config(source.resources[config.name], config)
    schema = schema_from_resource_configs(source.name, resources)
    destination_pipeline = dlt.pipeline(
        pipeline_name="retail_postgres_to_bigquery",
        destination="bigquery",
        dataset_name=pipeline_settings.destination.dataset,
        progress="log",
    )
    return destination_pipeline.run(source, schema=schema)
