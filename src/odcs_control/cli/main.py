from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from collections.abc import Callable, Sequence
from dataclasses import asdict
from typing import TYPE_CHECKING, Any

from odcs_control import __version__

if TYPE_CHECKING:
    from pathlib import Path

    from odcs_control.adapters.datacontract_adapter import CommandResult


def _emit(args: argparse.Namespace, content: Any) -> None:
    if args.output_format == "text" and isinstance(content, str):
        print(content)
    else:
        print(json.dumps(content, indent=2, default=str))


def _finish_result(
    args: argparse.Namespace, result: CommandResult, *, failure_code: int = 4
) -> int:
    _emit(args, asdict(result) if args.output_format == "json" else result.output)
    return 0 if result.succeeded else failure_code


def _finish_results(
    args: argparse.Namespace, results: Sequence[CommandResult], *, catalog_dir: Path | None = None
) -> int:
    failed = any(not result.succeeded for result in results)
    if args.output_format == "json":
        report: dict[str, Any] = {"results": [asdict(result) for result in results]}
        if catalog_dir is not None and not failed:
            report["catalog_dir"] = catalog_dir.as_posix()
        _emit(args, report)
    else:
        for result in results:
            print(result.output)
        if catalog_dir is not None and not failed:
            print(f"HTML catalogue written to {catalog_dir.as_posix()}/")
    return 4 if failed else 0


def _version(args: argparse.Namespace) -> int:
    _emit(args, {"version": __version__} if args.output_format == "json" else __version__)
    return 0


def _doctor(args: argparse.Namespace) -> int:
    from odcs_control.settings import load_pipeline, validate_repository

    repository = validate_repository()
    pipeline = load_pipeline("retail_postgres")
    source_url = os.environ.get(pipeline.source.connection_url_env)
    _emit(
        args,
        {
            "environment": args.environment,
            "checks": {
                "repository": "ok",
                "source_url": "configured" if source_url else "missing",
                "gcp_project": (
                    "configured"
                    if os.environ.get("GCP_PROJECT") or os.environ.get("GCP_PROJECT_ID")
                    else "not configured"
                ),
            },
            "executables": {
                name: shutil.which(name) or "not found"
                for name in ("datacontract", "dlt", "dbt", "tofu", "docker")
            },
            "repository": repository,
        },
    )
    return 0


def _config_validate(args: argparse.Namespace) -> int:
    from odcs_control.settings import validate_repository

    _emit(args, validate_repository())
    return 0


def _config_show(args: argparse.Namespace) -> int:
    from odcs_control.settings import find_repo_root, validate_repository

    root = find_repo_root()
    _emit(args, {"root": str(root), **validate_repository(root)})
    return 0


def _contracts(args: argparse.Namespace) -> int:
    from odcs_control.application.check_contracts import (
        CATALOG_DIR,
        compare_contract,
        export_contracts_html,
        lint_contracts,
        test_contract,
    )

    if args.action == "export-html":
        return _finish_results(args, export_contracts_html(), catalog_dir=CATALOG_DIR)

    if args.action == "compile":
        from odcs_control.application.compile_contracts import compile_showcase

        compiled = compile_showcase(check=args.check)
        _emit(args, compiled)
        return 4 if args.check and compiled["stale"] else 0

    if args.action == "lint":
        results = lint_contracts(args.contract)
        if not args.contract:
            return _finish_results(args, results)
        (result,) = results
    elif args.action == "test":
        result = test_contract(args.contract, args.server, args.checks)
    else:
        result = compare_contract(args.contract, args.against, args.action == "breaking")
    return _finish_result(args, result)


def _drift(args: argparse.Namespace) -> int:
    if args.action == "explain":
        from odcs_control.application.inspect_run import read_drift_report

        _emit(args, read_drift_report(args.run_id, args.environment))
        return 0

    from odcs_control.application.plan_drift import plan_drift

    plan = plan_drift(args.pipeline, args.environment, args.policy)
    _emit(
        args,
        {
            "run_id": plan.record.run_id,
            "status": plan.record.status,
            "blocked": plan.blocked,
            "report": str(plan.report_path),
            "decisions": [decision.as_dict() for decision in plan.decisions],
        },
    )
    if plan.blocked:
        return 4
    return 3 if plan.review_required else 0


def _ingest(args: argparse.Namespace) -> int:
    from odcs_control.application.run_ingestion import run_ingestion

    _emit(args, run_ingestion(args.pipeline, args.policy, args.environment, target=args.target))
    return 0


