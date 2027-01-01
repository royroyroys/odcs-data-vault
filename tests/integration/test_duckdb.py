"""Exercise real executables and persisted data, without touching a developer's demo."""

import csv
import json
import os
import re
import shutil
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

import duckdb
import pytest

from odcs_control.application.compile_contracts import compile_showcase
from odcs_control.application.inspect_warehouse import inspect_warehouse
from odcs_control.application.run_sandbox import run_sandbox
from odcs_control.application.workbench import ContractWorkbench
from odcs_control.settings import duckdb_path, find_repo_root


def _warehouse_fingerprint(root: Path) -> dict:
    """Identify the CLI warehouse so tests can prove the workbench left it untouched."""
    path = duckdb_path(root)
    wal = Path(f"{path}.wal")
    return {
        "path": str(path),
        "size": path.stat().st_size if path.exists() else None,
        "mtime_ns": path.stat().st_mtime_ns if path.exists() else None,
        "wal_size": wal.stat().st_size if wal.exists() else None,
    }


@pytest.fixture
def showcase(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = find_repo_root()
    for directory in ("config", "contracts", "sample_data", "dbt"):
        shutil.copytree(
            root / directory,
            tmp_path / directory,
            ignore=shutil.ignore_patterns("logs", "target", "dbt_packages", ".user.yml"),
        )
    compile_showcase(tmp_path)
    monkeypatch.setenv("DUCKDB_PATH", str(tmp_path / "test.duckdb"))
    monkeypatch.setenv("DATASET_PREFIX", "proof")
    return tmp_path


def test_append_history_and_contract_gate(showcase: Path) -> None:
    tmp_path = showcase
    database = tmp_path / "test.duckdb"
    env = os.environ.copy()

    def run(batch: str, *, quarantine: bool = False) -> dict:
        command = ["quarantine"] if quarantine else ["run", f"sample_data/{batch}"]
        process = subprocess.run(
            [
                sys.executable,
                "-m",
                "odcs_control.cli.main",
                "--format",
                "json",
                "sandbox",
                *command,
            ],
            cwd=tmp_path,
            env=env,
            text=True,
            capture_output=True,
        )
        expected = 4 if batch == "red" or quarantine else 0
        assert process.returncode == expected, process.stderr + process.stdout
        stages = json.loads(process.stdout)["stages"]
        assert stages["load"]["target"] == "duckdb"
        assert stages["contract_test"]["command"][1:4] == ["test", "--server", "duckdb"]
        assert stages["contract_test"]["contracts"] == [
            "shopify_orders",
            "pos_orders",
            "sap_material_cogs",
            "salesforce_customers",
        ]
        assert stages["load"]["transports"] == {
            "commerce_online": "rest_api",
            "commerce_pos": "json_fallback",
            "erp": "csv_batch",
            "crm": "ndjson_export",
        }
        if batch != "red":
            assert stages["contract_test"]["returncode"] == 0
            assert stages["dbt_build"]["command"][1:] == ["build", "--target", "duckdb"]
            assert stages["dbt_build"]["returncode"] == 0
            assert bool(stages["product_contract"]["returncode"]) == quarantine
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
            landed = tuple(
                db.sql(f"select count(*) from proof.{name}").fetchall()[0][0]
                for name in (
                    "shopify_orders",
                    "shopify_order_lines",
                    "pos_orders",
                    "pos_order_lines",
                    "sap_material_cogs",
                    "salesforce_customers",
                )
            )
            print(label, landed, counts)
            assert (
                landed
                == {
                    "green": (3, 5, 3, 3, 3, 2),
                    "replay": (6, 10, 6, 6, 6, 4),
                    "change": (9, 15, 9, 9, 9, 6),
                    "red": (11, 17, 12, 12, 11, 7),
                }[label]
            )
            return rows

    run("green")
    first = snapshot("green")
    before = database.stat().st_mtime_ns
    report = inspect_warehouse(showcase)
    assert len(report["landing"]) == 6 and sum(report["landing"].values()) == 19
    assert {item["field"]: item["present"] for item in report["drift"]} == {
        "customer_mobile": False,
        "pickup_store": True,
    }
    assert [line["order_line_id"] for line in report["lines"]] == [101, 102, 104, 105]
    assert [(row["lines"], row["sales"], row["margin"]) for row in report["totals"]] == [
        (2, 200, 110),
        (1, 50, 30),
        (1, 50, Decimal("17.50")),
        (4, 300, Decimal("157.50")),
    ]
    assert not report["violations"]
    assert database.stat().st_mtime_ns == before
    assert {name: len(rows) for name, rows in first.items()} == {
        "hub_customer": 6,
        "hub_order": 6,
        "hub_product": 7,
        "lnk_order_customer": 6,
        "lnk_order_line_product": 8,
        "lnk_customer_same_as": 4,
        "sat_customer_salesforce": 2,
        "sat_product_sap": 3,
        "sat_order_shopify": 3,
        "sat_order_line_shopify": 5,
        "sat_order_pos": 3,
        "sat_order_line_pos": 3,
        "sat_product_shopify": 3,
        "sat_product_pos": 2,
        "sat_customer_shopify": 2,
        "sat_customer_pos": 2,
        "commercial_margin": 4,
    }
    with duckdb.connect(str(database), read_only=True) as db:
        assert "agency_checkout_extension" in db.table("proof.shopify_orders").columns
        assert (
            "agency_checkout_extension" not in db.table("proof_staging.stg_shopify_orders").columns
        )
        salesforce_export = (tmp_path / "sample_data/green/salesforce_customers.ndjson").read_text()
        assert "customer_mobile" in salesforce_export
        assert "+61412345678" in salesforce_export
        assert "campaign_scratch" not in db.table("proof.salesforce_customers").columns
        assert "customer_mobile" not in db.table("proof.salesforce_customers").columns
        assert "pickup_store" in db.table("proof.pos_orders").columns
        assert "pickup_store" not in db.table("proof_staging.stg_pos_orders").columns
        assert db.sql(
            "select count(distinct order_hk) from proof_information_marts.commercial_margin "
            "where order_id = 5001"
        ).fetchall() == [(2,)]
        for hub, key, value, codes in [
            ("customer", "customer_bk", "1001", {"SHOP", "POS", "SFDC"}),
            ("order", "order_id", "5001", {"SHOP", "POS"}),
            ("product", "sku", "104829", {"SHOP", "POS", "SAP"}),
        ]:
            identities = db.sql(
                f"select {hub}_hk, _record_source from proof_raw_vault.hub_{hub} "
                f"where {key} = '{value}'"
            ).fetchall()
            assert {code for _, code in identities} == codes
            assert len({digest for digest, _ in identities}) == len(codes)
        # Exclude gift cards, cancellations, pending and fully refunded lines.
        assert db.sql(
            "select order_line_id, channel, loyalty_tier, net_merchandise_sales_ex_gst, "
            "landed_unit_cogs_aud, gross_margin_aud from proof_information_marts.commercial_margin "
            "order by order_line_id"
        ).fetchall() == [
            (101, "online", "Gold", 150, 35, 80),
            (102, "online", "Gold", 50, 20, 30),
            (104, "pos", "Silver", 50, Decimal("32.50"), Decimal("17.50")),
            (105, "pos", "Gold", 50, 20, 30),
        ]
    run("green")
    assert snapshot("replay") == first

    path = tmp_path / "sample_data/green/salesforce_customers.ndjson"
    customers = [json.loads(line) for line in path.read_text().splitlines()]
    customers[0]["loyalty_tier"] = "Platinum"
    path.write_text("".join(json.dumps(row) + "\n" for row in customers))
    run("green")
    changed = snapshot("change")
    sat = "sat_customer_salesforce"
    assert len(changed[sat]) == 3
    assert set(first[sat]) < set(changed[sat])
    with duckdb.connect(str(database), read_only=True) as db:
        assert db.sql(
            "select loyalty_tier from proof_raw_vault.sat_customer_salesforce "
            "where shopify_customer_ref = 1002 order by _load_id"
        ).fetchall() == [("Silver",), ("Platinum",)]
        assert db.sql(
            "select loyalty_tier from proof_information_marts.commercial_margin "
            "where order_line_id = 104"
        ).fetchall() == [("Platinum",)]
    for name in first.keys() - {sat, "commercial_margin"}:
        assert first[name] == changed[name]

    failed = run("red")
    assert failed["contract_test"]["returncode"] != 0
    # Rich may style individual tokens even when stdout is captured (e.g. in CI).
    plain = re.sub(r"\x1b\[[0-9;]*m", "", failed["contract_test"]["output"])
    errors = " ".join(plain.split())
    assert "custom_sql(shopify_order_lines) was 1, expected = 0" in errors
    assert "invalid_count(financial_status) was 1, expected = 0" in errors
    assert "dbt_build" not in failed and "product_contract" not in failed
    assert snapshot("red") == changed
    rejected = inspect_warehouse(showcase)
    assert rejected["violations"] and len(rejected["lines"]) == 4

    isolated = tmp_path / ".artifacts/quarantine_demo.duckdb"
    isolated.parent.mkdir(exist_ok=True)
    isolated.write_bytes(b"stale demo")
    path = tmp_path / "sample_data/green/shopify_order_lines.json"
    original = path.read_bytes()
    before = database.stat().st_mtime_ns
    failed = run("green", quarantine=True)
    assert "QUARANTINED" in failed["halted"] and "SEASONAL-NEW" in failed["halted"]
    assert "landed_unit_cogs_aud" in failed["product_contract"]["output"]
    assert path.read_bytes() == original
    assert database.stat().st_mtime_ns == before
    assert snapshot("red") == changed
    with duckdb.connect(str(isolated), read_only=True) as db:
        assert db.sql(
            "select order_line_id, gross_margin_aud "
            "from proof_information_marts.commercial_margin "
            "where landed_unit_cogs_aud is null"
        ).fetchall() == [(101, None)]


def test_quarantine_refuses_to_clear_the_active_warehouse(showcase: Path, monkeypatch) -> None:
    database = showcase / ".artifacts/quarantine_demo.duckdb"
    database.parent.mkdir(exist_ok=True)
    database.write_bytes(b"existing warehouse")
    monkeypatch.setenv("DUCKDB_PATH", str(database))
    with pytest.raises(ValueError, match="reserved quarantine demo file"):
        run_sandbox("sample_data/green", root=showcase, quarantine=True)
    assert database.read_bytes() == b"existing warehouse"


def test_conflicting_descriptors_partial_costs_and_duplicate_contacts_block_publication(
    showcase: Path,
) -> None:
    orders = showcase / "sample_data/green/pos_orders.json"
    receipts = json.loads(orders.read_text())
    receipts[0]["customer_segment"] = "guest"
    orders.write_text(json.dumps(receipts))
    costs = showcase / "sample_data/green/sap_material_cogs.csv"
    row = next(csv.DictReader(costs.read_text().splitlines()))
    row.update(matnr="104829", landed_unit_cogs_aud=0.0)
    with costs.open("w") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(row))
        writer.writeheader()
        writer.writerow(row)
    contacts = showcase / "sample_data/green/salesforce_customers.ndjson"
    rows = [json.loads(line) for line in contacts.read_text().splitlines()]
    rows[1].update(sf_contact_id=rows[0]["sf_contact_id"], email_sha256="not-a-digest")
    contacts.write_text("".join(json.dumps(row) + "\n" for row in rows))
    result = run_sandbox("sample_data/green", root=showcase)
    stages = result["stages"]
    assert result["status"] == "failed"
    assert "dbt_build" not in stages
    errors = re.sub(r"\x1b\[[0-9;]*m", "", stages["contract_test"]["output"])
    for field in ("matnr", "landed_unit_cogs_aud", "email_sha256"):
        assert f"invalid_count({field})" in errors
    assert "custom_sql(pos_orders)" in errors
    assert "custom_sql(salesforce_customers)" in errors
    # The CLI groups the centre coverage and padded SKU violations by metric.
    assert "2 checks: Actual custom_sql(sap_material_cogs)" in " ".join(errors.split())


