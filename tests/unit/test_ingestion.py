from __future__ import annotations

import shutil
from pathlib import Path
from unittest.mock import Mock, patch

import pytest
import yaml

from odcs_control.adapters.datacontract_adapter import CommandResult
from odcs_control.adapters.dlt_adapter import apply_resource_config, schema_from_resource_configs
from odcs_control.application.check_contracts import lint_contracts
from odcs_control.application.compile_contracts import compile_showcase
from odcs_control.domain.compile import compile_contract
from odcs_control.domain.ingestion import (
    ContractSemanticError,
    dlt_data_type,
    parse_odcs_contract,
    project_dlt_resources,
)
from odcs_control.pipelines.retail_postgres import contracted_resources
from odcs_control.settings import (
    ConfigurationError,
    ContractLocation,
    find_repo_root,
    load_pipeline,
    load_policy,
)

ROOT = find_repo_root()
SOURCE = ROOT / "contracts/sources/retail_postgres/contract.odcs.yaml"
SHOWCASE = ROOT / "contracts/showcase/shopify_orders/contract.odcs.yaml"


def _write_contract(
    tmp_path: Path, source: Path = SOURCE, document: dict | None = None
) -> tuple[Path, dict]:
    shutil.copytree(ROOT / "config/policies", tmp_path / "config/policies")
    content = document or yaml.safe_load(source.read_text(encoding="utf-8"))
    path = tmp_path / "contract.odcs.yaml"
    path.write_text(yaml.safe_dump(content, sort_keys=False), encoding="utf-8")
    return path, content


def test_projection_defaults_and_maps_odcs_to_dlt(tmp_path: Path) -> None:
    path, document = _write_contract(tmp_path)
    customers = document["schema"][0]
    customers["physicalName"] = "customers_landing"
    customers["customProperties"] = [
        item
        for item in customers["customProperties"]
        if item["property"] != "ingestion.writeDisposition"
    ]
    customers["customProperties"].extend(
        [
            {"property": "ingestion.cursorColumn", "value": "updated_at"},
            {"property": "analytics.owner", "value": "data-platform"},
        ]
    )
    customers["properties"][1]["physicalName"] = "email_address"
    customers["properties"][1]["physicalType"] = "character varying"
    path.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")

    first = project_dlt_resources(path, tmp_path, ("customers_landing",))[0]
    second = project_dlt_resources(path, tmp_path, ("customers_landing",))[0]

    assert first == second
    assert first.name == "customers_landing"
    assert first.write_disposition == "append"
    assert first.policy_name == "controlled"
    assert first.cursor_column == "updated_at"
    assert first.schema_contract == {
        "tables": "freeze",
        "columns": "evolve",
        "data_type": "freeze",
    }
    columns = {column.name: column for column in first.columns}
    assert columns["customer_id"].data_type == "bigint"
    assert columns["customer_id"].primary_key is True
    assert columns["email_address"].data_type == "text"
    assert columns["updated_at"].data_type == "timestamp"
    assert columns["updated_at"].timezone is True


def test_projection_resolves_strict_central_policy(tmp_path: Path) -> None:
    path, document = _write_contract(tmp_path)
    for obj in document["schema"]:
        for item in obj["customProperties"]:
            if item["property"] == "ingestion.driftPolicy":
                item["value"] = "strict"
    path.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")

    resource = project_dlt_resources(path, tmp_path, ("customers",))[0]

    assert resource.schema_contract == {
        "tables": "freeze",
        "columns": "freeze",
        "data_type": "freeze",
    }


def test_unknown_schema_namespace_key_has_precise_diagnostic(tmp_path: Path) -> None:
    path, document = _write_contract(tmp_path)
    document["schema"][0]["customProperties"].append(
        {"property": "ingestion.driftPolcy", "value": "controlled"}
    )
    path.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")

    with pytest.raises(ContractSemanticError) as error:
        parse_odcs_contract(path, tmp_path)

    message = str(error.value)
    assert str(path) in message
    assert "schema object 'customers'" in message
    assert "ingestion.driftPolcy" in message


def test_unknown_property_namespace_key_has_precise_diagnostic(tmp_path: Path) -> None:
    path, document = _write_contract(tmp_path)
    document["schema"][0]["properties"][1]["customProperties"] = [
        {"property": "ingestion.driftOveride", "value": "freeze"}
    ]
    path.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")

    with pytest.raises(ContractSemanticError) as error:
        parse_odcs_contract(path, tmp_path)

    message = str(error.value)
    assert "schema object 'customers', property 'email'" in message
    assert "ingestion.driftOveride" in message


