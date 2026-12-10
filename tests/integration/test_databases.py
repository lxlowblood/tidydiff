from __future__ import annotations

import os
from collections.abc import Iterator, Mapping
from typing import Any

import duckdb
import pytest
import sqlglot
from sqlglot import exp

from tests.data.customers import COLUMNS, LEFT, RIGHT
from tests.integration.backends import BACKENDS
from tidydiff import diff_tables
from tidydiff._connection import Connection, wrap

pytestmark = pytest.mark.skipif(
    not os.environ.get("TIDYDIFF_INTEGRATION"),
    reason="set TIDYDIFF_INTEGRATION=1 with the databases from docker-compose.yml running",
)

DDL = (
    "CREATE TABLE {name} "
    "(customer_id INT, name VARCHAR(50), country VARCHAR(10), balance DOUBLE PRECISION)"
)


def _exec(conn: Connection, sql: str) -> None:
    if conn.dialect == "spark":
        conn.raw.sql(sql)
        return
    with conn.cursor(sql):
        pass


def _create(conn: Connection, name: str, rows: list[tuple[Any, ...]]) -> None:
    drop = f"DROP TABLE IF EXISTS {name}"
    _exec(conn, sqlglot.transpile(drop, read="duckdb", write=conn.dialect)[0])
    ddl = sqlglot.transpile(DDL.format(name=name), read="postgres", write=conn.dialect)[0]
    if conn.dialect == "clickhouse":
        ddl += " ENGINE = Memory"
    if conn.dialect == "spark":
        ddl += " USING parquet"
    _exec(conn, ddl)
    for row in rows:
        insert = exp.insert(exp.values([row]), name, columns=list(COLUMNS))
        _exec(conn, insert.sql(dialect=conn.dialect))


def _lower(record: Mapping[str, Any]) -> dict[str, Any]:
    """Oracle reports unquoted names in upper case."""
    return {k.lower(): v for k, v in record.items()}


@pytest.fixture(params=list(BACKENDS))
def backend(request: pytest.FixtureRequest) -> Iterator[Connection]:
    raw = BACKENDS[request.param]()
    conn = wrap(raw, None)
    _create(conn, "customers_old", LEFT)
    _create(conn, "customers_new", RIGHT)
    yield conn
    if hasattr(raw, "close"):
        raw.close()
    elif hasattr(raw, "dispose"):
        raw.dispose()


def test_same_database(backend: Connection) -> None:
    result = diff_tables("customers_old", "customers_new", key="customer_id", con=backend.raw)
    assert (result.left_rows, result.right_rows) == (4, 4)
    assert (result.only_left, result.only_right) == (1, 1)
    assert (result.changed, result.unchanged) == (2, 1)
    assert _lower(result.column_mismatches) == {"name": 0, "country": 1, "balance": 1}
    assert _lower(result.samples.changed[0]) == {"customer_id": 2, "country": ("UK", "FR")}
    assert _lower(result.samples.only_right[0])["customer_id"] == 5


def test_query_source_and_tolerance(backend: Connection) -> None:
    result = diff_tables(
        "SELECT * FROM customers_old WHERE customer_id <= 3",
        "SELECT customer_id, name, country, balance + 0.001 AS balance FROM customers_new",
        key="customer_id",
        con=backend.raw,
        tolerance={"balance": 0.01},
        exclude=["country"],
    )
    assert (result.only_left, result.only_right, result.changed) == (0, 1, 1)


def test_against_duckdb(backend: Connection) -> None:
    local = duckdb.connect()
    local.execute(DDL.format(name="customers"))
    local.executemany("INSERT INTO customers VALUES (?, ?, ?, ?)", LEFT)
    result = diff_tables(
        "customers", "customers_new", key="customer_id", con=local, right_con=backend.raw
    )
    assert (result.only_left, result.only_right, result.changed) == (1, 1, 2)
    assert result.column_mismatches == {"name": 0, "country": 1, "balance": 1}
