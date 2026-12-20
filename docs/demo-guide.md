# What if checkout changes?

Patchwork Co.'s Digital Commerce team adds a loyalty tier. Can Data Platform keep loading sales without promising a new column to Finance & Merchandising?

## Start the disposable source

Use [uv and Docker Compose](local-development.md#prerequisites) from the repository root. This exercise changes only the synthetic PostgreSQL fixture; use a fresh shell and keep port 5432 free.

```bash
uv sync --extra pipeline
set -a; . ./.env.example; set +a
make source-up
uv run odcs-control drift scan retail_postgres
```

Expect `decisions: []`: the selected tables match the [source contract](../contracts/sources/retail_postgres/contract.odcs.yaml).

## Compare decisions

```bash
uv run odcs-control scenarios run additive-attribute --policy controlled
uv run odcs-control scenarios run additive-attribute --policy strict
uv run odcs-control scenarios run business-key-change
```

| Checkout change | `actual_actions` | Why |
| --- | --- | --- |
| Add `loyalty_tier` under `controlled` | `review` | Landing can accept it. The [mart](../dataform/definitions/information_marts/customer_orders.sqlx) still selects only approved fields. |
| Same change under `strict` | `block` | The new field needs approval before loading. |
| Rename `customer_id` under `controlled` | `block`, `review` | The old key disappears and a new field appears. Orders could lose their connection to customer history. |

`passed: true` means the scenario got the expected decision, **not** that a load ran. Each `run` reverts its SQL change. Neither the scenario nor the [policy](drift-policies.md) rewrites ODCS.

## Inspect and clean up

Open **Recent runs** in `make ui`, or replace `RUN_ID` with a `drift_run_id`:

```bash
uv run odcs-control drift explain RUN_ID
make source-down
```

In the last report, look for `yes` in the **Review** column for `customer_id`. [Changing that key](contract-governance.md#change-process) requires a plan for existing links and history.
