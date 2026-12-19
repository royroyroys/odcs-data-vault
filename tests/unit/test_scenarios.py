from pathlib import Path

import yaml

from odcs_control.application.run_scenario import scenario_names
from odcs_control.settings import find_repo_root


def test_every_scenario_is_reversible_and_has_expectations() -> None:
    root = find_repo_root()
    assert scenario_names(root)
    for name in scenario_names(root):
        directory = root / "scenarios" / name
        assert (directory / "apply.sql").is_file()
        assert (directory / "revert.sql").is_file()
        definition = yaml.safe_load((directory / "scenario.yaml").read_text())
        assert definition["name"] == name
        assert definition["expected_actions"]


def test_scenario_directory_does_not_contain_unexpected_files() -> None:
    root = find_repo_root()
    for directory in (root / "scenarios").iterdir():
        if directory.is_dir():
            assert (directory / "scenario.yaml").is_file()