def test_unrelated_extension_namespaces_are_allowed(tmp_path: Path) -> None:
    path, document = _write_contract(tmp_path)
    document["schema"][0]["customProperties"].append(
        {"property": "analytics.owner", "value": "data-platform"}
    )
    document["schema"][0]["properties"][1]["customProperties"] = [
        {"property": "analytics.classification", "value": "private"}
    ]
    path.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")

    parsed = parse_odcs_contract(path, tmp_path)

    assert parsed.objects[0].logical_name == "customers"


def test_policy_must_exist_in_config(tmp_path: Path) -> None:
    path, document = _write_contract(tmp_path)
    for item in document["schema"][0]["customProperties"]:
        if item["property"] == "ingestion.driftPolicy":
            item["value"] = "missing"
    path.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")

    with pytest.raises(ContractSemanticError, match="unknown central policy 'missing'"):
        parse_odcs_contract(path, tmp_path)


@pytest.mark.parametrize("disposition", ["replace", "overwrite", "skip"])
def test_unsupported_or_destructive_write_disposition_is_rejected(
    tmp_path: Path, disposition: str
) -> None:
    path, document = _write_contract(tmp_path)
    for item in document["schema"][0]["customProperties"]:
        if item["property"] == "ingestion.writeDisposition":
            item["value"] = disposition
    path.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")

    with pytest.raises(ContractSemanticError, match="ingestion.writeDisposition"):
        parse_odcs_contract(path, tmp_path)


def test_cursor_must_reference_a_declared_property(tmp_path: Path) -> None:
    path, document = _write_contract(tmp_path)
    document["schema"][0]["customProperties"].append(
        {"property": "ingestion.cursorColumn", "value": "modified_at"}
    )
    path.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")

    with pytest.raises(ContractSemanticError, match="modified_at.*not declared"):
        parse_odcs_contract(path, tmp_path)


def test_data_vault_compilation_requires_complete_metadata(tmp_path: Path) -> None:
    path, document = _write_contract(tmp_path, SHOWCASE)
    document["schema"][0]["customProperties"] = [
        item for item in document["schema"][0]["customProperties"] if item["property"] != "dv.hub"
    ]
    path.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")

    with pytest.raises(ContractSemanticError, match="requires dv.hub"):
        compile_contract(path, root=tmp_path)


def test_legacy_data_vault_properties_are_rejected(tmp_path: Path) -> None:
    path, document = _write_contract(tmp_path, SHOWCASE)
    for item in document["schema"][0]["customProperties"]:
        if item["property"] == "dv.hub":
            item["property"] = "dvHub"
    path.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")

    with pytest.raises(ContractSemanticError, match="replace legacy Data Vault properties"):
        parse_odcs_contract(path, tmp_path, require_data_vault=True)


def test_data_vault_landing_cannot_merge(tmp_path: Path) -> None:
    path, document = _write_contract(tmp_path, SHOWCASE)
    for item in document["schema"][0]["customProperties"]:
        if item["property"] == "ingestion.writeDisposition":
            item["value"] = "merge"
    path.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")

    with pytest.raises(ContractSemanticError, match="raw landing requires"):
        parse_odcs_contract(path, tmp_path, require_data_vault=True)


def test_business_key_cannot_relax_drift_behavior(tmp_path: Path) -> None:
    path, document = _write_contract(tmp_path)
    document["schema"][0]["properties"][0]["customProperties"] = [
        {"property": "ingestion.driftOverride", "value": "evolve"}
    ]
    path.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")

    with pytest.raises(ContractSemanticError) as error:
        parse_odcs_contract(path, tmp_path)

    assert "property 'customer_id'" in str(error.value)
    assert "ingestion.driftOverride" in str(error.value)


def test_business_key_types_remain_frozen_if_central_policy_evolves(tmp_path: Path) -> None:
    path, document = _write_contract(tmp_path)
    policy_path = tmp_path / "config/policies/controlled.yaml"
    policy = yaml.safe_load(policy_path.read_text(encoding="utf-8"))
    policy["dlt_schema_contract"]["data_type"] = "evolve"
    policy_path.write_text(yaml.safe_dump(policy, sort_keys=False), encoding="utf-8")

    resource = project_dlt_resources(path, tmp_path, ("customers",))[0]

    assert resource.schema_contract["columns"] == "evolve"
    assert resource.schema_contract["data_type"] == "freeze"


