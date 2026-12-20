from __future__ import annotations

import os
from typing import Any

from odcs_control.adapters.dlt_adapter import (
    apply_resource_config,
    load,
    schema_from_resource_configs,
)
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


def run(pipeline_settings: PipelineSettings, policy: PolicySettings, target: str = "duckdb") -> Any:
    try:
        from dlt.sources.sql_database import sql_database
    except ImportError as exc:
        raise RuntimeError(
            "dlt ingestion requires the pipeline extra: uv sync --extra pipeline"
        ) from exc

    resources = contracted_resources(pipeline_settings, policy)
    source = sql_database(
        credentials=source_connection_url(pipeline_settings),
        schema=pipeline_settings.source.source_schema,
        # Reflect names/keys, not vendor precision hints that conflict with
        # frozen, ODCS-projected types (e.g. PostgreSQL NUMERIC(12,2)).
        reflection_level="minimal",
    ).with_resources(*pipeline_settings.source.tables)
    for config in resources:
        apply_resource_config(source.resources[config.name], config)
    schema = schema_from_resource_configs(source.name, resources)
    root = find_repo_root(pipeline_settings.contract.path)
    dataset = os.environ.get("BQ_RAW_DATASET", pipeline_settings.destination.dataset)
    return load(root, target, dataset, pipeline_settings.name, source, schema)
