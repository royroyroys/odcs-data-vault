"""Read the local showcase without loading data or invoking the pipeline."""

from pathlib import Path
from typing import Any

from odcs_control.application.compile_contracts import showcase_contracts
from odcs_control.domain.compile import interpolate
from odcs_control.domain.ingestion import parse_odcs_contract
from odcs_control.settings import duckdb_path, find_repo_root, showcase_settings


def _identifier(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def inspect_warehouse(root: Path | None = None, *, database: Path | None = None) -> dict[str, Any]:
    root = root or find_repo_root()
    path = (database or duckdb_path(root)).resolve()
    if not path.is_file():
        raise FileNotFoundError(f"No DuckDB warehouse at {path}. Run `make demo-pass` first.")

    try:
        import duckdb
    except ImportError as exc:
        raise RuntimeError(
            "DuckDB inspection requires the pipeline extra: use `make inspect`"
        ) from exc

    registry = showcase_settings(root)
    sources = showcase_contracts(root, registry)
    dataset = sources[0].dataset
    product = parse_odcs_contract(registry.consumer.product_contract, root)
    (mart,) = product.objects
    (schema,) = (
        interpolate(str(server.schema_))
        for server in product.document.servers or []
        if server.type == "duckdb"
    )
    counts: dict[str, int | None] = {}
    drift = []
    violations = []
    report: dict[str, Any] = {
        "database": str(path),
        "dataset": dataset,
        "landing": counts,
        "drift": drift,
        "violations": violations,
        "mart": mart.name,
        "lines": None,
    }
    try:
        with duckdb.connect(str(path), read_only=True) as db:
            tables = set(
                db.sql("select table_schema, table_name from information_schema.tables").fetchall()
            )
            for source, contract in zip(registry.sources.values(), sources, strict=True):
                for table in contract.tables:
                    if (dataset, table.name) not in tables:
                        counts[table.name] = None
                        continue
                    relation = db.table(f"{_identifier(dataset)}.{_identifier(table.name)}")
                    counts[table.name] = relation.count("*").fetchall()[0][0]
                    if table.name == source.feeds.get("contacts"):
                        field = "customer_mobile"
                    elif (
                        table.name == source.feeds.get("orders")
                        and source.transport.pattern == "postgres_sql"
                    ):
                        field = "pickup_store"
                    else:
                        field = None
                    if field:
                        drift.append(
                            {
                                "table": table.name,
                                "field": field,
                                "policy": table.drift_policy,
                                "present": field in relation.columns,
                            }
                        )
                    # A failed batch stays in Landing even if a previous mart still exists.
                    for value, limit in table.upper_bounds:
                        condition = f"{_identifier(value)} > {_identifier(limit)}"
                        if relation.filter(condition).select("1").limit(1).fetchall():
                            violations.append(f"{table.name}: {value} > {limit}")
            if (schema, mart.name) in tables:
                name = f"{_identifier(schema)}.{_identifier(mart.name)}"
                lines = db.sql(f"""
                    select order_line_id, sku, channel, loyalty_tier,
                           net_merchandise_sales_ex_gst as sales, gross_margin_aud as margin
                    from {name} order by order_line_id
                """)
                report["lines"] = [
                    dict(zip(lines.columns, row, strict=True)) for row in lines.fetchall()
                ]
                totals = db.sql(f"""
                    select channel, loyalty_tier, count(*) as lines,
                           sum(net_merchandise_sales_ex_gst) as sales,
                           case when count(gross_margin_aud) = count(*)
                                then sum(gross_margin_aud) end as margin
                    from {name}
                    group by grouping sets ((channel, loyalty_tier), ())
                    order by grouping(channel), channel, loyalty_tier
                """)
                report["totals"] = [
                    dict(zip(totals.columns, row, strict=True)) for row in totals.fetchall()
                ]
    except duckdb.Error as exc:
        raise RuntimeError(f"Cannot inspect {path}: {exc}") from exc
    return report
