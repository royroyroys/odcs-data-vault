from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path
from typing import Annotated, Any, Literal, TypedDict

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError


class ConfigurationError(RuntimeError):
    """Raised when repository configuration is missing or invalid."""


def duckdb_path(root: Path) -> Path:
    return (root / os.environ.get("DUCKDB_PATH", ".artifacts/warehouse.duckdb")).resolve()


def resolve_project(environ: Mapping[str, str] | None = None) -> str:
    env = os.environ if environ is None else environ
    project = env.get("GCP_PROJECT") or env.get("GCP_PROJECT_ID")
    if not project or project == "your-gcp-project":
        raise ValueError("Set GCP_PROJECT to your BigQuery project before running the demo.")
    return project


class SettingsModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True)


class EnvironmentSettings(SettingsModel):
    name: str
    artifacts_dir: Path
    allow_scenarios: bool = False


class SourceSettings(SettingsModel):
    connection_url_env: str
    source_schema: str = Field(alias="schema")
    tables: tuple[str, ...]


class ContractSettings(SettingsModel):
    name: str
    path: Path
    postgres_server: str
    bigquery_server: str


class DestinationSettings(SettingsModel):
    dataset: str


class DbtSettings(SettingsModel):
    project_dir: Path
    product_contract: Path
    product_server: str


class RestApi(SettingsModel):
    pattern: Literal["rest_api"]
    api_prefix: str = Field(pattern=r"^(/[A-Za-z0-9_-]+)+$")
    page_size: int = Field(gt=0)


class PostgresSql(SettingsModel):
    pattern: Literal["postgres_sql"]
    connection_url_env: str
    source_schema: str = Field(alias="schema")
    fallback: Literal["json"]


class CsvBatch(SettingsModel):
    pattern: Literal["csv_batch"]
    delimiter: str = Field(min_length=1, max_length=1)


class NdjsonExport(SettingsModel):
    pattern: Literal["ndjson_export"]
    encoding: Literal["utf-8"]


type LandingTable = Annotated[str, Field(pattern=r"^[A-Za-z_][A-Za-z0-9_]*$")]


class SourceBinding(SettingsModel):
    platform: str
    owner: str
    contract: Path
    collision_code: str = Field(pattern=r"^[A-Z][A-Z0-9_]*$")
    drift_policy: str
    transport: RestApi | PostgresSql | CsvBatch | NdjsonExport = Field(discriminator="pattern")
    feeds: dict[Literal["orders", "order_lines", "costs", "contacts"], LandingTable]
    customer_reference: str | None = None


class ConsumerBinding(DbtSettings):
    role: str
    platform: str
    owner: str


class ShowcaseSettings(SettingsModel):
    sources: dict[str, SourceBinding] = Field(min_length=1)
    consumer: ConsumerBinding


class PipelineSettings(SettingsModel):
    name: str
    source: SourceSettings
    contract: ContractSettings
    destination: DestinationSettings
    dbt: DbtSettings


DltSchemaMode = Literal["evolve", "discard_value", "freeze", "discard_row"]


class DltSchemaContract(TypedDict, total=False):
    tables: DltSchemaMode | None
    columns: DltSchemaMode | None
    data_type: DltSchemaMode | None


class PolicySettings(SettingsModel):
    name: str
    description: str
    dlt_schema_contract: DltSchemaMode | DltSchemaContract
    drift: dict[str, str]


class ContractLocation(SettingsModel):
    name: str
    path: Path
    servers: dict[str, str] = Field(default_factory=dict)


def find_repo_root(start: Path | None = None) -> Path:
    current = (start or Path.cwd()).resolve()
    for candidate in (current, *current.parents):
        if (candidate / "config" / "pipelines").is_dir() and (candidate / "contracts").is_dir():
            return candidate
    raise ConfigurationError(
        "Could not locate the repository root. Run odcs-control from within odcs-data-vault."
    )


