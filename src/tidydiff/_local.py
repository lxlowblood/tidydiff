from __future__ import annotations

import importlib
from importlib.util import find_spec
from typing import Any

from tidydiff._connection import Connection


def require_duckdb() -> Any:
    if find_spec("duckdb") is None or find_spec("pyarrow") is None:
        raise ImportError(
            "Dataframes and cross-database diffs need DuckDB: pip install 'tidydiff[duckdb]'"
        )
    return importlib.import_module("duckdb").connect()


def _to_arrow(conn: Connection, sql: str, batch_size: int) -> Any:
    if conn.dialect == "duckdb" and hasattr(conn.raw, "sql"):
        return conn.raw.sql(sql).to_arrow_table()
    pa: Any = importlib.import_module("pyarrow")
    arrays: dict[str, Any] = {}
    for name, values in conn.fetch_columns(sql, batch_size).items():
        try:
            arrays[name] = pa.array(values)
        except (pa.ArrowInvalid, pa.ArrowTypeError):
            arrays[name] = pa.array([None if v is None else str(v) for v in values])
    return pa.table(arrays)


def copy_into(local: Any, conn: Connection, sql: str, name: str, batch_size: int) -> None:
    """Load the result of ``sql`` on ``conn`` into a DuckDB table called ``name``."""
    view = f"{name}_arrow"
    local.register(view, _to_arrow(conn, sql, batch_size))
    local.execute(f'CREATE TABLE "{name}" AS SELECT * FROM "{view}"')
    local.unregister(view)
