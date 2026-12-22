"""Strict ODCS ingestion semantics and pure, one-way dlt resource projection."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, cast

from open_data_contract_standard.model import OpenDataContractStandard
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from yaml import YAMLError

from odcs_control.settings import (
    DltSchemaMode,
    PolicySettings,
    find_repo_root,
    load_policy,
    policy_names,
)

WriteDisposition = Literal["append", "merge"]
DriftOverride = Literal["freeze"]
DltDataType = Literal[
    "text",
    "double",
    "bool",
    "timestamp",
    "bigint",
    "binary",
    "json",
    "decimal",
    "wei",
    "date",
    "time",
]

_RESERVED_PREFIXES = ("ingestion.", "dv.")
_LEGACY_DV_PROPERTIES = {"dvHub", "dvSatellite", "dvLink", "dvRecordSource"}


class ContractSemanticError(ValueError):
    """An ODCS contract is schema-valid but violates repository semantics."""


class SemanticModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class IngestionProperties(SemanticModel):
    write_disposition: WriteDisposition = Field(
        default="append", alias="ingestion.writeDisposition"
    )
    drift_policy: str = Field(alias="ingestion.driftPolicy", min_length=1)
    cursor_column: str | None = Field(default=None, alias="ingestion.cursorColumn", min_length=1)


class PropertyIngestionProperties(SemanticModel):
    drift_override: DriftOverride | None = Field(default=None, alias="ingestion.driftOverride")


class DataVaultProperties(SemanticModel):
    descriptor_satellite: str | None = Field(
        default=None, alias="dv.descriptorSatellite", min_length=1
    )
    descriptor_column: str | None = Field(default=None, alias="dv.descriptorColumn", min_length=1)
    hub: str | None = Field(default=None, alias="dv.hub", min_length=1)
    hub_key: str | None = Field(default=None, alias="dv.hubKey", min_length=1)
    related_hub: str | None = Field(default=None, alias="dv.relatedHub", min_length=1)
    related_key: str | None = Field(default=None, alias="dv.relatedKey", min_length=1)
    satellite: str | None = Field(default=None, alias="dv.satellite", min_length=1)
    link: str | None = Field(default=None, alias="dv.link", min_length=1)
    record_source: str | None = Field(default=None, alias="dv.recordSource", min_length=1)


@dataclass(frozen=True)
class PropertySemantics:
    name: str
    logical_name: str
    primary_key: bool
    drift_override: DriftOverride | None


@dataclass(frozen=True)
class ObjectSemantics:
    name: str
    logical_name: str
    ingestion: IngestionProperties | None
    data_vault: DataVaultProperties | None
    properties: tuple[PropertySemantics, ...]
    cursor_column: str | None


@dataclass(frozen=True)
class ParsedContract:
    document: OpenDataContractStandard
    objects: tuple[ObjectSemantics, ...]


class ProjectedColumn(SemanticModel):
    name: str
    data_type: DltDataType
    nullable: bool
    primary_key: bool = False
    description: str | None = None
    timezone: bool | None = None
    drift_override: DriftOverride | None = None

    def as_dlt_hint(self) -> dict[str, Any]:
        """Return only hints supported by dlt, never internal projection metadata."""
        return self.model_dump(
            mode="json",
            exclude={"name", "drift_override"},
            exclude_none=True,
        )


class DltResourceConfig(SemanticModel):
    """Dlt-independent resource configuration derived only from ODCS and policy files."""

    name: str
    write_disposition: WriteDisposition
    schema_contract: dict[str, DltSchemaMode]
    columns: tuple[ProjectedColumn, ...]
    policy_name: str
    cursor_column: str | None = None


def _location(path: Path, object_name: str, property_name: str | None = None) -> str:
    location = f"{path}: schema object {object_name!r}"
    if property_name:
        location += f", property {property_name!r}"
    return location


def _custom_properties(
    items: Any, path: Path, object_name: str, property_name: str | None = None
) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for item in items or []:
        key = str(item.property) if item.property is not None else ""
        if not key:
            continue
        if key in result and key.startswith(_RESERVED_PREFIXES):
            raise ContractSemanticError(
                f"{_location(path, object_name, property_name)}: duplicate reserved "
                f"custom property {key!r}"
            )
        result[key] = item.value
    return result


def _validate_model[ModelT: SemanticModel](
    model: type[ModelT], values: dict[str, Any], location: str
) -> ModelT:
    try:
        return model.model_validate(values)
    except ValidationError as exc:
        diagnostics = []
        for error in exc.errors():
            key = ".".join(str(part) for part in error["loc"])
            prefix = f"{key}: " if key else ""
            diagnostics.append(f"{location}: {prefix}{error['msg']}")
        raise ContractSemanticError("\n".join(diagnostics)) from exc


def _parse_property(prop: Any, path: Path, object_name: str) -> PropertySemantics:
    logical_name = str(prop.name or prop.physicalName or "<unnamed>")
    physical_name = str(prop.physicalName or prop.name)
    custom = _custom_properties(prop.customProperties, path, object_name, logical_name)
    ingestion_values = {key: value for key, value in custom.items() if key.startswith("ingestion.")}
    ingestion = _validate_model(
        PropertyIngestionProperties,
        ingestion_values,
        _location(path, object_name, logical_name),
    )
    if any(key.startswith("dv.") for key in custom):
        unknown = sorted(key for key in custom if key.startswith("dv."))
        raise ContractSemanticError(
            f"{_location(path, object_name, logical_name)}: Data Vault properties belong "
            f"on the schema object, not a property: {', '.join(unknown)}"
        )
    if prop.primaryKey and ingestion.drift_override not in (None, "freeze"):
        raise ContractSemanticError(
            f"{_location(path, object_name, logical_name)}: business keys cannot relax "
            "drift behaviour; ingestion.driftOverride must be 'freeze'"
        )
    return PropertySemantics(
        name=physical_name,
        logical_name=logical_name,
        primary_key=bool(prop.primaryKey),
        drift_override=ingestion.drift_override,
    )


def _parse_object(
    obj: Any,
    path: Path,
    available_policies: frozenset[str],
    require_data_vault: bool,
) -> ObjectSemantics:
    logical_name = str(obj.name or obj.physicalName or "<unnamed>")
    physical_name = str(obj.physicalName or obj.name)
    custom = _custom_properties(obj.customProperties, path, logical_name)
    legacy = sorted(_LEGACY_DV_PROPERTIES.intersection(custom))
    if legacy:
        raise ContractSemanticError(
            f"{_location(path, logical_name)}: replace legacy Data Vault properties with "
            "dv.hub, dv.satellite, dv.link and dv.recordSource: " + ", ".join(legacy)
        )

    ingestion_values = {key: value for key, value in custom.items() if key.startswith("ingestion.")}
    ingestion = (
        _validate_model(IngestionProperties, ingestion_values, _location(path, logical_name))
        if ingestion_values
        else None
    )
    if ingestion and ingestion.drift_policy not in available_policies:
        raise ContractSemanticError(
            f"{_location(path, logical_name)}: ingestion.driftPolicy references unknown "
            f"central policy {ingestion.drift_policy!r}; available policies: "
            + ", ".join(sorted(available_policies))
        )

    properties = tuple(_parse_property(prop, path, logical_name) for prop in obj.properties or [])
    cursor_column = None
    if ingestion and ingestion.cursor_column:
        cursor_targets = {
            identifier: prop.name
            for prop in properties
            for identifier in (prop.logical_name, prop.name)
        }
        cursor_column = cursor_targets.get(ingestion.cursor_column)
        if cursor_column is None:
            raise ContractSemanticError(
                f"{_location(path, logical_name)}: ingestion.cursorColumn "
                f"{ingestion.cursor_column!r} is not declared in the schema object's properties"
            )

    dv_values = {key: value for key, value in custom.items() if key.startswith("dv.")}
    data_vault_marked = bool(dv_values) or require_data_vault
    data_vault = (
        _validate_model(DataVaultProperties, dv_values, _location(path, logical_name))
        if data_vault_marked
        else None
    )
    if data_vault:
        missing = [
            alias
            for field_name, alias in (
                ("hub", "dv.hub"),
                ("satellite", "dv.satellite"),
                ("record_source", "dv.recordSource"),
            )
            if getattr(data_vault, field_name) is None
        ]
        if missing:
            raise ContractSemanticError(
                f"{_location(path, logical_name)}: Data Vault compilation requires "
                + ", ".join(missing)
            )
        relationship = (data_vault.related_hub, data_vault.related_key)
        if any(relationship) and not all((*relationship, data_vault.link)):
            raise ContractSemanticError(
                f"{_location(path, logical_name)}: need dv.link, dv.relatedHub and dv.relatedKey"
            )
        if bool(data_vault.descriptor_satellite) != bool(data_vault.descriptor_column):
            raise ContractSemanticError(
                f"{_location(path, logical_name)}: "
                "need dv.descriptorSatellite and dv.descriptorColumn"
            )
        for key in (data_vault.hub_key, data_vault.related_key, data_vault.descriptor_column):
            if key and key not in {prop.name for prop in properties}:
                raise ContractSemanticError(
                    f"{_location(path, logical_name)}: undeclared vault key {key!r}"
                )
        if ingestion and ingestion.write_disposition != "append":
            raise ContractSemanticError(
                f"{_location(path, logical_name)}: Data Vault raw landing requires "
                "ingestion.writeDisposition: append"
            )

    return ObjectSemantics(
        name=physical_name,
        logical_name=logical_name,
        ingestion=ingestion,
        data_vault=data_vault,
        properties=properties,
        cursor_column=cursor_column,
    )


def parse_odcs_contract(
    path: Path, root: Path | None = None, require_data_vault: bool = False
) -> ParsedContract:
    """Parse standard ODCS and strictly validate only reserved custom-property namespaces."""
    root = root or find_repo_root(path)
    try:
        document = OpenDataContractStandard.from_file(str(path))
    except (ValidationError, YAMLError, ValueError) as exc:
        raise ContractSemanticError(f"{path}: ODCS model validation failed: {exc}") from exc
    objects = tuple(
        _parse_object(obj, path, frozenset(policy_names(root)), require_data_vault)
        for obj in document.schema_ or []
    )
    return ParsedContract(document=document, objects=objects)


_LOGICAL_DLT_TYPES: dict[str, DltDataType] = {
    "integer": "bigint",
    "number": "decimal",
    "string": "text",
    "boolean": "bool",
    "timestamp": "timestamp",
    "date": "date",
    "time": "time",
    "object": "json",
    "array": "json",
    "bytes": "binary",
}

_PHYSICAL_DLT_TYPES: dict[str, DltDataType] = {
    "bigint": "bigint",
    "int": "bigint",
    "int2": "bigint",
    "int4": "bigint",
    "int8": "bigint",
    "int64": "bigint",
    "integer": "bigint",
    "serial": "bigint",
    "bigserial": "bigint",
    "smallint": "bigint",
    "number": "decimal",
    "numeric": "decimal",
    "decimal": "decimal",
    "bignumeric": "decimal",
    "double": "double",
    "doubleprecision": "double",
    "float": "double",
    "float4": "double",
    "float8": "double",
    "float64": "double",
    "real": "double",
    "bool": "bool",
    "boolean": "bool",
    "string": "text",
    "text": "text",
    "char": "text",
    "character": "text",
    "varchar": "text",
    "charactervarying": "text",
    "uuid": "text",
    "timestamp": "timestamp",
    "timestamptz": "timestamp",
    "timestampwithtimezone": "timestamp",
    "timestampwithouttimezone": "timestamp",
    "datetime": "timestamp",
    "date": "date",
    "time": "time",
    "object": "json",
    "array": "json",
    "json": "json",
    "jsonb": "json",
    "record": "json",
    "struct": "json",
    "bytes": "binary",
    "bytea": "binary",
    "binary": "binary",
    "varbinary": "binary",
}


def dlt_data_type(logical_type: str, physical_type: str | None = None) -> DltDataType:
    """Map ODCS logical and physical types to dlt's supported data-type literals."""
    if physical_type:
        normalised = physical_type.strip().lower().replace(" ", "").replace("_", "")
        normalised = normalised.split("(", 1)[0]
        if normalised in _PHYSICAL_DLT_TYPES:
            return _PHYSICAL_DLT_TYPES[normalised]
    normalised_logical = logical_type.strip().lower()
    if not physical_type and normalised_logical in _LOGICAL_DLT_TYPES:
        return _LOGICAL_DLT_TYPES[normalised_logical]
    raise ValueError(
        f"Unsupported ODCS type mapping: logicalType={logical_type!r}, "
        f"physicalType={physical_type!r}"
    )


