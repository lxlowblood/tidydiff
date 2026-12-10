from __future__ import annotations

import os
from collections.abc import Callable
from typing import Any

HOST = os.environ.get("TIDYDIFF_DB_HOST", "127.0.0.1")
PASSWORD = "tidydiff"


def postgres() -> Any:
    import psycopg  # noqa: PLC0415

    return psycopg.connect(
        host=HOST, user="postgres", password=PASSWORD, dbname="postgres", autocommit=True
    )


def mysql(port: int = 3306) -> Any:
    import pymysql  # noqa: PLC0415

    return pymysql.connect(
        host=HOST, port=port, user="root", password=PASSWORD, database="tidydiff", autocommit=True
    )


def mariadb() -> Any:
    return mysql(port=3307)


def sqlserver() -> Any:
    import pymssql  # noqa: PLC0415

    return pymssql.connect(
        server=HOST, user="sa", password="Tidydiff#2026", database="master", autocommit=True
    )


def oracle() -> Any:
    import oracledb  # noqa: PLC0415

    con = oracledb.connect(user="tidydiff", password=PASSWORD, dsn=f"{HOST}:1521/FREEPDB1")
    con.autocommit = True
    return con


def clickhouse() -> Any:
    from clickhouse_connect import dbapi  # noqa: PLC0415

    return dbapi.connect(host=HOST, port=8123, username="default", password=PASSWORD)


def trino() -> Any:
    from trino import dbapi  # noqa: PLC0415

    return dbapi.connect(host=HOST, port=8080, user="tidydiff", catalog="memory", schema="default")


def postgres_sqlalchemy() -> Any:
    import sqlalchemy as sa  # noqa: PLC0415

    url = f"postgresql+psycopg://postgres:{PASSWORD}@{HOST}/postgres"
    return sa.create_engine(url, isolation_level="AUTOCOMMIT")


def mysql_sqlalchemy() -> Any:
    import sqlalchemy as sa  # noqa: PLC0415

    url = f"mysql+pymysql://root:{PASSWORD}@{HOST}:3306/tidydiff"
    return sa.create_engine(url, isolation_level="AUTOCOMMIT")


def spark() -> Any:
    import tempfile  # noqa: PLC0415

    from pyspark.sql import SparkSession  # noqa: PLC0415

    return (
        SparkSession.builder.master("local[1]")
        .config("spark.sql.warehouse.dir", tempfile.mkdtemp(prefix="tidydiff-spark-"))
        .config("spark.ui.enabled", "false")
        .config("spark.sql.shuffle.partitions", "2")
        .getOrCreate()
    )


BACKENDS: dict[str, Callable[[], Any]] = {
    "postgres": postgres,
    "mysql": mysql,
    "mariadb": mariadb,
    "sqlserver": sqlserver,
    "oracle": oracle,
    "clickhouse": clickhouse,
    "trino": trino,
    "postgres-sqlalchemy": postgres_sqlalchemy,
    "mysql-sqlalchemy": mysql_sqlalchemy,
    "spark": spark,
}
