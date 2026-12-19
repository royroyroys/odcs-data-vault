# Drift scenarios

Each scenario contains `scenario.yaml`, `apply.sql` and `revert.sql`. Scenarios are allowed only in environments with `allow_scenarios: true`.

Use `apply` and `revert` for an interactive demonstration. Use `run` for an automated check that applies the change, evaluates drift and always reverts it.
