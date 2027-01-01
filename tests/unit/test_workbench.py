from __future__ import annotations

import asyncio
import hashlib
import threading
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from odcs_control.adapters.datacontract_adapter import CommandResult, DataContractAdapter
from odcs_control.application.compile_contracts import compile_showcase
from odcs_control.application.workbench import FIELD, ContractWorkbench, WorkbenchResult
from odcs_control.settings import find_repo_root
from odcs_control.ui import main as workbench_ui


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_scratch_approval_generates_real_diffs_without_touching_reviewed_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = find_repo_root()
    reviewed_contract = root / "contracts/sources/pos/contract.odcs.yaml"
    reviewed_model = root / "dbt/models/staging/stg_pos_orders.sql"
    before_hashes = {_digest(reviewed_contract), _digest(reviewed_model)}
    workbench = ContractWorkbench(root, "unit", workspace=tmp_path / "session")
    workbench.state = "drift"
    assert FIELD not in workbench.agreement_excerpt()

    def export(_adapter: DataContractAdapter, contract: Any, output: Path) -> CommandResult:
        field = FIELD if FIELD in contract.path.read_text(encoding="utf-8") else "approved fields"
        output.write_text(f"<html><body><p>{field}</p></body></html>", encoding="utf-8")
        return CommandResult(("datacontract", "export"), 0, "exported")

    monkeypatch.setattr(DataContractAdapter, "export_html", export)
    report = {
        "dataset": "odcs_demo",
        "landing": {},
        "totals": [{"channel": None, "loyalty_tier": None, "sales": 300, "margin": 157.5}],
        "lines": None,
    }
    stages = {
        "source_gate": CommandResult(("test",), 0, "pass"),
        "dbt_build": CommandResult(("dbt",), 0, "pass"),
        "consumer_gate": CommandResult(("test",), 0, "pass"),
    }
    monkeypatch.setattr(
        workbench,
        "_run_batch",
        lambda _payloads: SimpleNamespace(published=True, stages=stages, report=report),
    )
    monkeypatch.setattr(workbench, "_projection_has_field", lambda: True)
    monkeypatch.setattr(workbench, "_landing_values", lambda: ("MEL-014",))
    monkeypatch.setattr(workbench, "_satellite_versions", lambda: 6)

    result = workbench.approve_field()

    assert result.status == "pass"
    assert workbench.state == "approved"
    assert FIELD in workbench.agreement_excerpt()
    assert set(result.diffs) == {
        "ODCS contract",
        "Generated dbt SQL",
        "Technical documentation",
        "Infrastructure metadata",
    }
    assert all(FIELD in text for text in result.diffs.values())
    assert (workbench.evidence_dir / "pos_orders.html").is_file()
    assert {_digest(reviewed_contract), _digest(reviewed_model)} == before_hashes
    assert FIELD not in reviewed_contract.read_text(encoding="utf-8")

    generated = workbench.staging_path.read_bytes()
    assert compile_showcase(workbench.root)["written"] == []
    assert workbench.staging_path.read_bytes() == generated
    workbench.reset()
    assert FIELD not in workbench.contract_path.read_text(encoding="utf-8")
    assert not (workbench.evidence_dir / "pos_orders.html").exists()
    assert {_digest(reviewed_contract), _digest(reviewed_model)} == before_hashes


def test_workbench_workspace_cannot_contain_the_reviewed_repository(tmp_path: Path) -> None:
    root = find_repo_root()
    with pytest.raises(ValueError, match="must not contain"):
        ContractWorkbench(root, workspace=root.parent)
    with pytest.raises(ValueError, match="must not contain"):
        ContractWorkbench(root, workspace=root)


class _Element:
    def __init__(self, value: object = None) -> None:
        self.value = value
        self.enabled = True

    def __enter__(self):
        return self

    def __exit__(self, *_args: object) -> None:
        pass

    def classes(self, *_args: object):
        return self

    def props(self, *_args: object):
        return self

    def disable(self) -> None:
        self.enabled = False


class _Refreshable:
    def __init__(self, function: Any) -> None:
        self.function = function

    def __call__(self) -> None:
        self.function()

    def refresh(self) -> None:
        self.function()


class _FakeUI:
    def __init__(self) -> None:
        self.buttons: dict[str, Any] = {}
        self.codes: list[str] = []

    def refreshable(self, function: Any) -> _Refreshable:
        return _Refreshable(function)

    def button(self, label: str, *, on_click: Any) -> _Element:
        self.buttons[label] = on_click
        return _Element(label)

    def code(self, text: str, **_kwargs: object) -> _Element:
        self.codes.append(text)
        return _Element(text)

    def __getattr__(self, _name: str):
        return lambda *args, **kwargs: _Element(args[0] if args else None)


def test_workbench_actions_run_outside_the_browser_event_loop() -> None:
    ui = _FakeUI()
    started = threading.Event()
    release = threading.Event()
    worker_threads: list[int] = []
    result = WorkbenchResult(
        scenario="agreed",
        status="pass",
        headline="Passed",
        detail="Real result",
        facts=(("Source gate", "PASS"),),
        report={"lines": None},
        stages={"source_gate": CommandResult(("test",), 0, "OK")},
    )
    workbench: Any = SimpleNamespace(state="ready")

    def agreed() -> WorkbenchResult:
        worker_threads.append(threading.get_ident())
        started.set()
        assert release.wait(5)
        workbench.state = "agreed"
        return result

    workbench.run_agreed_batch = agreed
    workbench.introduce_unexpected_field = lambda: result
    workbench.approve_field = lambda: result
    workbench.send_bad_batch = lambda: result
    workbench.change_loyalty_tier = lambda: result
    workbench.remove_product_cost = lambda: result
    workbench.reset = lambda: None
    workbench.agreement_excerpt = lambda: "apiVersion: v3.2.0\n"
    workbench.proposal = lambda: "- name: pickup_store\n"

    workbench_ui._workbench(ui, workbench, "/evidence")

    async def exercise() -> None:
        task = asyncio.create_task(ui.buttons["01  Run the baseline batch"](None))
        for _ in range(100):
            if started.is_set():
                break
            await asyncio.sleep(0.01)
        assert started.is_set()
        assert not task.done()
        release.set()
        await asyncio.wait_for(task, timeout=5)

    try:
        asyncio.run(exercise())
    finally:
        release.set()
    assert worker_threads != [threading.get_ident()]
    assert workbench.state == "agreed"
    assert "02  Introduce an unexpected field" in ui.buttons
    assert any("apiVersion: v3.2.0" in code for code in ui.codes)
