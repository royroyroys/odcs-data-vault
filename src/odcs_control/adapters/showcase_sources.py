"""Local transports for the showcase. Only the loader applies ODCS and dlt hints."""

import csv
import json
import os
from collections.abc import Generator
from contextlib import contextmanager
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread
from typing import Any
from urllib.parse import parse_qs, urlsplit

from odcs_control.settings import (
    CsvBatch,
    NdjsonExport,
    PostgresSql,
    RestApi,
    ShowcaseSettings,
)

type Rows = list[dict[str, Any]]
type Payloads = dict[str, Rows]


def _json_rows(path: Path) -> Rows:
    rows = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError(f"{path} must contain a JSON array of row objects")
    return rows


@contextmanager
def mock_api(endpoints: Payloads, page_size: int) -> Generator[int, None, None]:
    """Serve just the active batch, with no filesystem routes or external redirects."""

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            url = urlsplit(self.path)
            if url.path not in endpoints:
                self.send_error(404)
                return
            try:
                page = int(parse_qs(url.query).get("page", ["1"])[0])
                if page < 1:
                    raise ValueError
            except ValueError:
                self.send_error(400)
                return
            rows = endpoints[url.path]
            end = page * page_size
            body = json.dumps(
                {
                    "items": rows[end - page_size : end],
                    "next_page": page + 1 if end < len(rows) else None,
                }
            ).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: Any) -> None:
            pass  # Keep the CLI's JSON output clean.

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            thread.join()


def _pages(port: int, endpoint: str) -> Rows:
    rows: Rows = []
    page = 1
    # Direct loopback connection: ignore HTTP_PROXY and never follow a supplied URL.
    connection = HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        while True:
            connection.request("GET", f"{endpoint}?page={page}")
            response = connection.getresponse()
            if response.status != 200:
                raise RuntimeError(f"{endpoint} page {page}: HTTP {response.status}")
            payload = json.loads(response.read())
            rows.extend(payload["items"])
            if payload["next_page"] is None:
                return rows
            if payload["next_page"] != page + 1:
                raise ValueError(f"{endpoint}: non-consecutive page after {page}")
            page += 1
    finally:
        connection.close()


def _csv(path: Path, transport: CsvBatch) -> Rows:
    # Keep character identifiers (including leading zeroes). dlt coerces reviewed types.
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, delimiter=transport.delimiter, strict=True)
        headers = reader.fieldnames or []
        if not headers or not all(headers) or len(set(headers)) != len(headers):
            raise ValueError(f"{path}: missing or duplicate CSV headers")
        rows = []
        for row in reader:
            if None in row or None in row.values():
                raise ValueError(f"{path}:{reader.line_num}: inconsistent CSV width")
            rows.append({key: value if value != "" else None for key, value in row.items()})
        return rows


def _ndjson(path: Path, transport: NdjsonExport) -> Rows:
    rows = []
    with path.open(encoding=transport.encoding) as stream:
        for number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{number}: invalid NDJSON") from exc
            if not isinstance(row, dict):
                raise ValueError(f"{path}:{number}: expected a JSON object")
            rows.append(row)
    return rows


def _postgres(transport: PostgresSql, tables: list[str]) -> Payloads:
    import psycopg
    from psycopg import sql
    from psycopg.conninfo import conninfo_to_dict
    from psycopg.rows import dict_row

    url = os.environ.get(transport.connection_url_env)
    if not url:
        raise ValueError(f"Set {transport.connection_url_env} for the local PostgreSQL fixture")
    options = conninfo_to_dict(url)
    host = str(options.get("host", ""))
    if "," in host or (host not in ("localhost", "127.0.0.1", "::1") and not host.startswith("/")):
        raise ValueError("Showcase PostgreSQL must use a local socket or loopback")
    if (
        {"service", "hostaddr"} & options.keys()
        or os.getenv("PGHOSTADDR")
        or os.getenv("PGSERVICE")
    ):
        raise ValueError("Use a direct local connection for showcase PostgreSQL")
    with (
        psycopg.connect(url, connect_timeout=5) as connection,
        connection.cursor(row_factory=dict_row) as cursor,
    ):
        connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        return {
            table: cursor.execute(
                sql.SQL("SELECT * FROM {}").format(sql.Identifier(transport.source_schema, table))
            ).fetchall()
            for table in tables
        }


def read_payloads(
    directory: Path, registry: ShowcaseSettings, *, postgres: bool = False
) -> Payloads:
    """Read a complete snapshot before opening the warehouse writer."""
    if not directory.is_dir():
        raise ValueError(f"Payload directory not found: {directory}")
    payloads: Payloads = {}
    expected = set()
    for source in registry.sources.values():
        transport = source.transport
        tables = list(source.feeds.values())
        extension = {CsvBatch: "csv", NdjsonExport: "ndjson"}.get(type(transport), "json")
        paths = {table: directory / f"{table}.{extension}" for table in tables}
        expected.update(paths.values())
        if isinstance(transport, PostgresSql) and postgres:
            payloads.update(_postgres(transport, tables))
            continue
        for path in paths.values():
            if not path.is_file():
                raise ValueError(f"Missing fixture: {path}")
        if isinstance(transport, RestApi):
            endpoints = {
                f"{transport.api_prefix}/{feed}": table for feed, table in source.feeds.items()
            }
            data = {route: _json_rows(paths[table]) for route, table in endpoints.items()}
            with mock_api(data, transport.page_size) as port:
                for route, table in endpoints.items():
                    payloads[table] = _pages(port, route)
        elif isinstance(transport, CsvBatch):
            for name, path in paths.items():
                try:
                    payloads[name] = _csv(path, transport)
                except csv.Error as exc:
                    raise ValueError(f"{path}: invalid CSV: {exc}") from exc
        elif isinstance(transport, NdjsonExport):
            payloads.update({name: _ndjson(path, transport) for name, path in paths.items()})
        else:
            payloads.update({name: _json_rows(path) for name, path in paths.items()})
    for path in directory.iterdir():
        if path.suffix in {".json", ".csv", ".ndjson"} and path not in expected:
            raise ValueError(f"Unregistered fixture: {path}")
    if not all(payloads.values()):
        raise ValueError(f"Expected non-empty payloads in {directory}")
    return payloads