def _pipeline(args: argparse.Namespace) -> int:
    from odcs_control.application.run_pipeline import run_pipeline

    _emit(args, run_pipeline(args.pipeline, args.policy, args.environment, target=args.target))
    return 0


def _transform(args: argparse.Namespace) -> int:
    from odcs_control.application.run_transformation import run_transformation

    result = run_transformation(
        args.pipeline, compile_only=args.action == "compile", target=args.target
    )
    return _finish_result(args, result, failure_code=5)


def _verify(args: argparse.Namespace) -> int:
    from odcs_control.application.verify_alignment import (
        verify_products,
        verify_raw,
        verify_source,
    )

    results = []
    if args.action == "source" or (args.action == "all" and args.pipeline):
        results.append(verify_source(args.pipeline or "retail_postgres"))
    for action, verify in (("raw", verify_raw), ("products", verify_products)):
        if results and not results[-1].succeeded:
            break
        if args.action in (action, "all"):
            results.append(verify(args.pipeline, args.target))
    if args.action == "all":
        return _finish_results(args, results)
    (result,) = results
    return _finish_result(args, result)


def _scenarios(args: argparse.Namespace) -> int:
    from odcs_control.application.run_scenario import (
        apply_scenario,
        reset_scenarios,
        revert_scenario,
        run_scenario,
        scenario_names,
    )

    if args.action == "list":
        result: Any = {"scenarios": scenario_names()}
    elif args.action == "apply":
        result = apply_scenario(args.name, args.environment)
    elif args.action == "revert":
        result = revert_scenario(args.name, args.environment)
    elif args.action == "reset":
        result = reset_scenarios(args.environment)
    else:
        result = run_scenario(args.name, args.policy, args.environment)
    _emit(args, result)
    return 1 if args.action == "run" and not result["passed"] else 0


def _runs(args: argparse.Namespace) -> int:
    from odcs_control.application.inspect_run import list_runs, show_run

    content = (
        {"runs": list_runs(args.environment)}
        if args.action == "list"
        else show_run(args.run_id, args.environment)
    )
    _emit(args, content)
    return 0


def _ui(args: argparse.Namespace) -> int:
    try:
        from odcs_control.ui.main import serve_dashboard
    except ImportError as exc:
        raise RuntimeError("NiceGUI requires the UI extra: uv sync --extra ui") from exc
    serve_dashboard(args.environment, host=args.host, port=args.port)
    return 0


def _inspect(args: argparse.Namespace) -> int:
    from odcs_control.application.inspect_warehouse import inspect_warehouse

    report = inspect_warehouse()
    if args.output_format == "json":
        _emit(args, report)
        return 0

    counts = report["landing"]
    print(f"DuckDB: {report['database']}")
    print(f"\nLanding · {report['dataset']}")
    for table, count in counts.items():
        print(f"  {table:<30} {count if count is not None else 'not loaded'}")
    if None in counts.values():
        print("Incomplete Landing. Run `make demo-pass` with the selected dataset.")
    else:
        print(f"  Total: {sum(counts.values())} rows")
    print("\nDrift evidence")
    for item in report["drift"]:
        state = "present" if item["present"] else "absent"
        print(f"  {item['table']}.{item['field']}: {state} ({item['policy']})")

    print(f"\nConsumer Mart · {report['mart']}")
    if report["violations"]:
        print("  Landing violation: " + "; ".join(report["violations"]))
        print("  In the red demo, dbt was skipped. Any mart rows are from a previous build.")
    if report["lines"] is None:
        print("  Not built. A failed Landing check stops the pipeline before dbt.")
        return 0

    def money(value: Any) -> str:
        return f"A${value:,.2f}" if value is not None else "missing"

    if any(row["margin"] is None for row in report["lines"]):
        print("  Missing margin: treat this Consumer Mart as untrusted. Do not publish.")
    print("  Line   SKU             Channel    Loyalty       Net sales   Gross margin")
    for row in report["lines"]:
        print(
            f"  {row['order_line_id']:<6} {row['sku']:<15} {row['channel']:<10} "
            f"{row['loyalty_tier']:<12} {money(row['sales']):>10} {money(row['margin']):>14}"
        )
    print("\n  Totals by channel / loyalty tier")
    for row in report["totals"]:
        group = f"{row['channel']} / {row['loyalty_tier']}" if row["channel"] else "Total"
        unit = "line" if row["lines"] == 1 else "lines"
        print(
            f"  {group:<24} {row['lines']:>3} {unit:<5}   "
            f"{money(row['sales']):>10} net sales   {money(row['margin']):>10} gross margin"
        )
    return 0


