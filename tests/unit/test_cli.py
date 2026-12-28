import json
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import pytest

from odcs_control import __version__
from odcs_control.adapters.datacontract_adapter import CommandResult
from odcs_control.cli.main import main


def invoke(*arguments: str) -> tuple[int, str, str]:
    stdout = StringIO()
    stderr = StringIO()
    with redirect_stdout(stdout), redirect_stderr(stderr):
        exit_code = main(arguments)
    return exit_code, stdout.getvalue(), stderr.getvalue()


def test_config_validate() -> None:
    exit_code, output, _ = invoke("config", "validate")
    assert exit_code == 0, output
    assert "retail_postgres" in output


def test_preview_compares_real_batches_without_cloud_configuration(monkeypatch) -> None:
    monkeypatch.delenv("GCP_PROJECT", raising=False)
    monkeypatch.delenv("GCP_PROJECT_ID", raising=False)
    exit_code, output, error = invoke("--format", "json", "sandbox", "preview")
    assert exit_code == 0, error
    preview = json.loads(output)
    samples = preview["samples"]
    assert preview["consumer"] == "commercial_analytics"
    assert {role: source["pattern"] for role, source in preview["sources"].items()} == {
        "commerce_online": "rest_api",
        "commerce_pos": "postgres_sql",
        "erp": "csv_batch",
        "crm": "ndjson_export",
    }
    assert "sat_customer_shopify" in preview["warehouse_plan"]["shopify_orders"]
    assert "lnk_order_customer" in preview["warehouse_plan"]["shopify_orders"]
    assert samples["green"] == {"decision": "PASS", "rows": 19, "violations": []}
    assert samples["red"]["decision"] == "STOP"
    assert [
        (issue["key"], issue["field"], issue["value"]) for issue in samples["red"]["violations"]
    ] == [
        ("order_id=9002", "financial_status", "captured"),
        ("order_line_id=901", "discount_amount_aud", 50),
    ]


def test_scenario_list() -> None:
    exit_code, output, _ = invoke("scenarios", "list")
    assert exit_code == 0, output
    assert "additive-attribute" in output
    assert "business-key-change" in output


def test_json_output() -> None:
    exit_code, output, _ = invoke("--format", "json", "config", "validate")
    assert exit_code == 0, output
    assert json.loads(output)["pipelines"] == ["retail_postgres"]


def test_inspect_does_not_create_a_missing_warehouse(tmp_path: Path, monkeypatch) -> None:
    database = tmp_path / "absent.duckdb"
    monkeypatch.setenv("DUCKDB_PATH", str(database))
    code, _, error = invoke("sandbox", "inspect")
    assert code == 1
    assert "make demo-pass" in error
    assert not database.exists()


def test_inspect_red_only_explains_missing_mart(tmp_path: Path, monkeypatch) -> None:
    import duckdb

    database = tmp_path / "red.duckdb"
    monkeypatch.setenv("DUCKDB_PATH", str(database))
    monkeypatch.setenv("DATASET_PREFIX", "example")
    with duckdb.connect(str(database)) as db:
        db.sql("create schema example")
        db.sql(
            "create table example.shopify_order_lines as "
            "select 50 as discount_amount_aud, 45 as gross_line_total_aud"
        )
    code, text, _ = invoke("sandbox", "inspect")
    assert code == 0
    assert "dbt was skipped" in text and "Not built" in text
    assert "customer_mobile: absent" not in text


