from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

from odcs_control.adapters.datacontract_adapter import DataContractAdapter
from odcs_control.settings import ContractLocation


def _contract(tmp_path: Path) -> ContractLocation:
    path = tmp_path / "contract.odcs.yaml"
    path.touch()
    return ContractLocation(name="demo", path=path)


def _run_mock(returncode: int = 0):
    completed = subprocess.CompletedProcess(("datacontract",), returncode, "ok", "")
    return (
        patch(
            "odcs_control.adapters.datacontract_adapter.subprocess.run",
            return_value=completed,
        ),
    )


def test_test_supports_check_categories(tmp_path: Path) -> None:
    contract = _contract(tmp_path)
    (mock,) = _run_mock()
    with mock as run:
        result = DataContractAdapter(executable="datacontract").test(
            contract, "bigquery", checks="properties"
        )

    assert result.succeeded
    assert run.call_args.args[0] == (
        "datacontract",
        "test",
        "--server",
        "bigquery",
        "--checks",
        "properties",
        str(contract.path),
    )


def test_export_html_creates_catalog_directory(tmp_path: Path) -> None:
    contract = _contract(tmp_path)
    output = tmp_path / "nested" / "catalog" / "demo.html"
    (mock,) = _run_mock()
    with mock as run:
        result = DataContractAdapter(executable="datacontract").export_html(contract, output)

    assert result.succeeded
    assert output.parent.is_dir()
    assert run.call_args.args[0] == (
        "datacontract",
        "export",
        "html",
        str(contract.path),
        "--output",
        str(output),
    )


def test_landing_gate_rejects_rules_filtered_out_by_dimension(tmp_path: Path) -> None:
    shutil.copytree("config", tmp_path / "config")
    path = tmp_path / "contracts/showcase/shopify_orders/contract.odcs.yaml"
    path.parent.mkdir(parents=True)
    source = Path("contracts/showcase/shopify_orders/contract.odcs.yaml")
    path.write_text(source.read_text().replace("        dimension: accuracy\n", ""))
    contract = ContractLocation(name="shopify_orders", path=path)
    with pytest.raises(ValueError, match="landing quality rules require a dimension"):
        DataContractAdapter().test(contract, "duckdb", landing=True)
