from __future__ import annotations

import importlib
from collections.abc import Generator, Sequence
from contextlib import contextmanager
from typing import Any

_DIALECT_BY_MODULE = {
    "duckdb": "duckdb",
    "_duckdb": "duckdb",
    "sqlite3": "sqlite",
    "_sqlite3": "sqlite",
    "psycopg": "postgres",
    "psycopg2": "postgres",
    "pg8000": "postgres",
    "adbc_driver_postgresql": "postgres",
    "adbc_driver_sqlite": "sqlite",
    "adbc_driver_snowflake": "snowflake",
    "adbc_driver_bigquery": "bigquery",
    "redshift_connector": "redshift",
    "snowflake": "snowflake",
    "google": "bigquery",
    "pymysql": "mysql",
    "MySQLdb": "mysql",
    "mysql": "mysql",
    "mariadb": "mysql",
    "pymssql": "tsql",
    "mssql_python": "tsql",
    "oracledb": "oracle",
    "cx_Oracle": "oracle",
    "clickhouse_connect": "clickhouse",
    "clickhouse_driver": "clickhouse",
    "databricks": "databricks",
    "trino": "trino",
    "prestodb": "presto",
    "pyathena": "athena",
    "pyhive": "hive",
    "teradatasql": "teradata",
    "pyexasol": "exasol",
    "pyspark": "spark",
}

_DIALECT_BY_SQLALCHEMY = {
    "postgresql": "postgres",
    "mssql": "tsql",
    "mariadb": "mysql",
    "clickhousedb": "clickhouse",
    "awsathena": "athena",
    "teradatasql": "teradata",
    "databricks": "databricks",
}

_DIALECT_BY_DBMS_NAME = {
    "sql server": "tsql",
    "postgresql": "postgres",
    "mysql": "mysql",
    "mariadb": "mysql",
    "oracle": "oracle",
    "snowflake": "snowflake",
    "teradata": "teradata",
    "databricks": "databricks",
    "spark": "spark",
    "redshift": "redshift",
    "exasol": "exasol",
    "sqlite": "sqlite",
}

_ARROW_FETCHERS = ("fetch_arrow_table", "fetch_arrow_all", "fetchall_arrow")


def _sqlite_has_full_join() -> bool:
    import sqlite3  # noqa: PLC0415

    return sqlite3.sqlite_version_info >= (3, 39)


def _odbc_dialect(con: Any) -> str | None:
    try:
        name = str(con.getinfo(17)).lower()
    except Exception:
        return None
    return next((d for key, d in _DIALECT_BY_DBMS_NAME.items() if key in name), None)


class Connection:
    """Uniform access to a DB-API connection."""

    def __init__(self, raw: Any, dialect: str) -> None:
        self.raw = raw
        self.dialect = dialect

    @property
    def full_outer_join(self) -> bool:
        if self.dialect == "mysql":
            return False
        return self.dialect != "sqlite" or _sqlite_has_full_join()

    @contextmanager
    def cursor(self, sql: str) -> Generator[Any]:
        if hasattr(self.raw, "execute"):
            yield self.raw.execute(sql)
            return
        cursor = self.raw.cursor()
        try:
            cursor.execute(sql)
            yield cursor
        finally:
            cursor.close()

    def fetch(self, sql: str) -> list[tuple[Any, ...]]:
        with self.cursor(sql) as cursor:
            return [tuple(row) for row in cursor.fetchall()]

    def column_names(self, sql: str) -> list[str]:
        with self.cursor(sql) as cursor:
            cursor.fetchall()
            description: Sequence[Sequence[Any]] = cursor.description or ()
            return [str(col[0]) for col in description]

    def fetch_columns(self, sql: str, batch_size: int) -> dict[str, list[Any]]:
        """Run ``sql`` and return its result column by column."""
        with self.cursor(sql) as cursor:
            rows: list[Sequence[Any]] = []
            while batch := cursor.fetchmany(batch_size):
                rows.extend(batch)
            description: Sequence[Sequence[Any]] = cursor.description or ()
        names = [str(col[0]) for col in description]
        return {name: [row[i] for row in rows] for i, name in enumerate(names)}

    def to_arrow(self, sql: str, batch_size: int) -> Any:
        if self.dialect == "duckdb" and hasattr(self.raw, "sql"):
            return self.raw.sql(sql).to_arrow_table()
        if not hasattr(self.raw, "execute"):
            with self.cursor(sql) as cursor:
                fetcher = next(
                    (getattr(cursor, f) for f in _ARROW_FETCHERS if hasattr(cursor, f)), None
                )
                if fetcher is not None:
                    table = fetcher()
                    if table is not None:
                        return table
        return _arrow_from_columns(self.fetch_columns(sql, batch_size))


