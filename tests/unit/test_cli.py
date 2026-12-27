import json
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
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


@pytest.mark.parametrize(
    ("pipeline", "failure", "stages"),
    [
        ((), None, ["raw", "products"]),
        (("retail_postgres",), None, ["source", "raw", "products"]),
        ((), "raw", ["raw"]),
        (("retail_postgres",), "raw", ["source", "raw"]),
    ],
)
def test_verify_all_json_reports_only_executed_stages(
    pipeline: tuple[str, ...], failure: str | None, stages: list[str]
) -> None:
    module = "odcs_control.application.verify_alignment"
    calls = []

    def check(stage: str) -> CommandResult:
        calls.append(stage)
        return CommandResult(("test", stage), 7 if stage == failure else 0, stage)

    with (
        patch(f"{module}.verify_source", side_effect=lambda *_: check("source")),
        patch(f"{module}.verify_raw", side_effect=lambda *_: check("raw")),
        patch(f"{module}.verify_products", side_effect=lambda *_: check("products")),
    ):
        code, output, error = invoke("--format", "json", "verify", "all", *pipeline)
    assert code == (4 if failure else 0), error
    assert calls == stages
    assert json.loads(output) == {
        "results": [
            {
                "command": ["test", stage],
                "returncode": 7 if stage == failure else 0,
                "output": stage,
            }
            for stage in stages
        ]
    }


def test_single_result_json_keeps_command_fields_at_top_level() -> None:
    result = CommandResult(("test",), 0, "passed")
    with (
        patch("odcs_control.application.verify_alignment.verify_raw", return_value=result),
        patch("odcs_control.application.check_contracts.lint_contracts", return_value=[result]),
    ):
        for args in (("verify", "raw"), ("contracts", "lint", "--contract", "orders")):
            code, output, error = invoke("--format", "json", *args)
            assert code == 0, error
            assert json.loads(output) == {"command": ["test"], "returncode": 0, "output": "passed"}


def test_lint_json_keeps_all_results_after_failure() -> None:
    results = [CommandResult(("lint", "a"), 2, "invalid"), CommandResult(("lint", "b"), 0, "ok")]
    with patch("odcs_control.application.check_contracts.lint_contracts", return_value=results):
        code, output, error = invoke("--format", "json", "contracts", "lint")
        assert invoke("contracts", "lint") == (4, "invalid\nok\n", "")
    assert code == 4, error
    assert json.loads(output) == {
        "results": [
            {"command": ["lint", "a"], "returncode": 2, "output": "invalid"},
            {"command": ["lint", "b"], "returncode": 0, "output": "ok"},
        ]
    }


@pytest.mark.parametrize("returncode", [0, 1])
def test_export_html_reports_catalogue_path_only_on_success(returncode: int) -> None:
    result = CommandResult(("export",), returncode, "details")
    with patch(
        "odcs_control.application.check_contracts.export_contracts_html", return_value=[result]
    ):
        code, output, error = invoke("--format", "json", "contracts", "export-html")
        text = invoke("contracts", "export-html")
    assert code == (4 if returncode else 0), error
    document = json.loads(output)
    assert document["results"] == [
        {"command": ["export"], "returncode": returncode, "output": "details"}
    ]
    if returncode:
        assert "catalogue_path" not in document
        assert text == (4, "details\n", "")
    else:
        assert document["catalogue_path"] == ".artifacts/contract-catalog/"
        assert text == (0, "details\nHTML catalogue written to .artifacts/contract-catalog/\n", "")


def test_version_json_and_text() -> None:
    code, output, error = invoke("--format", "json", "version")
    assert code == 0, error
    assert json.loads(output) == {"version": __version__}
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
