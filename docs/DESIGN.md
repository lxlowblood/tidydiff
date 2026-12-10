# Design notes

## Why another data diff tool

[data-diff](https://github.com/datafold/data-diff) was archived by Datafold in May 2024 to focus
on their paid cloud product. Its hardest part was a hand written driver and hashing scheme per
database. The remaining options each cover part of the space:

| Tool | Diff inside the database | Across databases | Dataframes | Notes |
|---|---|---|---|---|
| reladiff | Yes | Yes (hash bisection) | No | Fork of data-diff, inherits its per-database code |
| datacompy | Snowflake only | No | pandas, Polars, Spark | Pulls data into memory |
| SQLMesh table_diff | Yes | Paid cloud only | No | Needs a SQLMesh project |
| dbt-audit-helper | Yes | No | No | dbt macros |
| Google DVT | Yes | Yes | No | Heavy, YAML driven |
| tidydiff | Yes | Yes (local DuckDB) | Yes | One SQLGlot plan for every dialect |

## The SQL plan

Each side is wrapped as `SELECT key, columns, 1 AS presence_flag FROM side`. The two are
joined on the key with a `FULL OUTER JOIN` (or its `LEFT JOIN` emulation), and every compared
column gets a mismatch flag:

```sql
CASE
  WHEN l.c IS NULL AND r.c IS NULL THEN 0
  WHEN l.c IS NULL OR  r.c IS NULL THEN 1
  WHEN l.c = r.c                   THEN 0  -- or ABS(l.c - r.c) <= tolerance
  ELSE 1
END
```

One aggregate query sums those flags into the counts. Sample queries filter the same joined
rows. The plan is built as a SQLGlot expression tree and rendered per dialect, never by string
concatenation.

## Cross-database mode

Hash bisection needs every database to produce byte identical hashes for the same value, across
floats, decimals, timestamps, time zones and collations. That is where data-diff spent most of
its code. tidydiff instead copies only the key and compared columns into DuckDB through Arrow
and reuses the same plan. Checksum segments may come later as an optimisation for very large
tables, with this path as the fallback.