def test_lint_runs_datacontract_and_semantic_validation(tmp_path: Path) -> None:
    path, document = _write_contract(tmp_path)
    document["schema"][0]["customProperties"].append(
        {"property": "ingestion.driftPolcy", "value": "controlled"}
    )
    path.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")
    location = ContractLocation(name="retail_source", path=path)
    external = CommandResult(("datacontract", "lint", str(path)), 0, "schema valid")

    with (
        patch(
            "odcs_control.application.check_contracts.contract_locations",
            return_value={"retail_source": location},
        ),
        patch("odcs_control.application.check_contracts.DataContractAdapter") as adapter,
    ):
        adapter.return_value.lint.return_value = external
        results = lint_contracts(root=tmp_path)

    adapter.return_value.lint.assert_called_once_with(location)
    assert results[0].returncode == 4
    assert "Semantic validation failed" in results[0].output
    assert "schema valid" in results[0].output
    assert "ingestion.driftPolcy" in results[0].output


def test_adapter_applies_only_supported_dlt_hints(tmp_path: Path) -> None:
    path = tmp_path / "contract.odcs.yaml"
    shutil.copy(SOURCE, path)
    shutil.copytree(ROOT / "config/policies", tmp_path / "config/policies")
    config = project_dlt_resources(path, tmp_path, ("customers",))[0]
    resource = Mock()

    apply_resource_config(resource, config)

    hints = resource.apply_hints.call_args.kwargs
    assert hints["table_name"] == "customers"
    assert hints["write_disposition"] == "append"
    assert hints["schema_contract"] == config.schema_contract
    assert hints["columns"]["customer_id"] == {
        "data_type": "bigint",
        "nullable": False,
        "primary_key": True,
        "description": "Stable customer business key.",
    }
    assert "drift_override" not in hints["columns"]["customer_id"]
    assert "incremental" not in hints


def test_schema_seeding_allows_reviewed_first_load_with_frozen_tables() -> None:
    pytest.importorskip("dlt")
    config = project_dlt_resources(SHOWCASE, ROOT, ("shopify_orders",))[0]

    schema = schema_from_resource_configs("shopify_orders", (config,))

    assert not schema.is_new_table("shopify_orders")
    assert schema.is_new_table("uncontracted")
    assert set(schema.tables["shopify_orders"]["columns"]) == {
        column.name for column in config.columns
    }


def test_curated_pipeline_uses_contract_policy_and_retains_cli_confirmation() -> None:
    pipeline = load_pipeline("retail_postgres", ROOT)

    resources = contracted_resources(pipeline, load_policy("controlled", ROOT))

    assert tuple(resource.name for resource in resources) == ("customers", "orders")
    assert all(resource.policy_name == "controlled" for resource in resources)
    with pytest.raises(ConfigurationError, match="does not match ODCS"):
        contracted_resources(pipeline, load_policy("strict", ROOT))


def test_showcase_compilation_validates_namespaced_metadata(tmp_path: Path) -> None:
    target = tmp_path / "contracts/showcase/shopify_orders"
    target.mkdir(parents=True)
    shutil.copy(SHOWCASE, target / "contract.odcs.yaml")
    shutil.copytree(ROOT / "config/policies", tmp_path / "config/policies")

    result = compile_showcase(root=tmp_path, environ={})

    assert result["contracts"] == ["shopify_orders"]
    assert result["stale"] == []


@pytest.mark.parametrize(
    ("logical", "physical", "expected"),
    [
        ("integer", "int4", "bigint"),
        ("number", "double precision", "double"),
        ("number", "numeric(12,2)", "decimal"),
        ("number", None, "decimal"),
        ("string", "uuid", "text"),
        ("object", "jsonb", "json"),
        ("bytes", "bytea", "binary"),
    ],
)
def test_dlt_type_mapping(logical: str, physical: str | None, expected: str) -> None:
    assert dlt_data_type(logical, physical) == expected


def test_unsupported_dlt_type_is_not_silently_mapped() -> None:
    with pytest.raises(ValueError, match="Unsupported ODCS type mapping"):
        dlt_data_type("string", "geography")