def _read_yaml(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise ConfigurationError(f"Configuration file not found: {path}")
    content = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(content, dict):
        raise ConfigurationError(f"Expected a YAML mapping in {path}")
    return content


def _parse[SettingsT: "SettingsModel"](
    model: type[SettingsT], content: dict[str, Any], path: Path
) -> SettingsT:
    try:
        return model.model_validate(content)
    except ValidationError as exc:
        raise ConfigurationError(f"Invalid configuration in {path}: {exc}") from exc


def load_environment(name: str, root: Path | None = None) -> EnvironmentSettings:
    root = root or find_repo_root()
    path = root / "config" / "environments" / f"{name}.yaml"
    settings = _parse(EnvironmentSettings, _read_yaml(path), path)
    return settings.model_copy(update={"artifacts_dir": root / settings.artifacts_dir})


def load_pipeline(name: str, root: Path | None = None) -> PipelineSettings:
    root = root or find_repo_root()
    path = root / "config" / "pipelines" / f"{name}.yaml"
    settings = _parse(PipelineSettings, _read_yaml(path), path)
    if settings.name != name:
        raise ConfigurationError(f"Pipeline name in {path} must be {name!r}")
    if not settings.source.tables:
        raise ConfigurationError(f"Pipeline {name!r} must select at least one source table")
    if len(set(settings.source.tables)) != len(settings.source.tables):
        raise ConfigurationError(f"Pipeline {name!r} contains duplicate source tables")
    return settings.model_copy(
        update={
            "contract": settings.contract.model_copy(
                update={"path": root / settings.contract.path}
            ),
            "dbt": settings.dbt.model_copy(
                update={
                    "project_dir": root / settings.dbt.project_dir,
                    "product_contract": root / settings.dbt.product_contract,
                }
            ),
        }
    )


def load_policy(name: str, root: Path | None = None) -> PolicySettings:
    root = root or find_repo_root()
    path = root / "config" / "policies" / f"{name}.yaml"
    settings = _parse(PolicySettings, _read_yaml(path), path)
    if settings.name != name:
        raise ConfigurationError(f"Policy name in {path} must be {name!r}")
    return settings


def pipeline_names(root: Path | None = None) -> list[str]:
    root = root or find_repo_root()
    return sorted(path.stem for path in (root / "config" / "pipelines").glob("*.yaml"))


def policy_names(root: Path | None = None) -> list[str]:
    root = root or find_repo_root()
    return sorted(path.stem for path in (root / "config" / "policies").glob("*.yaml"))


def pipeline_contracts(pipeline: PipelineSettings) -> tuple[ContractLocation, ContractLocation]:
    source = pipeline.contract
    product_path = pipeline.dbt.product_contract
    return (
        ContractLocation(
            name=source.name,
            path=source.path,
            servers={
                "postgres": source.postgres_server,
                "duckdb": "duckdb",
                "bigquery": source.bigquery_server,
            },
        ),
        ContractLocation(
            name=product_path.parent.name,
            path=product_path,
            servers={"duckdb": "duckdb", "bigquery": pipeline.dbt.product_server},
        ),
    )


def showcase_settings(root: Path | None = None) -> ShowcaseSettings:
    root = root or find_repo_root()
    path = root / "config/showcase.yaml"
    registry = _parse(ShowcaseSettings, _read_yaml(path), path)
    codes = set()
    sources = {}
    for role, source in registry.sources.items():
        if source.collision_code in codes:
            raise ConfigurationError(f"{role}: duplicate collision code {source.collision_code}")
        codes.add(source.collision_code)
        if set(source.feeds) not in ({"orders", "order_lines"}, {"costs"}, {"contacts"}):
            raise ConfigurationError(f"{role}: incomplete or incompatible feed mapping")
        if len(set(source.feeds.values())) != len(source.feeds):
            raise ConfigurationError(f"{role}: duplicate landing table")
        sources[role] = source.model_copy(update={"contract": root / source.contract})
    dbt = registry.consumer
    consumer = dbt.model_copy(
        update={
            "project_dir": root / dbt.project_dir,
            "product_contract": root / dbt.product_contract,
        }
    )
    return ShowcaseSettings(sources=sources, consumer=consumer)


def contract_locations(root: Path | None = None) -> dict[str, ContractLocation]:
    root = root or find_repo_root()
    locations: dict[str, ContractLocation] = {}
    for pipeline_name in pipeline_names(root):
        source, product = pipeline_contracts(load_pipeline(pipeline_name, root))
        locations[source.name] = source
        locations[product.name] = product
    registry = showcase_settings(root)
    sources = [source.contract for source in registry.sources.values()]
    for path in [*sources, registry.consumer.product_contract]:
        document = _read_yaml(path)
        name = str(document.get("name") or path.parent.name)
        if name in locations:
            raise ConfigurationError(f"Duplicate contract name: {name}")
        locations[name] = ContractLocation(
            name=name, path=path, servers={"duckdb": "duckdb", "bigquery": "bigquery"}
        )
    return locations


def source_connection_url(pipeline: PipelineSettings) -> str:
    variable = pipeline.source.connection_url_env
    value = os.environ.get(variable)
    if not value:
        raise ConfigurationError(
            f"Environment variable {variable} is required for pipeline {pipeline.name!r}"
        )
    return value


def validate_repository(root: Path | None = None) -> dict[str, list[str]]:
    root = root or find_repo_root()
    pipelines = pipeline_names(root)
    policies = policy_names(root)
    for name in policies:
        load_policy(name, root)
    contracts = contract_locations(root)
    for contract in contracts.values():
        if not contract.path.is_file():
            raise ConfigurationError(f"Contract file not found: {contract.path}")
    return {"pipelines": pipelines, "policies": policies, "contracts": sorted(contracts)}