def test_strict_erp_drift_is_rejected_by_dlt(showcase: Path) -> None:
    from dlt.pipeline.exceptions import PipelineStepFailed

    costs = showcase / "sample_data/green/sap_material_cogs.csv"
    header, *rows = costs.read_text().splitlines()
    costs.write_text("\n".join([header + ",unapproved_cost", *(row + ",99" for row in rows)]))
    with pytest.raises(PipelineStepFailed, match="unapproved_cost"):
        run_sandbox("sample_data/green", root=showcase)


def test_workbench_runs_real_scenarios_in_an_isolated_repository(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = find_repo_root()
    reviewed_contract = root / "contracts/sources/pos/contract.odcs.yaml"
    reviewed_model = root / "dbt/models/staging/stg_pos_orders.sql"
    before_files = (reviewed_contract.read_bytes(), reviewed_model.read_bytes())
    cli_database = tmp_path / "cli.duckdb"
    with duckdb.connect(str(cli_database)) as connection:
        connection.sql("create table marker as select 1 as kept")
    monkeypatch.setenv("DUCKDB_PATH", str(cli_database))
    monkeypatch.setenv("DATASET_PREFIX", "workbench_proof")
    before_warehouse = _warehouse_fingerprint(root)
    workbench = ContractWorkbench(root, "integration", workspace=tmp_path / "session")

    agreed = workbench.run_agreed_batch()
    assert agreed.status == "pass"
    assert sum(agreed.report["landing"].values()) == 19

    def pickup(report: dict) -> dict:
        return next(item for item in report["drift"] if item["field"] == "pickup_store")

    assert pickup(agreed.report)["present"] is False

    drift = workbench.introduce_unexpected_field()
    assert drift.status == "review"
    assert sum(drift.report["landing"].values()) == 38
    assert pickup(drift.report)["present"] is True
    with duckdb.connect(str(workbench.database), read_only=True) as connection:
        assert (
            "pickup_store" not in connection.table("workbench_proof_staging.stg_pos_orders").columns
        )

    approved = workbench.approve_field()
    assert approved.status == "pass"
    assert all("pickup_store" in diff for diff in approved.diffs.values())
    assert "pickup_store" in workbench.staging_path.read_text(encoding="utf-8")
    assert "pickup_store" in (workbench.evidence_dir / "pos_orders.html").read_text(
        encoding="utf-8"
    )
    with duckdb.connect(str(workbench.database), read_only=True) as connection:
        assert "pickup_store" in connection.table("workbench_proof_staging.stg_pos_orders").columns
        assert connection.sql(
            "select count(*) from workbench_proof_raw_vault.sat_order_pos"
        ).fetchall() == [(6,)]
        assert connection.sql(
            "select sum(gross_margin_aud) from workbench_proof_information_marts.commercial_margin"
        ).fetchall() == [(Decimal("157.50"),)]

    bad = workbench.send_bad_batch()
    assert bad.status == "stop"
    assert set(bad.stages) == {"source_gate"}
    loyalty = workbench.change_loyalty_tier()
    assert loyalty.status == "pass"
    assert [row["loyalty_tier"] for row in loyalty.history] == ["Silver", "Platinum"]
    quarantine = workbench.remove_product_cost()
    assert quarantine.status == "quarantine"
    assert not quarantine.stages["consumer_gate"].succeeded
    assert any(row["margin"] is None for row in quarantine.report["lines"])

    assert (reviewed_contract.read_bytes(), reviewed_model.read_bytes()) == before_files
    assert _warehouse_fingerprint(root) == before_warehouse
    with duckdb.connect(str(cli_database), read_only=True) as connection:
        assert connection.sql("select kept from marker").fetchall() == [(1,)]
