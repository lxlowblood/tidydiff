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


def copy_into(local: Any, conn: Connection, sql: str, name: str, batch_size: int) -> None:
    """Load the result of ``sql`` on ``conn`` into a DuckDB table called ``name``."""
    view = f"{name}_arrow"
    local.register(view, conn.to_arrow(sql, batch_size))
    local.execute(f'CREATE TABLE "{name}" AS SELECT * FROM "{view}"')
    local.unregister(view)
