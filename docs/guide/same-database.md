# Comparing in one database

When both sides live on the same connection, the whole diff runs as SQL inside that database.

## Sides: tables or queries

Each side can be a table name (optionally qualified) or any `SELECT`:

```python
diff_tables(
    "analytics.revenue",
    "SELECT * FROM analytics.revenue_v2 WHERE day >= DATE '2026-01-01'",
    key="day",
    con=con,
)
```

Queries are parsed in your dialect, so `TOP`, backticks or `QUALIFY` are fine where the
database supports them.

## Keys

`key` names the column or columns that identify a row on both sides:

```python
diff_tables("order_lines", "order_lines_v2", key=["order_id", "line_no"], con=con)
```

tidydiff also reports **duplicated** and **NULL** keys on each side (`result.left_keys`,
`result.right_keys`). Both make a join based comparison misleading, so `result.ok` is `False`
when either shows up.

## Choosing columns

By default every non-key column found on both sides is compared. Columns that exist on one side
only are listed in `result.schema`.

```python
diff_tables(..., columns=["status", "amount"])  # compare only these
diff_tables(..., exclude=["updated_at", "etl_id"])  # compare everything else
```

Column names are matched exactly first and then case-insensitively, so `CUSTOMER_ID` on Oracle
pairs with `customer_id` on Postgres. Results use the left side's spelling.

## Tolerance

Absolute tolerance per numeric column:

```python
diff_tables(..., tolerance={"amount": 0.01, "fx_rate": 1e-6})
```

## NULLs

`NULL` equals `NULL`. `NULL` against a value counts as a difference.

## Samples

`sample=5` (default) fetches up to five example rows per kind of difference, ordered by key.
Use `sample=0` to skip those queries on very large tables.

## What runs

`result.queries` holds every statement, in order: a column probe per side, row counts, key
checks, one aggregate diff query, and the sample queries. Copy any of them into your SQL client
to dig further.
