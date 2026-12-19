from typer.testing import CliRunner

from odcs_control.cli.main import app

runner = CliRunner()


def test_config_validate() -> None:
    result = runner.invoke(app, ["config", "validate"])
    assert result.exit_code == 0, result.output
    assert "retail_postgres" in result.output


def test_scenario_list() -> None:
    result = runner.invoke(app, ["scenarios", "list"])
    assert result.exit_code == 0, result.output
    assert "additive-attribute" in result.output
    assert "business-key-change" in result.output


def test_json_output() -> None:
    result = runner.invoke(app, ["--format", "json", "config", "validate"])
    assert result.exit_code == 0, result.output
    assert '"pipelines": [' in result.output
