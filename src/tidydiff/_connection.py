from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

_DIALECT_BY_MODULE = {
    "duckdb": "duckdb",
    "_duckdb": "duckdb",
    "sqlite3": "sqlite",
    "_sqlite3": "sqlite",
    "psycopg": "postgres",
    "psycopg2": "postgres",
    "snowflake": "snowflake",
    "pymysql": "mysql",
    "MySQLdb": "mysql",
    "mysql": "mysql",
    "google": "bigquery",
    "databricks": "databricks",
    "trino": "trino",
    "clickhouse_connect": "clickhouse",
    "oracledb": "oracle",
    "redshift_connector": "redshift",
}


def detect_dialect(con: Any) -> str | None:
    root = type(con).__module__.split(".")[0]
    return _DIALECT_BY_MODULE.get(root)


@dataclass(frozen=True)
class Connection:
    raw: Any
    dialect: str

    def _execute(self, sql: str) -> Any:
        if hasattr(self.raw, "execute"):
            return self.raw.execute(sql)
        cursor = self.raw.cursor()
        cursor.execute(sql)
        return cursor

    def fetch(self, sql: str) -> list[tuple[Any, ...]]:
        cursor = self._execute(sql)
        return [tuple(row) for row in cursor.fetchall()]

    def fetch_columns(self, sql: str, batch_size: int) -> dict[str, list[Any]]:
        """Run ``sql`` and return its result column by column."""
        cursor = self._execute(sql)
        description: Sequence[Sequence[Any]] = cursor.description or ()
        names = [str(col[0]) for col in description]
        columns: list[list[Any]] = [[] for _ in names]
        while rows := cursor.fetchmany(batch_size):
            for row in rows:
                for i, value in enumerate(row):
                    columns[i].append(value)
        return dict(zip(names, columns, strict=True))

    def column_names(self, sql: str) -> list[str]:
        cursor = self._execute(sql)
        description: Sequence[Sequence[Any]] = cursor.description or ()
        cursor.fetchall()
        return [str(col[0]) for col in description]


def wrap(con: Any, dialect: str | None) -> Connection:
    resolved = dialect or detect_dialect(con)
    if resolved is None:
        raise ValueError(
            f"Cannot detect the SQL dialect of {type(con).__module__}.{type(con).__name__}; "
            "pass dialect=..., for example dialect='postgres'"
        )
    return Connection(con, resolved)
