import json
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO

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
