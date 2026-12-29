from __future__ import annotations

import os
import re
from typing import Any, Iterable, Optional, Sequence
from urllib.parse import parse_qs, urlparse
import httpx


class TursoRow:
    """Fila compatible con sqlite3.Row para acceso por nombre de columna o índice."""

    def __init__(self, columns: list[str], values: list[Any]) -> None:
        self._cols = columns
        self._vals = values
        self._map = dict(zip(columns, values))

    def keys(self) -> list[str]:
        return list(self._cols)

    def __getitem__(self, key: str | int) -> Any:
        if isinstance(key, int):
            return self._vals[key]
        return self._map[key]


class TursoCursor:
    def __init__(self, rows: list[TursoRow]) -> None:
        self._rows = rows
        self._idx = 0

    def fetchone(self) -> Optional[TursoRow]:
        if self._idx >= len(self._rows):
            return None
        row = self._rows[self._idx]
        self._idx += 1
        return row

    def fetchall(self) -> list[TursoRow]:
        remaining = self._rows[self._idx :]
        self._idx = len(self._rows)
        return remaining


def parse_turso_database_url(database_url: str) -> tuple[str, str]:
    """
    Convierte DATABASE_URL 'libsql://db-org.turso.io?authToken=...' al endpoint HTTPS /v2/pipeline.
    Falla cerrado si falta el token de autenticación.
    """
    parsed = urlparse(database_url)
    if parsed.scheme not in ("libsql", "https"):
        raise ValueError("URL Turso inválida: se esperaba esquema libsql:// o https://.")
    if not parsed.hostname:
        raise ValueError("URL Turso sin hostname.")

    qs = parse_qs(parsed.query)
    token = (qs.get("authToken") or [None])[0] or os.getenv("TURSO_AUTH_TOKEN") or ""
    if not token:
        raise RuntimeError(
            "Configuración Turso Cloud incompleta: falta authToken o TURSO_AUTH_TOKEN (fail-closed)."
        )

    port_part = f":{parsed.port}" if parsed.port else ""
    pipeline_url = f"https://{parsed.hostname}{port_part}/v2/pipeline"
    return pipeline_url, token


def serialize_hrana_arg(val: Any) -> dict[str, Any]:
    if val is None:
        return {"type": "null"}
    if isinstance(val, bool):
        return {"type": "integer", "value": "1" if val else "0"}
    if isinstance(val, int):
        return {"type": "integer", "value": str(val)}
    if isinstance(val, float):
        return {"type": "float", "value": val}
    return {"type": "text", "value": str(val)}


def deserialize_hrana_cell(cell: dict[str, Any]) -> Any:
    ctype = cell.get("type")
    if ctype == "null":
        return None
    if ctype == "integer":
        return int(cell["value"])
    if ctype == "float":
        return float(cell["value"])
    return cell.get("value")


class TursoHttpConnection:
    """
    Adaptador SQLite Serverless en la Nube sobre Turso HTTPS Pipeline API (/v2/pipeline).
    No requiere compilación C nativa y mantiene compatibilidad con FactuVERepository.
    """

    def __init__(
        self,
        database_url: str,
        transport: Optional[httpx.BaseTransport] = None,
    ) -> None:
        self.pipeline_url, self._token = parse_turso_database_url(database_url)
        self._client = httpx.Client(
            timeout=15.0,
            verify=True,
            transport=transport,
            headers={
                "Authorization": f"Bearer {self._token}",
                "Content-Type": "application/json",
            },
        )

    def _run_pipeline(self, statements: list[tuple[str, Sequence[Any]]]) -> list[TursoCursor]:
        requests_payload: list[dict[str, Any]] = []
        for sql, params in statements:
            clean_sql = sql.strip()
            if not clean_sql or clean_sql.upper().startswith("PRAGMA JOURNAL_MODE"):
                continue
            stmt_obj: dict[str, Any] = {"sql": clean_sql}
            if params:
                stmt_obj["args"] = [serialize_hrana_arg(p) for p in params]
            requests_payload.append({"type": "execute", "stmt": stmt_obj})

        if not requests_payload:
            return [TursoCursor([])]

        requests_payload.append({"type": "close"})
        resp = self._client.post(self.pipeline_url, json={"requests": requests_payload})
        resp.raise_for_status()
        body = resp.json()

        cursors: list[TursoCursor] = []
        for item in body.get("results", []):
            if item.get("type") == "error":
                err_msg = (item.get("error") or {}).get("message", "Error SQL en Turso Cloud")
                raise RuntimeError(err_msg)
            if item.get("type") != "ok":
                continue
            res = (item.get("response") or {}).get("result")
            if not res:
                continue
            cols = [c.get("name", "") for c in res.get("cols", [])]
            rows = [
                TursoRow(cols, [deserialize_hrana_cell(cell) for cell in raw_row])
                for raw_row in res.get("rows", [])
            ]
            cursors.append(TursoCursor(rows))
        return cursors or [TursoCursor([])]

    def execute(self, sql: str, params: Sequence[Any] = ()) -> TursoCursor:
        return self._run_pipeline([(sql, params)])[0]

    def executemany(self, sql: str, seq_of_params: Iterable[Sequence[Any]]) -> TursoCursor:
        stmts = [(sql, tuple(p)) for p in seq_of_params]
        if not stmts:
            return TursoCursor([])
        return self._run_pipeline(stmts)[-1]

    def executescript(self, script: str) -> None:
        cleaned = re.sub(r"--[^\n]*", "", script)
        parts = [stmt.strip() for stmt in cleaned.split(";") if stmt.strip()]
        if parts:
            self._run_pipeline([(stmt, ()) for stmt in parts])

    def commit(self) -> None:
        return None

    def close(self) -> None:
        self._client.close()
