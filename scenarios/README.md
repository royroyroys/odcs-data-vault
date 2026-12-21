# Drift scenarios

These scenarios show what happens when a PostgreSQL checkout table changes shape. Each scenario contains `scenario.yaml`, `apply.sql`, and `revert.sql`. Scenarios run only in environments with `allow_scenarios: true`.

Use `apply` and `revert` for an interactive demonstration. Use `run` for an automated check that applies the change, evaluates drift, and always reverts it.

| Scenario | What changes | Expected decision |
| --- | --- | --- |
| `additive-attribute` | A nullable, uncontracted customer attribute appears | `controlled` reviews it, `strict` blocks it, `availability` discards the value |
| `incompatible-type` | A contracted string attribute changes to an integer | Every policy blocks it |
| `removed-attribute` | A contracted, non-key customer attribute disappears | Every policy blocks it |
| `business-key-change` | A contracted customer business key is renamed | Every policy blocks it |

See [compare decisions](../docs/demo-guide.md#compare-decisions) for the commands.
