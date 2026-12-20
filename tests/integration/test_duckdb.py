"""Exercise real executables and persisted data, without touching a developer's demo."""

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
from odcs_control.application.run_sandbox import run_sandbox
from odcs_control.settings import find_repo_root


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
        expected = 4 if batch == "red" or quarantine else 0
        assert process.returncode == expected, process.stderr + process.stdout
        stages = json.loads(process.stdout)["stages"]
        assert stages["load"]["target"] == "duckdb"
        assert stages["contract_test"]["command"][1:4] == ["test", "--server", "duckdb"]
        assert stages["contract_test"]["contracts"] == [
            "salesforce_customers",
            "sap_material_cogs",
            "shopify_orders",
        ]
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
                    "sap_material_cogs",
                    "salesforce_customers",
                )
            )
            print(label, landed, counts)
            assert (
                landed
                == {
                    "green": (6, 8, 3, 2),
                    "replay": (12, 16, 6, 4),
                    "change": (18, 24, 9, 6),
                    "red": (20, 26, 11, 7),
                }[label]
            )
            return rows

    run("green")
    first = snapshot("green")
    assert {name: len(rows) for name, rows in first.items()} == {
        "hub_customer": 4,
        "hub_order": 6,
        "hub_product": 5,
        "lnk_order_customer": 6,
        "lnk_order_product": 8,
        "sat_salesforce_customers": 2,
        "sat_sap_material_cogs": 3,
        "sat_shopify_orders": 6,
        "sat_shopify_order_lines": 8,
        "commercial_margin": 4,
    }
    with duckdb.connect(str(database), read_only=True) as db:
        assert "agency_checkout_extension" in db.table("proof.shopify_orders").columns
        assert (
            "agency_checkout_extension" not in db.table("proof_staging.stg_shopify_orders").columns
        )
        assert "campaign_scratch" not in db.table("proof.salesforce_customers").columns
        for hub, key, value, codes in [
            ("customer", "customer_bk", "1001", {"SHOP", "SFDC"}),
            ("product", "sku", "104829", {"SHOP", "SAP"}),
        ]:
            identities = db.sql(
                f"select {hub}_hk, _record_source from proof_raw_vault.hub_{hub} "
                f"where {key} = '{value}'"
            ).fetchall()
            assert {code for _, code in identities} == codes
            assert len({digest for digest, _ in identities}) == 2
        # Exclude gift cards, cancellations, pending and fully refunded lines.
        assert db.sql(
            "select order_line_id, channel, loyalty_tier, net_merchandise_sales_ex_gst, "
            "landed_unit_cogs_aud, net_margin_aud from proof_information_marts.commercial_margin "
            "order by order_line_id"
        ).fetchall() == [
            (101, "online", "Gold", 150, 35, 80),
            (102, "online", "Gold", 50, 20, 30),
            (104, "pos", "Silver", 50, Decimal("32.50"), Decimal("17.50")),
            (105, "pos", "Gold", 50, 20, 30),
        ]
    run("green")
    assert snapshot("replay") == first

    path = tmp_path / "sample_data/green/salesforce_customers.json"
    customers = json.loads(path.read_text())
    customers[0]["loyalty_tier"] = "Platinum"
    path.write_text(json.dumps(customers))
    run("green")
    changed = snapshot("change")
    sat = "sat_salesforce_customers"
    assert len(changed[sat]) == 3
    assert set(first[sat]) < set(changed[sat])
    with duckdb.connect(str(database), read_only=True) as db:
        assert db.sql(
            "select loyalty_tier from proof_raw_vault.sat_salesforce_customers "
            "where shopify_customer_ref = 1002 order by _load_id"
        ).fetchall() == [("Silver",), ("Platinum",)]
        assert db.sql(
            "select loyalty_tier from proof_information_marts.commercial_margin "
            "where customer_id = 1002"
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

    # Isolate the post-build gate from rejected landing history.
    database = tmp_path / "unmapped.duckdb"
    env["DUCKDB_PATH"] = str(database)
    path = tmp_path / "sample_data/green/shopify_order_lines.json"
    lines = json.loads(path.read_text())
    lines[0]["sku"] = "SEASONAL-NEW"
    path.write_text(json.dumps(lines))
    failed = run("green", quarantine=True)
    assert "QUARANTINED" in failed["halted"]
    assert "landed_unit_cogs_aud" in failed["product_contract"]["output"]
    with duckdb.connect(str(database), read_only=True) as db:
        assert db.sql(
            "select order_line_id, net_margin_aud from proof_information_marts.commercial_margin "
            "where landed_unit_cogs_aud is null"
        ).fetchall() == [(101, None)]


def test_partial_costs_and_duplicate_contacts_block_publication(showcase: Path) -> None:
    costs = showcase / "sample_data/green/sap_material_cogs.json"
    row = json.loads(costs.read_text())[0]
    row.update(matnr="104829", landed_unit_cogs_aud=0.0)
    costs.write_text(json.dumps([row]))
    contacts = showcase / "sample_data/green/salesforce_customers.json"
    rows = json.loads(contacts.read_text())
    rows[1].update(sf_contact_id=rows[0]["sf_contact_id"], email_sha256="not-a-digest")
    contacts.write_text(json.dumps(rows))
    result = run_sandbox("sample_data/green", root=showcase)
    stages = result["stages"]
    assert result["status"] == "failed"
    assert "dbt_build" not in stages
    errors = re.sub(r"\x1b\[[0-9;]*m", "", stages["contract_test"]["output"])
    for field in ("matnr", "landed_unit_cogs_aud", "email_sha256"):
        assert f"invalid_count({field})" in errors
    assert "custom_sql(salesforce_customers)" in errors
    # The CLI groups the centre coverage and padded SKU violations by metric.
    assert "2 checks: Actual custom_sql(sap_material_cogs)" in " ".join(errors.split())


def test_strict_erp_drift_is_rejected_by_dlt(showcase: Path) -> None:
    from dlt.pipeline.exceptions import PipelineStepFailed

    costs = showcase / "sample_data/green/sap_material_cogs.json"
    rows = json.loads(costs.read_text())
    rows[0]["unapproved_cost"] = 99.0
    costs.write_text(json.dumps(rows))
    with pytest.raises(PipelineStepFailed, match="unapproved_cost"):
        run_sandbox("sample_data/green", root=showcase)
