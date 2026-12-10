from __future__ import annotations

import sqlite3

import pandas as pd
import polars as pl
import pyarrow as pa
import pytest

from tests.data.customers import COLUMNS, LEFT, RIGHT
from tidydiff import diff_tables


def test_pandas_frames() -> None:
    left = pd.DataFrame(LEFT, columns=list(COLUMNS))
    right = pd.DataFrame(RIGHT, columns=list(COLUMNS))
    result = diff_tables(left, right, key="customer_id")
    assert (result.only_left, result.only_right, result.changed) == (1, 1, 2)


def test_polars_against_arrow() -> None:
    left = pl.DataFrame(LEFT, schema=list(COLUMNS), orient="row")
    right = pa.Table.from_pylist([dict(zip(COLUMNS, row, strict=True)) for row in RIGHT])
    result = diff_tables(left, right, key="customer_id")
    assert result.column_mismatches == {"name": 0, "country": 1, "balance": 1}


def test_frame_against_table_in_other_database() -> None:
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE customers (customer_id INTEGER, name TEXT)")
    con.executemany("INSERT INTO customers VALUES (?, ?)", [(1, "Alice"), (2, "Bob")])
    frame = pd.DataFrame({"customer_id": [1, 2], "name": ["Alice", "Robert"]})
    result = diff_tables(frame, "customers", key="customer_id", con=con)
    assert result.changed == 1
    assert "local duckdb" in result.dialect


def test_sql_sources_need_connection() -> None:
    with pytest.raises(ValueError, match="con="):
        diff_tables("a", "b", key="id")