class SqlAlchemyConnection(Connection):
    """A SQLAlchemy Engine or Connection."""

    @contextmanager
    def cursor(self, sql: str) -> Generator[Any]:
        if hasattr(self.raw, "exec_driver_sql"):
            yield _SaResult(self.raw.exec_driver_sql(sql))
            return
        with self.raw.connect() as conn:
            yield _SaResult(conn.exec_driver_sql(sql))

    def to_arrow(self, sql: str, batch_size: int) -> Any:
        return _arrow_from_columns(self.fetch_columns(sql, batch_size))


class _SaResult:
    def __init__(self, result: Any) -> None:
        self._result = result
        self.description = [(k,) for k in result.keys()] if result.returns_rows else None  # noqa: SIM118

    def fetchall(self) -> list[Any]:
        return list(self._result.fetchall())

    def fetchmany(self, size: int) -> list[Any]:
        return list(self._result.fetchmany(size))


class SparkConnection(Connection):
    """A SparkSession (classic or Spark Connect)."""

    def fetch(self, sql: str) -> list[tuple[Any, ...]]:
        return [tuple(row) for row in self.raw.sql(sql).collect()]

    def column_names(self, sql: str) -> list[str]:
        return list(self.raw.sql(sql).columns)

    def fetch_columns(self, sql: str, batch_size: int) -> dict[str, list[Any]]:
        frame = self.raw.sql(sql)
        rows = frame.collect()
        return {name: [row[i] for row in rows] for i, name in enumerate(frame.columns)}

    def to_arrow(self, sql: str, batch_size: int) -> Any:
        return self.raw.sql(sql).toArrow()


def _arrow_from_columns(columns: dict[str, list[Any]]) -> Any:
    pa: Any = importlib.import_module("pyarrow")
    arrays: dict[str, Any] = {}
    for name, values in columns.items():
        try:
            arrays[name] = pa.array(values)
        except (pa.ArrowInvalid, pa.ArrowTypeError):
            arrays[name] = pa.array([None if v is None else str(v) for v in values])
    return pa.table(arrays)


def _is_sqlalchemy(con: Any) -> bool:
    return type(con).__module__.startswith("sqlalchemy") and hasattr(con, "dialect")


def _is_spark(con: Any) -> bool:
    return type(con).__name__ == "SparkSession"


def detect_dialect(con: Any) -> str | None:
    if _is_sqlalchemy(con):
        name = str(con.dialect.name)
        return _DIALECT_BY_SQLALCHEMY.get(name, name)
    root = type(con).__module__.split(".")[0]
    if root == "pyodbc":
        return _odbc_dialect(con)
    return _DIALECT_BY_MODULE.get(root)


def wrap(con: Any, dialect: str | None) -> Connection:
    if isinstance(con, Connection):
        return con
    resolved = dialect or detect_dialect(con)
    if resolved is None:
        raise ValueError(
            f"Cannot detect the SQL dialect of {type(con).__module__}.{type(con).__name__}; "
            "pass dialect=..., for example dialect='postgres'"
        )
    if _is_sqlalchemy(con):
        return SqlAlchemyConnection(con, resolved)
    if _is_spark(con):
        return SparkConnection(con, resolved)
    return Connection(con, resolved)
