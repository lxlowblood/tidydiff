from __future__ import annotations

import sqlite3
from pathlib import Path

import duckdb
import pytest

from tests.data.customers import LEFT, RIGHT
from tidydiff import assert_no_diff, diff_tables

DDL = "CREATE TABLE customers (customer_id INTEGER, name TEXT, country TEXT, balance DOUBLE)"
INSERT = "INSERT INTO customers VALUES (?, ?, ?, ?)"


@pytest.fixture
def warehouse() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute(DDL)
    con.executemany(INSERT, LEFT)
    return con


@pytest.fixture
def app_db(tmp_path: Path) -> sqlite3.Connection:
    con = sqlite3.connect(tmp_path / "app.db")
    con.execute(DDL)
    con.executemany(INSERT, RIGHT)
    return con


def test_duckdb_against_sqlite(
    warehouse: duckdb.DuckDBPyConnection, app_db: sqlite3.Connection
) -> None:
    result = diff_tables(
        "customers", "customers", key="customer_id", con=warehouse, right_con=app_db
    )
    assert (result.only_left, result.only_right, result.changed, result.unchanged) == (1, 1, 2, 1)
    assert result.column_mismatches == {"name": 0, "country": 1, "balance": 1}
    assert result.samples.changed[0] == {"customer_id": 2, "country": ("UK", "FR")}
    assert result.dialect == "duckdb vs sqlite (local duckdb)"


def test_only_needed_columns_are_extracted(
    warehouse: duckdb.DuckDBPyConnection, app_db: sqlite3.Connection
) -> None:
    result = diff_tables(
        "customers",
        "SELECT * FROM customers WHERE customer_id < 5",
        key="customer_id",
        con=warehouse,
        right_con=app_db,
        columns=["country"],
        batch_size=1,
    )
    extracts = [q for q in result.queries if "FALSE" not in q.upper()][:2]
    assert all("balance" not in q for q in extracts)
    assert (result.only_left, result.only_right, result.changed) == (1, 0, 1)


def test_identical_data_in_two_databases(tmp_path: Path) -> None:
    left, right = sqlite3.connect(tmp_path / "a.db"), duckdb.connect()
    for con in (left, right):
        con.execute(DDL)
        con.executemany(INSERT, LEFT)
    assert assert_no_diff("customers", "customers", key="customer_id", con=left, right_con=right).ok


def test_tolerance_across_databases(
    warehouse: duckdb.DuckDBPyConnection, app_db: sqlite3.Connection
) -> None:
    app_db.execute("UPDATE customers SET balance = 120.504 WHERE customer_id = 1")
    result = diff_tables(
        "customers",
        "customers",
        key="customer_id",
        con=warehouse,
        right_con=app_db,
        tolerance={"balance": 0.01},
    )
    assert result.column_mismatches["balance"] == 1


def test_mixed_sqlite_types_fall_back_to_text(warehouse: duckdb.DuckDBPyConnection) -> None:
    loose = sqlite3.connect(":memory:")
    loose.execute("CREATE TABLE customers (customer_id INTEGER, name, country, balance)")
    loose.executemany(INSERT, [*LEFT[:3], (4, "Dave", "US", "n/a")])
    result = diff_tables(
        "customers", "customers", key="customer_id", con=warehouse, right_con=loose
    )
    assert result.column_mismatches["balance"] == 1


def test_empty_side(warehouse: duckdb.DuckDBPyConnection, app_db: sqlite3.Connection) -> None:
    result = diff_tables(
        "customers",
        "SELECT * FROM customers WHERE 1 = 0",
        key="customer_id",
        con=warehouse,
        right_con=app_db,
    )
    assert (result.right_rows, result.only_left) == (0, 4)