@pytest.mark.parametrize(
    ("pipeline", "failure", "expected"),
    [
        ((), None, ["raw", "products"]),
        ((), "raw", ["raw"]),
        (("retail_postgres",), None, ["source", "raw", "products"]),
        (("retail_postgres",), "raw", ["source", "raw"]),
    ],
)
def test_verify_all_json_reports_only_executed_stages(
    pipeline: tuple[str, ...], failure: str | None, expected: list[str]
) -> None:
    def result(stage: str) -> CommandResult:
        return CommandResult(("test", stage), 1 if stage == failure else 0, stage)

    with (
        patch(
            "odcs_control.application.verify_alignment.verify_source", return_value=result("source")
        ),
        patch("odcs_control.application.verify_alignment.verify_raw", return_value=result("raw")),
        patch(
            "odcs_control.application.verify_alignment.verify_products",
            return_value=result("products"),
        ) as products,
    ):
        code, output, _ = invoke("--format", "json", "verify", "all", *pipeline)

    assert code == (4 if failure else 0)
    results = json.loads(output)["results"]
    assert [item["output"] for item in results] == expected
    assert results[-1]["returncode"] == (1 if failure else 0)
    assert products.called == ("products" in expected)


def test_lint_json_distinguishes_all_contracts_from_a_named_contract() -> None:
    first = CommandResult(("lint", "one"), 0, "ok")
    second = CommandResult(("lint", "two"), 1, "invalid")
    with patch(
        "odcs_control.application.check_contracts.lint_contracts",
        side_effect=[[first, second], [first]],
    ):
        code, output, _ = invoke("--format", "json", "contracts", "lint")
        assert code == 4
        assert [item["output"] for item in json.loads(output)["results"]] == ["ok", "invalid"]
        code, output, _ = invoke("--format", "json", "contracts", "lint", "--contract", "one")
        assert code == 0
        assert json.loads(output) == {"command": ["lint", "one"], "returncode": 0, "output": "ok"}


def test_export_json_includes_catalogue_only_on_success_and_preserves_text() -> None:
    ok = CommandResult(("export",), 0, "done")
    error = CommandResult(("export",), 1, "failed")
    with patch(
        "odcs_control.application.check_contracts.export_contracts_html",
        side_effect=[[ok], [ok, error], [ok]],
    ):
        code, output, _ = invoke("--format", "json", "contracts", "export-html")
        assert code == 0
        assert json.loads(output) == {
            "results": [{"command": ["export"], "returncode": 0, "output": "done"}],
            "catalog_dir": ".artifacts/contract-catalog",
        }
        code, output, _ = invoke("--format", "json", "contracts", "export-html")
        assert code == 4
        report = json.loads(output)
        assert "catalog_dir" not in report
        assert [item["output"] for item in report["results"]] == ["done", "failed"]
        code, output, _ = invoke("contracts", "export-html")
        assert code == 0
        assert output == "done\nHTML catalogue written to .artifacts/contract-catalog/\n"


def test_version_respects_output_format() -> None:
    assert json.loads(invoke("--format", "json", "version")[1]) == {"version": __version__}
    assert invoke("version") == (0, f"{__version__}\n", "")


def test_unknown_contract_is_a_controlled_error() -> None:
    exit_code, _, error = invoke("contracts", "lint", "--contract", "unknown")
    assert exit_code == 1
    assert "Unknown configuration name: unknown" in error


def test_no_arguments_shows_help() -> None:
    exit_code, output, _ = invoke()
    assert exit_code == 0
    assert "Coordinate ODCS contracts" in output


def test_warehouse_commands_route_by_target_without_running_cloud_clients() -> None:
    success = CommandResult(("test",), 0, "passed")
    for command, service, function, result in (
        ("transform run", "run_transformation", "run_transformation", success),
        ("transform compile", "run_transformation", "run_transformation", success),
        ("verify products", "verify_alignment", "verify_products", success),
        ("verify raw", "verify_alignment", "verify_raw", success),
        ("pipeline run retail_postgres", "run_pipeline", "run_pipeline", {}),
        ("ingest run retail_postgres", "run_ingestion", "run_ingestion", {}),
    ):
        with patch(f"odcs_control.application.{service}.{function}", return_value=result) as call:
            for target, options in (("duckdb", []), ("bigquery", ["--target", "bigquery"])):
                assert invoke(*command.split(), *options)[0] == 0
                args, kwargs = call.call_args
                assert kwargs.get("target", args[-1]) == target
