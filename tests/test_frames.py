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


def test_frames_need_duckdb_connection() -> None:
    with pytest.raises(TypeError):
        diff_tables(pd.DataFrame({"a": [1]}), "t", key="a", con=sqlite3.connect(":memory:"))


def test_sql_sources_need_connection() -> None:
    with pytest.raises(ValueError, match="con="):
        diff_tables("a", "b", key="id")
