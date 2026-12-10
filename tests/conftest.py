from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from typing import Any

import duckdb
import pytest

from tests.data.customers import COLUMNS, LEFT, RIGHT

DDL = "CREATE TABLE {name} (customer_id INTEGER, name TEXT, country TEXT, balance DOUBLE)"


def _load(con: Any, name: str, rows: list[tuple[Any, ...]]) -> None:
    con.execute(DDL.format(name=name))
    marks = ", ".join("?" for _ in COLUMNS)
    con.executemany(f"INSERT INTO {name} VALUES ({marks})", rows)


@pytest.fixture(params=["duckdb", "sqlite"])
def con(request: pytest.FixtureRequest) -> Iterator[Any]:
    connection: Any = duckdb.connect() if request.param == "duckdb" else sqlite3.connect(":memory:")
    _load(connection, "customers_old", LEFT)
    _load(connection, "customers_new", RIGHT)
    yield connection
    connection.close()
