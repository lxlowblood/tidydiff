# Comparing across databases

Pass `right_con` when the right side lives in another database:

```python
--8 < --"examples/cross_database.py"
```

```text
DIFF  key=customer_id  dialect=duckdb vs sqlite (local duckdb)
  rows       left=3  right=3
  only left  1
  only right 1
  changed    1
  unchanged  1
  columns with differences:
    country  1
  sample only left:
    {'customer_id': 3, 'name': 'Carol', 'country': 'DE'}
  sample only right:
    {'customer_id': 4, 'name': 'Dave', 'country': 'CA'}
  sample changed:
    {'customer_id': 2, 'country': ('UK', 'FR')}
```

## How it works

1. Each side runs `SELECT <key>, <compared columns> FROM <your table or query>` in its own
   dialect. Unused columns are never read.
2. Results land in an in-memory DuckDB through Arrow. Drivers with Arrow support (DuckDB,
   Snowflake, Databricks, ADBC, Spark) skip the row by row step.
3. The same diff plan as the single database mode runs in DuckDB.

Columns whose type is text on one side and something else on the other are compared as text,
so `'42'` from a loosely typed source still matches `42`.

## Migration example

```python
import psycopg
import snowflake.connector

from tidydiff import diff_tables

pg = psycopg.connect("postgresql://localhost/app")
sf = snowflake.connector.connect(account="...", user="...", authenticator="externalbrowser")

result = diff_tables(
    "public.orders",
    "SELECT * FROM RAW.APP.ORDERS",
    key="order_id",
    con=pg,
    right_con=sf,
    exclude=["_loaded_at"],
    tolerance={"amount": 0.005},
)
```

## Dataframes

pandas, Polars and Arrow objects work on either side. Against a SQL table, the table's
connection is used as the other side:

```python
import pandas as pd

expected = pd.read_parquet("expected_orders.parquet")
diff_tables(expected, "orders", key="order_id", con=pg)
```

## Limits

- Each side's key and compared columns must fit in memory. Filter with a query
  (`WHERE day >= ...`) or narrow `columns` for very large tables.
- Checksum based diffs that skip identical key ranges without moving data are planned.
- `batch_size` (default 100,000) controls rows per round trip for drivers without Arrow.
