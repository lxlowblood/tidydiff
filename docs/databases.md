# Supported databases

`con` (and `right_con`) accept a DB-API 2.0 connection, a SQLAlchemy `Engine` or `Connection`,
or a `SparkSession`. tidydiff picks the SQL dialect from the driver; pass `dialect=` with any
[SQLGlot dialect](https://sqlglot.com/sqlglot/dialects.html) to override it.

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

"SQL checked" means the generated statements parse back in that dialect; it has not run on a
live server yet. Reports for these are very welcome.

## Connection examples

=== "PostgreSQL"

    ```python
    import psycopg

    con = psycopg.connect("postgresql://user:pass@localhost/app")
    ```

=== "SQL Server"

    ```python
    import pyodbc

    con = pyodbc.connect("DRIVER={ODBC Driver 18 for SQL Server};SERVER=...;DATABASE=...")
    ```

=== "Snowflake"

    ```python
    import snowflake.connector

    con = snowflake.connector.connect(account="...", user="...", warehouse="...")
    ```

=== "BigQuery"

    ```python
    from google.cloud import bigquery
    from google.cloud.bigquery import dbapi

    con = dbapi.connect(bigquery.Client(project="my-project"))
    ```

=== "Spark"

    ```python
    from pyspark.sql import SparkSession

    con = SparkSession.builder.getOrCreate()
    ```

=== "SQLAlchemy"

    ```python
    import sqlalchemy as sa

    con = sa.create_engine("mysql+pymysql://user:pass@localhost/app")
    ```

## Database quirks handled for you

| Database | Quirk | What tidydiff does |
|---|---|---|
| MySQL, MariaDB, SQLite < 3.39 | No `FULL OUTER JOIN` | Two `LEFT JOIN`s glued with `UNION ALL` |
| ClickHouse | Joins fill defaults, not `NULL` | Presence flags decide which side a row is on |
| Oracle, Snowflake | Unquoted names become upper case | Columns are paired case-insensitively |
| MySQL, SQL Server | Every derived table needs an alias | All subqueries are aliased |
| Oracle | Quoted aliases are case sensitive | Aliases are quoted consistently |
| SQL Server | No `LIMIT`, no boolean literals | `TOP n`, `1 = 0` via SQLGlot |
| pyodbc | Same driver for many databases | Dialect read from the DBMS name |
