"""Exercise real executables and persisted data, without touching a developer's demo."""

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import duckdb

from odcs_control.application.compile_contracts import compile_showcase
from odcs_control.settings import find_repo_root


def test_append_history_and_contract_gate(tmp_path: Path) -> None:
    root = find_repo_root()
    for directory in ("config", "contracts", "sample_data", "dbt"):
        shutil.copytree(
            root / directory,
            tmp_path / directory,
            ignore=shutil.ignore_patterns("logs", "target", "dbt_packages", ".user.yml"),
        )
    compile_showcase(tmp_path)
    database = tmp_path / "test.duckdb"
    env = {**os.environ, "DUCKDB_PATH": str(database), "DATASET_PREFIX": "proof"}

    def run(batch: str) -> dict:
        process = subprocess.run(
            [
                sys.executable,
                "-m",
                "odcs_control.cli.main",
                "--format",
                "json",
                "sandbox",
                "run",
                f"sample_data/{batch}",
            ],
            cwd=tmp_path,
            env=env,
            text=True,
            capture_output=True,
        )
        assert process.returncode == (4 if batch == "red" else 0), process.stderr + process.stdout
        stages = json.loads(process.stdout)["stages"]
        assert stages["load"]["target"] == "duckdb"
        assert stages["contract_test"]["command"][1:4] == ["test", "--server", "duckdb"]
        if batch != "red":
            assert stages["dbt_build"]["command"][1:] == ["build", "--target", "duckdb"]
            assert stages["product_contract"]["returncode"] == 0
        return stages

    def snapshot(label: str) -> dict[str, list[tuple]]:
        with duckdb.connect(str(database), read_only=True) as db:
            tables = db.execute(
                "select table_schema, table_name from information_schema.tables "
                "where table_schema in ('proof_raw_vault', 'proof_information_marts')"
            ).fetchall()
            rows = {
                name: db.execute(f"select * from {schema}.{name} order by all").fetchall()
                for schema, name in tables
            }
            counts = {name: len(records) for name, records in rows.items()}
            landed = db.execute(
                "select (select count(*) from proof.customers), (select count(*) from proof.orders)"
            ).fetchone()
            print(label, landed, counts)
            assert (
                landed
                == {"green": (3, 3), "replay": (6, 6), "change": (9, 9), "red": (10, 11)}[label]
            )
            return rows

    run("green")
    first = snapshot("green")
    assert {name: len(rows) for name, rows in first.items()} == {
        "hub_customer": 3,
        "hub_order": 3,
        "link_customer_order": 3,
        "sat_customer_details": 3,
        "sat_order_details": 3,
        "customer_orders": 3,
    }
    run("green")
    assert snapshot("replay") == first

    path = tmp_path / "sample_data/green/customers.json"
    customers = json.loads(path.read_text())
    customers[0]["email"] = "changed@example.com"
    path.write_text(json.dumps(customers))
    run("green")
    changed = snapshot("change")
    sat = "sat_customer_details"
    assert len(changed[sat]) == 4
    assert set(first[sat]) < set(changed[sat])
    assert [row[2] for row in changed["customer_orders"] if row[1] == 1001] == [
        "changed@example.com",
        "changed@example.com",
    ]
    for name in first.keys() - {sat, "customer_orders"}:
        assert first[name] == changed[name]

    failed = run("red")
    assert failed["contract_test"]["returncode"] != 0
    # Rich may style individual tokens even when stdout is captured (e.g. in CI).
    plain = re.sub(r"\x1b\[[0-9;]*m", "", failed["contract_test"]["output"])
    errors = " ".join(plain.split())
    assert "custom_sql(orders) was 1, expected = 0" in errors
    assert "invalid_count(order_status) was 1, expected = 0" in errors
    assert "dbt_build" not in failed and "product_contract" not in failed
    assert snapshot("red") == changed
