from pathlib import Path

import pytest

from odcs_control.settings import (
    ConfigurationError,
    find_repo_root,
    load_pipeline,
    showcase_settings,
    validate_repository,
)


def test_repository_configuration_is_valid() -> None:
    result = validate_repository()
    assert result["pipelines"] == ["retail_postgres"]
    assert result["policies"] == ["availability", "controlled", "strict"]
    assert result["contracts"] == [
        "commercial_margin",
        "customer_orders",
        "pos_orders",
        "retail_source",
        "salesforce_customers",
        "sap_material_cogs",
        "shopify_orders",
    ]


def test_pipeline_uses_aliased_source_schema() -> None:
    pipeline = load_pipeline("retail_postgres")
    assert pipeline.source.source_schema == "retail"
    assert pipeline.source.tables == ("customers", "orders")


def test_duplicate_table_selection_is_rejected(tmp_path: Path) -> None:
    pipeline_dir = tmp_path / "config" / "pipelines"
    pipeline_dir.mkdir(parents=True)
    (pipeline_dir / "duplicate.yaml").write_text(
        """
name: duplicate
source:
  connection_url_env: SOURCE_URL
  schema: retail
  tables: [customers, customers]
contract:
  name: retail_source
  path: contract.odcs.yaml
  postgres_server: postgres
  bigquery_server: bigquery
destination:
  dataset: retail_raw
dbt:
  project_dir: dbt
  product_contract: product.odcs.yaml
  product_server: bigquery
""".strip(),
        encoding="utf-8",
    )
    with pytest.raises(ConfigurationError, match="duplicate source tables"):
        load_pipeline("duplicate", tmp_path)


def test_repository_root_is_discovered() -> None:
    root = find_repo_root()
    assert (root / "pyproject.toml").is_file()


def test_landing_table_cannot_redirect_fixture_lookup(tmp_path: Path) -> None:
    registry = Path("config/showcase.yaml")
    (tmp_path / "config").mkdir()
    (tmp_path / registry).write_text(
        registry.read_text().replace("costs: sap_material_cogs", "costs: ../other")
    )
    with pytest.raises(ConfigurationError, match="feeds.costs"):
        showcase_settings(tmp_path)
