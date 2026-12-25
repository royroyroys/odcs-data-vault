from __future__ import annotations

import asyncio
import hashlib
import re
import threading
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import duckdb
import pytest

from odcs_control.adapters.datacontract_adapter import CommandResult
from odcs_control.application.preview import load_samples
from odcs_control.application.ui_sandbox import (
    SANDBOX_DATASET,
    DriftOutcome,
    check_payloads,
    load_source_policy,
    reset_sandbox,
    sandbox_database,
    warehouse_fingerprint,
)
from odcs_control.domain.compile import CompiledColumn, CompiledContract, CompiledTable
from odcs_control.settings import find_repo_root
from odcs_control.ui import main as dashboard


def _policy_hashes() -> dict[str, str]:
    root = find_repo_root()
    return {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted((root / "config" / "policies").glob("*.yaml"))
    }


def _plain(output: str) -> str:
    return " ".join(re.sub(r"\x1b\[[0-9;]*m", "", output).split())


def test_sandbox_path_never_resolves_to_the_cli_warehouse(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = find_repo_root()
    warehouse = tmp_path / "warehouse.duckdb"
    monkeypatch.setenv("DUCKDB_PATH", str(warehouse))
    path = sandbox_database(root, session_id="session-a")
    assert path != warehouse.resolve()
    assert path.name == "session-a.duckdb"
    assert path.parent == (root / ".artifacts" / "ui_sandbox").resolve()
    with pytest.raises(RuntimeError, match="CLI warehouse"):
        reset_sandbox(warehouse, root)


def test_reset_surfaces_dlt_state_cleanup_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    database = tmp_path / "ui.duckdb"
    (tmp_path / "ui_dlt").mkdir()

    def fail(_path: Path) -> None:
        raise PermissionError("cannot clean up dlt state")

    monkeypatch.setattr("odcs_control.application.ui_sandbox.shutil.rmtree", fail)
    with pytest.raises(PermissionError, match="cannot clean up dlt state"):
        reset_sandbox(database, find_repo_root())


def test_ui_sandbox_uses_real_datacontract_without_touching_cli_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pytest.importorskip("dlt")
    root = find_repo_root()
    warehouse = tmp_path / "cli-warehouse.duckdb"
    with duckdb.connect(str(warehouse)) as connection:
        connection.sql("create table marker as select 1 as kept")
    monkeypatch.setenv("DUCKDB_PATH", str(warehouse))
    before_warehouse = warehouse_fingerprint(root)
    before_policies = _policy_hashes()
    _, samples = load_samples()
    database = tmp_path / "ui_sandbox.duckdb"

    green = check_payloads(samples["green"], root, database)
    red = check_payloads(samples["red"], root, database)
    repaired = deepcopy(samples["red"])
    repaired["shopify_orders"][1]["financial_status"] = "paid"
    still_red = check_payloads(repaired, root, database)
    repaired["shopify_order_lines"][0]["discount_amount_aud"] = 15
    fixed = check_payloads(repaired, root, database)

    assert green.succeeded, green.output
    assert green.command[0].endswith("datacontract") or green.command[0] == "datacontract"
    assert "test" in green.command
    assert not red.succeeded
    red_errors = _plain(red.output)
    assert "invalid_count(financial_status) was 1, expected = 0" in red_errors
    assert "custom_sql(shopify_order_lines) was 1, expected = 0" in red_errors
    assert not still_red.succeeded
    assert "custom_sql(shopify_order_lines) was 1, expected = 0" in _plain(still_red.output)
    assert fixed.succeeded, fixed.output
    assert warehouse_fingerprint(root) == before_warehouse
    assert _policy_hashes() == before_policies
    with duckdb.connect(str(warehouse), read_only=True) as connection:
        assert connection.sql("select kept from marker").fetchall() == [(1,)]
    with duckdb.connect(str(database), read_only=True) as connection:
        assert connection.sql(
            f"select financial_status from {SANDBOX_DATASET}.shopify_orders where order_id = 9002"
        ).fetchall() == [("paid",)]


def test_pos_drift_policies_execute_real_dlt_loads(tmp_path: Path) -> None:
    pytest.importorskip("dlt")
    _, samples = load_samples()
    database = tmp_path / "ui_sandbox.duckdb"
    root = find_repo_root()

    def run(policy: str):
        return load_source_policy(
            samples["green"], policy, "commerce_pos", "pos_orders", "pickup_store", root, database
        )

    controlled = run("controlled")
    strict = run("strict")
    availability = run("availability")

    assert controlled.succeeded
    assert controlled.action == "review"
    assert "pickup_store" in controlled.columns
    assert controlled.values == ("MEL-014",)
    assert not strict.succeeded
    assert strict.action == "block"
    assert "pickup_store" in strict.detail
    assert "Pending packages" not in strict.detail
    assert availability.succeeded
    assert availability.action == "discard"
    assert "pickup_store" not in availability.columns
    assert availability.values == ()


def test_pos_policy_surfaces_unrelated_load_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pytest.importorskip("dlt")
    _, samples = load_samples()

    def fail(*args: object, **kwargs: object) -> None:
        raise RuntimeError("destination unavailable")

    monkeypatch.setattr("odcs_control.application.ui_sandbox._load_append_only", fail)
    with pytest.raises(RuntimeError, match="destination unavailable"):
        load_source_policy(
            samples["green"],
            "controlled",
            "commerce_pos",
            "pos_orders",
            "pickup_store",
            find_repo_root(),
            tmp_path / "ui.duckdb",
        )


def test_drift_experiment_uses_registered_source_tables(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pytest.importorskip("dlt")
    from odcs_control.application import ui_sandbox

    source = SimpleNamespace(feeds={"orders": "shipments"}, contract=Path("contract.yaml"))
    monkeypatch.setattr(
        ui_sandbox,
        "showcase_settings",
        lambda _root: SimpleNamespace(sources={"logistics": source}),
    )
    monkeypatch.setattr(
        ui_sandbox,
        "compile_contract",
        lambda *_args, **_kwargs: SimpleNamespace(
            tables=[SimpleNamespace(name="shipments", columns=[SimpleNamespace(name="id")])]
        ),
    )
    monkeypatch.setattr(ui_sandbox, "_load_append_only", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(
        ui_sandbox, "_landing_field", lambda *_args: (("id", "new_field"), ("value",))
    )
    result = load_source_policy(
        {"shipments": [{"id": 1, "new_field": "value"}]},
        "controlled",
        "logistics",
        "shipments",
        "new_field",
        find_repo_root(),
        tmp_path / "ui.duckdb",
    )
    assert result.action == "review"
    assert result.values == ("value",)

    monkeypatch.setattr(ui_sandbox, "_landing_field", lambda *_args: (("id",), ()))
    with pytest.raises(RuntimeError, match="identifier normalisation"):
        load_source_policy(
            {"shipments": [{"id": 1, "new_field": "value"}]},
            "controlled",
            "logistics",
            "shipments",
            "new_field",
            find_repo_root(),
            tmp_path / "ui.duckdb",
        )


def test_repair_fields_follow_contract_metadata_without_exposing_restricted_values() -> None:
    contract = CompiledContract(
        name="example",
        domain="example",
        dataset="example",
        tables=(
            CompiledTable(
                name="shipments",
                description="",
                business_keys=("id",),
                record_source="SHIP",
                columns=(
                    CompiledColumn(
                        name="id", type="BIGINT", mode="REQUIRED", logical_type="integer"
                    ),
                    CompiledColumn(
                        name="status",
                        type="VARCHAR",
                        mode="REQUIRED",
                        logical_type="string",
                        allowed_values=("ready",),
                    ),
                    CompiledColumn(
                        name="restricted",
                        type="VARCHAR",
                        mode="REQUIRED",
                        logical_type="string",
                        allowed_values=("valid",),
                        restricted=True,
                    ),
                ),
            ),
        ),
    )
    rows = {"shipments": [{"id": 42, "status": "invalid", "restricted": "private"}]}
    ui = MagicMock()

    dashboard._repair_fields(ui, contract, rows)

    ui.input.assert_called_once_with("shipments (id=42) / status")
    ui.input.return_value.bind_value.assert_called_once_with(rows["shipments"][0], "status")
    assert "private" not in repr(ui.label.call_args_list)


def test_sandbox_check_runs_outside_event_loop(monkeypatch: pytest.MonkeyPatch) -> None:
    class Element:
        def __init__(self, value: object = None) -> None:
            self.value = value
            self.enabled = True

        def __enter__(self):
            return self

        def __exit__(self, *args: object) -> None:
            pass

        def classes(self, *_args: object):
            return self

        def props(self, *_args: object):
            return self

        def enable(self) -> None:
            self.enabled = True

        def disable(self) -> None:
            self.enabled = False

    class Refreshable:
        def __init__(self, function):
            self.function = function

        def __call__(self) -> None:
            self.function()

        def refresh(self) -> None:
            self.function()

    class FakeUI:
        def __init__(self) -> None:
            self.callback = None
            self.buttons = {}

        def refreshable(self, function):
            return Refreshable(function)

        def timer(self, _interval, callback, *, once):
            assert once
            self.callback = callback

        def toggle(self, _options, *, value, on_change):
            return Element(value)

        def button(self, label, *, on_click):
            self.buttons[label] = on_click
            return Element()

        def __getattr__(self, _name):
            return lambda *args, **kwargs: Element()

    ui = FakeUI()
    contract = CompiledContract(name="example", domain="example", dataset="example", tables=())
    samples = {"green": {}, "red": {}}
    registry = SimpleNamespace(
        sources={},
        consumer=SimpleNamespace(
            platform="Product", owner="Team", product_contract=Path("product/contract.yaml")
        ),
    )
    monkeypatch.setattr(dashboard, "showcase_settings", lambda: registry)
    monkeypatch.setattr(dashboard, "load_samples", lambda: (contract, samples))
    monkeypatch.setattr(dashboard, "find_repo_root", lambda: Path("."))
    monkeypatch.setattr(dashboard, "sandbox_database", lambda *_args, **_kwargs: Path("scratch"))
    started = threading.Event()
    release = threading.Event()
    worker_thread: list[int] = []

    def check(*_args):
        worker_thread.append(threading.get_ident())
        started.set()
        assert release.wait(5)
        return CommandResult(("datacontract",), 0, "OK")

    monkeypatch.setattr(dashboard, "check_payloads", check)
    dashboard._preview(ui)

    async def exercise() -> None:
        assert ui.callback is not None
        task = asyncio.create_task(ui.callback())
        second = None
        try:
            for _ in range(100):
                if started.is_set():
                    break
                await asyncio.sleep(0.01)
            assert started.is_set()
            assert not task.done()
            assert worker_thread != [threading.get_ident()]
            second = asyncio.create_task(ui.buttons["Recheck batch"]())
            await asyncio.sleep(0.01)
            assert len(worker_thread) == 1
        finally:
            release.set()
            await asyncio.wait_for(task, timeout=5)
            if second is not None:
                await asyncio.wait_for(second, timeout=5)
        assert len(worker_thread) == 2

    asyncio.run(exercise())


def test_drift_experiment_keeps_registered_source_role_after_warehouse_plan(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Element:
        def __init__(self, value: object = None) -> None:
            self.value = value

        def __enter__(self):
            return self

        def __exit__(self, *args: object) -> None:
            pass

        def classes(self, *_args: object):
            return self

        def props(self, *_args: object):
            return self

        def enable(self) -> None:
            pass

        def disable(self) -> None:
            pass

        def bind_value(self, *_args: object):
            return self

    class Refreshable:
        def __init__(self, function):
            self.function = function

        def __call__(self) -> None:
            self.function()

        def refresh(self) -> None:
            self.function()

    class FakeUI:
        def __init__(self) -> None:
            self.callback = None
            self.labels: list[str] = []

        def refreshable(self, function):
            return Refreshable(function)

        def timer(self, _interval, callback, *, once):
            assert once
            self.callback = callback

        def toggle(self, _options, *, value, on_change):
            return Element(value)

        def select(self, _options, *, value, on_change):
            return Element(value)

        def button(self, _label, *, on_click):
            return Element()

        def label(self, text: object = ""):
            self.labels.append(str(text))
            return Element()

        def __getattr__(self, _name):
            return lambda *args, **kwargs: Element()

    ui = FakeUI()
    captured: dict[str, object] = {}

    def load_policy(payloads, policy, source_role, table, field, root, database):
        captured.update(policy=policy, source_role=source_role, table=table, field=field)
        return DriftOutcome(
            policy=policy,
            succeeded=True,
            action="review",
            columns=(field,),
            values=("MEL-014",),
            detail=f"{field} landed for review.",
        )

    monkeypatch.setattr(dashboard, "load_source_policy", load_policy)
    monkeypatch.setattr(
        dashboard,
        "check_payloads",
        lambda *_args, **_kwargs: CommandResult(("datacontract",), 0, "OK"),
    )
    dashboard._preview(ui)

    async def exercise() -> None:
        assert ui.callback is not None
        await ui.callback()

    asyncio.run(exercise())
    assert captured["source_role"] == "commerce_pos"
    assert captured["table"] == "pos_orders"
    assert captured["field"] == "pickup_store"
    assert "Drift experiment failed: Unknown source: Relationship" not in ui.labels
    assert "Last experiment: controlled → review" in ui.labels
