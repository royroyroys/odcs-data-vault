from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from odcs_control.adapters.postgres_adapter import execute_sql_script
from odcs_control.application.plan_drift import plan_drift
from odcs_control.settings import (
    ConfigurationError,
    find_repo_root,
    load_environment,
    load_pipeline,
    source_connection_url,
)


class ScenarioError(RuntimeError):
    pass


def scenario_names(root: Path | None = None) -> list[str]:
    root = root or find_repo_root()
    return sorted(path.parent.name for path in (root / "scenarios").glob("*/scenario.yaml"))


def apply_scenario(
    name: str, environment_name: str = "local", root: Path | None = None
) -> dict[str, str]:
    return _execute(name, "apply.sql", environment_name, root)


def revert_scenario(
    name: str, environment_name: str = "local", root: Path | None = None
) -> dict[str, str]:
    return _execute(name, "revert.sql", environment_name, root)


def reset_scenarios(environment_name: str = "local", root: Path | None = None) -> dict[str, str]:
    root = root or find_repo_root()
    environment = load_environment(environment_name, root)
    _guard(environment.allow_scenarios, environment_name)
    pipeline = load_pipeline("retail_postgres", root)
    url = source_connection_url(pipeline)
    execute_sql_script(url, "DROP SCHEMA IF EXISTS retail CASCADE;")
    for fixture in sorted((root / "fixtures" / "postgres").glob("*.sql")):
        execute_sql_script(url, fixture.read_text(encoding="utf-8"))
    return {"status": "reset", "environment": environment_name}


def run_scenario(
    name: str,
    policy_name: str = "controlled",
    environment_name: str = "local",
    root: Path | None = None,
) -> dict[str, Any]:
    root = root or find_repo_root()
    definition = _definition(name, root)
    try:
        apply_scenario(name, environment_name, root)
        plan = plan_drift("retail_postgres", environment_name, policy_name, root)
        expected_action = definition.get("expected_actions", {}).get(policy_name)
        actual_actions = sorted({decision.action.value for decision in plan.decisions})
        passed = expected_action in actual_actions if expected_action else not plan.decisions
        return {
            "scenario": name,
            "policy": policy_name,
            "passed": passed,
            "expected_action": expected_action,
            "actual_actions": actual_actions,
            "drift_run_id": plan.record.run_id,
        }
    finally:
        revert_scenario(name, environment_name, root)


def _execute(name: str, filename: str, environment_name: str, root: Path | None) -> dict[str, str]:
    root = root or find_repo_root()
    environment = load_environment(environment_name, root)
    _guard(environment.allow_scenarios, environment_name)
    _definition(name, root)
    script = root / "scenarios" / name / filename
    if not script.is_file():
        raise ConfigurationError(f"Scenario script not found: {script}")
    pipeline = load_pipeline("retail_postgres", root)
    execute_sql_script(source_connection_url(pipeline), script.read_text(encoding="utf-8"))
    return {"status": filename.removesuffix(".sql"), "scenario": name}


def _definition(name: str, root: Path) -> dict[str, Any]:
    if name not in scenario_names(root):
        available = ", ".join(scenario_names(root))
        raise ScenarioError(f"Unknown scenario {name!r}. Available: {available}")
    path = root / "scenarios" / name / "scenario.yaml"
    content = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(content, dict) or content.get("name") != name:
        raise ConfigurationError(f"Invalid scenario definition: {path}")
    return content


def _guard(allowed: bool, environment_name: str) -> None:
    if not allowed:
        raise ScenarioError(f"Scenarios are disabled for environment {environment_name!r}")
