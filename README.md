# tidydiff

Compare two SQL tables, queries or dataframes row by row, **inside the database**.

📖 Documentation: https://lxlowblood.github.io/tidydiff/

tidydiff writes the diff once as SQL with [SQLGlot](https://github.com/tobymao/sqlglot) and
transpiles it to your dialect (DuckDB, Postgres, Snowflake, BigQuery, SQL Server, Oracle,
Databricks, Trino, Redshift, SQLite and more). Only counts and a few sample rows come back to
Python, so a 5M row diff on DuckDB takes about a second on a laptop.

```bash
pip install tidydiff            # SQL tables over your own DB-API connection
pip install "tidydiff[duckdb]"  # also dataframes and cross-database diffs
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

## Supported databases

Pass a DB-API connection, a SQLAlchemy `Engine`/`Connection`, or a `SparkSession` as `con`.
The dialect is detected from the driver; pass `dialect=` (any SQLGlot dialect) to override.

| Database | Tested against a real server in CI | Detected from |
|---|---|---|
| PostgreSQL | ✅ 17 | psycopg, psycopg2, pg8000, ADBC, SQLAlchemy |
| MySQL | ✅ 8.4 | PyMySQL, mysqlclient, mysql-connector, SQLAlchemy |
| MariaDB | ✅ 11 | mariadb, PyMySQL, SQLAlchemy |
| SQL Server / Azure SQL | ✅ 2022 | pymssql, mssql-python, pyodbc, SQLAlchemy |
| Oracle | ✅ 23ai Free | python-oracledb, cx_Oracle, SQLAlchemy |
| ClickHouse | ✅ latest | clickhouse-connect, clickhouse-driver |
| Trino / Presto | ✅ latest | trino, presto-python-client |
| Apache Spark | ✅ 4.x local | `SparkSession` (classic or Spark Connect) |
| DuckDB | ✅ | duckdb |
| SQLite | ✅ | sqlite3, ADBC |
| Snowflake | SQL checked, no server | snowflake-connector-python, ADBC |
| BigQuery | SQL checked, no server | google-cloud-bigquery DB-API, ADBC |
| Databricks | SQL checked, no server | databricks-sql-connector |
| Redshift | SQL checked, no server | redshift_connector |
| Athena, Hive, Teradata, Exasol | SQL checked, no server | pyathena, pyhive, teradatasql, pyexasol |

Notes:

- MySQL and MariaDB have no `FULL OUTER JOIN`; tidydiff rewrites it as two `LEFT JOIN`s.
- Oracle and Snowflake upper-case unquoted names. Columns are matched case-insensitively, and
  results use the left side's spelling.
- On ClickHouse, unmatched rows are detected without relying on `join_use_nulls`.
- `pyodbc` connections are identified from the driver's DBMS name.

## Across databases

Pass `right_con` when the right side lives somewhere else. Only the key and the compared
columns are pulled from each side, then diffed in a local DuckDB:

```python
import psycopg
import snowflake.connector

pg = psycopg.connect("postgresql://localhost/app")
sf = snowflake.connector.connect(...)

diff_tables(
    "public.orders",
    "SELECT * FROM raw.app.orders WHERE created_at >= '2026-01-01'",
    key="order_id",
    con=pg,
    right_con=sf,
)
```

A dataframe against a table works the same way: `diff_tables(df, "orders", key="id", con=pg)`.
If a column is text on one side and another type on the other, both are compared as text.
On a laptop, 1M rows from DuckDB against SQLite take about 2.5 seconds. Each side must fit in
memory; checksum based diffs that skip identical segments are planned for very large tables.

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

NULLs compare equal to NULLs.

## Requirements

Python 3.11+.

## Development

```bash
uv sync --all-extras
uv run pytest                       # unit tests, DuckDB and SQLite
docker compose up -d                # Postgres, MySQL, MariaDB, SQL Server, Oracle, ClickHouse, Trino
uv sync --all-extras --group integration
TIDYDIFF_INTEGRATION=1 uv run python -m tests.integration.wait
TIDYDIFF_INTEGRATION=1 uv run pytest tests/integration
```

## License

MIT