def _sandbox(args: argparse.Namespace) -> int:
    from odcs_control.application.run_sandbox import run_sandbox

    if args.action == "quarantine":
        result = run_sandbox("sample_data/green", quarantine=True)
    else:
        result = run_sandbox(args.payload_dir, target=args.target, postgres=args.postgres)
    if args.output_format == "json":
        _emit(args, result)
    else:
        stages = result["stages"]
        load = stages["load"]
        print("Transports: " + ", ".join(f"{r}={p}" for r, p in load["transports"].items()))
        if "database" in load:
            print(f"Isolated DuckDB: {load['database']} · line 101 → SEASONAL-NEW")
        print(f"dlt appended {', '.join(load['tables'])} to {load['target']}:{load['dataset']}")
        for name in ("contract_test", "dbt_build", "product_contract"):
            if name not in stages:
                break
            stage = stages[name]
            status = "FAIL" if stage["returncode"] else "PASS"
            print(f"{name}: {status}")
            output = stage["output"]
            if stage["returncode"]:
                print(output[output.index("🔴") :] if output.count("🔴") == 1 else output)
            elif name == "contract_test":
                print("Verified: " + ", ".join(stage["contracts"]))
            elif output:
                print(output.splitlines()[-1])
        if "halted" in stages:
            print(stages["halted"])
    return 0 if result["status"] == "succeeded" else 4


def _preview(args: argparse.Namespace) -> int:
    from odcs_control.application.preview import load_samples, preview_violations
    from odcs_control.settings import showcase_settings

    contract, samples = load_samples()
    registry = showcase_settings()
    sources = {
        role: {
            "platform": source.platform,
            "owner": source.owner,
            "pattern": source.transport.pattern,
            "policy": source.drift_policy,
            "collision_code": source.collision_code,
            "feeds": source.feeds,
        }
        for role, source in registry.sources.items()
    }
    results = {}
    lines = [f"{contract.name} | Local preview: selected field rules only"]
    for name, payloads in samples.items():
        issues = preview_violations(contract, payloads)
        decision = "STOP" if issues else "PASS"
        rows = sum(map(len, payloads.values()))
        results[name] = {
            "decision": decision,
            "rows": rows,
            "violations": [asdict(issue) for issue in issues],
        }
        lines.append(f"{name:6} {rows} rows  {decision}")
        for issue in issues:
            lines.append(
                f"  {issue.table} ({issue.key}): {issue.field}={issue.value!r}; "
                f"expected {issue.expected}"
            )
    plan = {
        table.name: [
            name
            for name in (
                table.dv_hub,
                table.related_hub,
                table.dv_satellite,
                table.descriptor_satellite,
                table.dv_link,
            )
            if name
        ]
        for table in contract.tables
    }
    if args.output_format == "json":
        _emit(
            args,
            {
                "contract": contract.name,
                "sources": sources,
                "consumer": registry.consumer.role,
                "samples": results,
                "warehouse_plan": plan,
            },
        )
    else:
        for role, binding in sources.items():
            lines.append(f"{role}: {binding['platform']} via {binding['pattern']}")
        lines.append("Warehouse plan (no data loaded):")
        for table in contract.tables:
            lines.append(
                f"  {table.name} ({table.record_source}, {table.drift_policy}) -> "
                f"{', '.join(plan[table.name])}"
            )
        print("\n".join(lines))
    return 0


def _command(
    commands: Any,
    name: str,
    handler: Callable[[argparse.Namespace], int],
    help_text: str,
) -> argparse.ArgumentParser:
    parser = commands.add_parser(name, help=help_text)
    parser.set_defaults(handler=handler, parser=parser)
    return parser


def _group(commands: Any, name: str, help_text: str) -> Any:
    parser = commands.add_parser(name, help=help_text)
    parser.set_defaults(parser=parser)
    return parser.add_subparsers(dest="action", metavar="ACTION")


