# tidydiff

Compare two SQL tables, queries or dataframes row by row, **inside the database**.

tidydiff writes the diff once as SQL with [SQLGlot](https://github.com/tobymao/sqlglot) and
transpiles it to your dialect (DuckDB, Postgres, Snowflake, BigQuery, SQL Server, Oracle,
Databricks, Trino, Redshift, SQLite and more). Only counts and a few sample rows come back to
Python, so a 5M row diff on DuckDB takes about a second on a laptop.

```bash
pip install tidydiff            # SQL tables over your own DB-API connection
pip install "tidydiff[dataframes]"  # also pandas / Polars / Arrow via DuckDB
```

## Quick start

```python
import duckdb
from tidydiff import diff_tables

con = duckdb.connect()
con.execute("""CREATE TABLE orders AS SELECT * FROM (VALUES
    (1, 'shipped', 20.0), (2, 'pending', 35.5), (3, 'shipped', 12.0)
) t(order_id, status, amount)""")
con.execute("""CREATE TABLE orders_v2 AS SELECT * FROM (VALUES
    (1, 'delivered', 20.0), (2, 'pending', 35.5), (4, 'pending', 99.0)
) t(order_id, status, amount)""")

print(diff_tables("orders", "orders_v2", key="order_id", con=con))
```

```text
DIFF  key=order_id  dialect=duckdb
  rows       left=3  right=3
  only left  1
  only right 1
  changed    1
  unchanged  1
  columns with differences:
    status  1
  sample only left:
    {'order_id': 3, 'status': 'shipped', 'amount': Decimal('12.0')}
  sample only right:
    {'order_id': 4, 'status': 'pending', 'amount': Decimal('99.0')}
  sample changed:
    {'order_id': 1, 'status': ('shipped', 'delivered')}
```

Sides can be table names, `SELECT` queries, or dataframes:

```python
diff_tables(
    "SELECT * FROM orders WHERE region = 'EU'",
    "SELECT * FROM orders_v2 WHERE region = 'EU'",
    key=["order_id", "line_no"],
    con=con,
    exclude=["updated_at"],
    tolerance={"amount": 0.01},
)

import polars as pl
diff_tables(pl.read_parquet("before.parquet"), pl.read_parquet("after.parquet"), key="id")
```

Any DB-API connection works. The dialect is detected for DuckDB, sqlite3, psycopg, Snowflake,
BigQuery, Databricks, Trino, ClickHouse, Oracle and Redshift drivers; pass `dialect="tsql"`
(or any SQLGlot dialect) for others such as pyodbc.

## In tests

```python
from tidydiff import assert_no_diff

def test_refactor_keeps_revenue_model():
    assert_no_diff("analytics.revenue", "analytics.revenue_v2", key="day", con=con)
```

`DiffError` is an `AssertionError`, so pytest shows the full summary.

## What you get

| Field | Meaning |
|---|---|
| `only_left`, `only_right` | Keys on one side only |
| `changed`, `unchanged` | Matched keys with or without a differing value |
| `column_mismatches` | Differing rows per column |
| `schema` | Columns that exist on one side only |
| `left_keys`, `right_keys` | Duplicated and NULL keys (these make joins lie) |
| `samples` | A few example rows per kind of difference |
| `queries` | The exact SQL that ran |
| `ok`, `to_dict()`, `summary()` | Verdict, JSON friendly dict, text report |

NULLs compare equal to NULLs. Both sides must live on the same connection; cross-database
diffs (checksum bisection) are planned.

## Requirements

Python 3.11+. The database must support `FULL OUTER JOIN` (SQLite 3.39+; MySQL is not
supported yet).

## License

MIT
