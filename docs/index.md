---
hide:
  - navigation
---

# tidydiff

**Compare two tables, queries or dataframes row by row, inside the database.**
Find rows that went missing, rows that appeared, and values that changed, on Postgres, MySQL,
SQL Server, Oracle, Snowflake, BigQuery, ClickHouse, Spark and more.

```python
from tidydiff import diff_tables

diff_tables("prod.orders", "dev.orders", key="order_id", con=con)
```

[Get started](getting-started.md){ .md-button .md-button--primary }
[Supported databases](databases.md){ .md-button }

## Why tidydiff?

<div class="grid cards" markdown>

-   :material-database-arrow-down: **Runs where the data is**

    ---

    The diff is one SQL query executed by your database. Only counts and a few sample rows
    travel back to Python.

-   :material-translate: **One plan, every dialect**

    ---

    SQL is generated once with [SQLGlot](https://github.com/tobymao/sqlglot) and transpiled,
    so there are no hand written queries per database to drift apart.

-   :material-swap-horizontal: **Across databases too**

    ---

    Postgres against Snowflake, a dataframe against a SQL Server table: pass `right_con` and
    tidydiff pulls just the needed columns into a local DuckDB.

-   :material-test-tube: **Made for tests and CI**

    ---

    `assert_no_diff` fails a pytest test with a readable report. `to_dict()` gives you JSON for
    pipelines and PR comments.

</div>

## What a diff looks like

```text
DIFF  key=order_id  dialect=duckdb
  rows       left=4  right=4
  only left  1
  only right 1
  changed    2
  unchanged  1
  columns with differences:
    status  1
    amount  1
  sample only left:
    {'order_id': 3, 'status': 'shipped', 'amount': Decimal('12.00')}
  sample only right:
    {'order_id': 4, 'status': 'pending', 'amount': Decimal('99.00')}
  sample changed:
    {'order_id': 1, 'status': ('shipped', 'delivered')}
    {'order_id': 5, 'amount': (Decimal('8.25'), Decimal('8.30'))}
```

## Where it fits

| You want to | Use |
|---|---|
| Check a refactored dbt or SQL model returns the same rows | `diff_tables(old, new, key=..., con=...)` |
| Validate a migration from one database to another | `diff_tables(..., con=source, right_con=target)` |
| Fail CI when a pipeline changes data unexpectedly | `assert_no_diff(...)` in pytest |
| Compare two dataframes | `diff_tables(df_before, df_after, key=...)` |