def _target(command: argparse.ArgumentParser) -> None:
    command.add_argument("--target", choices=("duckdb", "bigquery"), default="duckdb")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="odcs-control",
        description="Coordinate ODCS contracts, dlt ingestion, dbt and alignment checks.",
    )
    parser.set_defaults(parser=parser)
    parser.add_argument(
        "--env", dest="environment", default="local", help="Configuration environment"
    )
    parser.add_argument(
        "--format",
        dest="output_format",
        choices=("text", "json"),
        default="text",
        help="Output format",
    )
    commands = parser.add_subparsers(dest="command", metavar="COMMAND")
    _command(commands, "version", _version, "Show the control-plane version")
    _command(commands, "doctor", _doctor, "Check configuration, credentials and executables")

    group = _group(commands, "config", "Inspect repository configuration")
    _command(group, "validate", _config_validate, "Validate repository configuration")
    _command(group, "show", _config_show, "Show repository configuration")

    group = _group(commands, "contracts", "Lint, test and compare ODCS contracts")
    command = _command(group, "lint", _contracts, "Lint registered contracts")
    command.add_argument("--contract")
    command = _command(group, "compile", _contracts, "Compile showcase contracts")
    command.add_argument("--check", action="store_true", help="Fail if outputs are stale")
    _command(group, "export-html", _contracts, "Export contracts as a static HTML catalogue")
    for action in ("test", "changelog", "breaking"):
        command = _command(group, action, _contracts, f"Run contract {action}")
        command.add_argument("--contract", required=True)
        if action == "test":
            command.add_argument("--server", required=True)
            command.add_argument(
                "--checks",
                help="Check categories, such as properties",
            )
        else:
            command.add_argument("--against", required=True)

    group = _group(commands, "drift", "Inspect and explain schema drift")
    command = _command(group, "scan", _drift, "Scan selected source tables")
    command.add_argument("pipeline")
    command.add_argument("--policy", default="controlled")
    command = _command(group, "explain", _drift, "Show a drift report")
    command.add_argument("run_id")

    for name, handler, help_text in (
        ("ingest", _ingest, "Run dlt ingestion"),
        ("pipeline", _pipeline, "Run the coordinated pipeline"),
    ):
        group = _group(commands, name, help_text)
        command = _command(group, "run", handler, help_text)
        _target(command)
        command.add_argument("pipeline")
        command.add_argument("--policy", default="controlled")

    group = _group(commands, "transform", "Compile or execute dbt")
    for action in ("compile", "run"):
        command = _command(group, action, _transform, f"{action.title()} dbt models")
        command.add_argument("--pipeline", help="Select a curated pipeline or the showcase")
        _target(command)

    group = _group(commands, "verify", "Verify source, raw and consumer contracts")
    for action in ("source", "raw", "products", "all"):
        command = _command(group, action, _verify, f"Verify {action} contracts")
        _target(command)
        command.add_argument(
            "pipeline", nargs="?", help="Curated pipeline (default: showcase for warehouse checks)"
        )

    group = _group(commands, "scenarios", "Run reversible local drift scenarios")
    _command(group, "list", _scenarios, "List scenarios")
    _command(group, "reset", _scenarios, "Reset all source scenarios")
    for action in ("apply", "revert", "run"):
        command = _command(group, action, _scenarios, f"{action.title()} a scenario")
        command.add_argument("name")
        if action == "run":
            command.add_argument("--policy", default="controlled")

    group = _group(commands, "sandbox", "Run the green/red showcase demo")
    _command(group, "preview", _preview, "Compare sample batches locally without loading data")
    _command(group, "inspect", _inspect, "Read local Landing and Consumer Mart results")
    _command(group, "quarantine", _sandbox, "Run the isolated missing-cost Consumer Mart demo")
    command = _command(group, "run", _sandbox, "Load payloads, gate, then transform")
    _target(command)
    command.add_argument("payload_dir", help="Scenario directory of registered local fixtures")
    command.add_argument(
        "--postgres",
        action="store_true",
        help="Read registered SQL feeds from local PostgreSQL; use JSON snapshots by default",
    )

    group = _group(commands, "runs", "Inspect local run evidence")
    _command(group, "list", _runs, "List runs")
    command = _command(group, "show", _runs, "Show a run")
    command.add_argument("run_id")

    group = _group(commands, "ui", "Serve the optional NiceGUI dashboard")
    command = _command(group, "serve", _ui, "Serve the dashboard")
    command.add_argument("--host", default="127.0.0.1")
    command.add_argument("--port", type=int, default=8080)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    handler = getattr(args, "handler", None)
    if handler is None:
        args.parser.print_help()
        return 0
    try:
        return handler(args)
    except (RuntimeError, ValueError, OSError, KeyError) as exc:
        if isinstance(exc, KeyError):
            message = f"Unknown configuration name: {exc.args[0]}"
        else:
            message = str(exc)
        print(f"Error: {message}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