def _project_column(prop: Any, semantics: PropertySemantics) -> ProjectedColumn:
    try:
        data_type = dlt_data_type(str(prop.logicalType or ""), prop.physicalType)
    except ValueError as exc:
        raise ContractSemanticError(f"Column {semantics.name!r}: {exc}") from exc
    options = prop.logicalTypeOptions or {}
    timezone = options.get("timezone") if data_type == "timestamp" else None
    return ProjectedColumn(
        name=semantics.name,
        data_type=data_type,
        nullable=not bool(prop.required) and not semantics.primary_key,
        primary_key=semantics.primary_key,
        description=str(prop.description) if prop.description else None,
        timezone=timezone if isinstance(timezone, bool) else None,
        drift_override=semantics.drift_override,
    )


def _effective_schema_contract(
    policy: PolicySettings, semantics: ObjectSemantics
) -> dict[str, DltSchemaMode]:
    configured = policy.dlt_schema_contract
    contract: dict[str, DltSchemaMode]
    if isinstance(configured, str):
        contract = {"tables": configured, "columns": configured, "data_type": configured}
    else:
        contract = cast(
            "dict[str, DltSchemaMode]",
            {key: value for key, value in configured.items() if value is not None},
        )
    # dlt contracts are resource-scoped. A property freeze therefore tightens the
    # resource's data_type mode rather than pretending dlt supports per-column modes.
    if any(prop.primary_key or prop.drift_override == "freeze" for prop in semantics.properties):
        contract["data_type"] = "freeze"
    return contract


