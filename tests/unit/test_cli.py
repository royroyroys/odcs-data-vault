import json
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from unittest.mock import patch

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
        ("order_id=9002", "financial_status", "afterpay_auth_hold"),
        ("order_line_id=901", "discount_amount_aud", 1100),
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