def project_dlt_resources(
    path: Path,
    root: Path | None = None,
    selected_tables: tuple[str, ...] = (),
    policy_override: str | None = None,
) -> tuple[DltResourceConfig, ...]:
    """Project reviewed ODCS one way into deterministic in-memory dlt resource hints."""
    root = root or find_repo_root(path)
    parsed = parse_odcs_contract(path, root)
    selected = frozenset(selected_tables)
    policies: dict[str, PolicySettings] = {}
    resources: list[DltResourceConfig] = []
    matched: set[str] = set()
    if policy_override is not None and policy_override not in policy_names(root):
        raise ContractSemanticError(
            f"{path}: unknown drift policy override {policy_override!r}; available policies: "
            + ", ".join(policy_names(root))
        )
    for obj, semantics in zip(parsed.document.schema_ or [], parsed.objects, strict=True):
        if selected and not selected.intersection((semantics.name, semantics.logical_name)):
            continue
        matched.update(selected.intersection((semantics.name, semantics.logical_name)))
        ingestion = semantics.ingestion
        if ingestion is None:
            raise ContractSemanticError(
                f"{_location(path, semantics.logical_name)}: dlt projection requires "
                "ingestion.driftPolicy; ingestion.writeDisposition defaults to 'append'"
            )
        policy_name = policy_override or ingestion.drift_policy
        policy = policies.get(policy_name)
        if policy is None:
            policy = load_policy(policy_name, root)
            policies[policy_name] = policy
        columns = tuple(
            _project_column(prop, prop_semantics)
            for prop, prop_semantics in zip(obj.properties or [], semantics.properties, strict=True)
        )
        if ingestion.write_disposition == "merge" and not any(
            column.primary_key for column in columns
        ):
            raise ContractSemanticError(
                f"{_location(path, semantics.logical_name)}: merge write disposition requires "
                "at least one ODCS primaryKey"
            )
        resources.append(
            DltResourceConfig(
                name=semantics.name,
                write_disposition=ingestion.write_disposition,
                schema_contract=_effective_schema_contract(policy, semantics),
                columns=columns,
                policy_name=policy.name,
                cursor_column=semantics.cursor_column,
            )
        )
    missing = selected - matched
    if missing:
        raise ContractSemanticError(
            f"{path}: selected tables missing from the ODCS contract: {', '.join(sorted(missing))}"
        )
    return tuple(resources)
