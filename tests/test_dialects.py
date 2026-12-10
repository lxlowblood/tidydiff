from __future__ import annotations

import pytest
import sqlglot

from tidydiff import _sql
from tidydiff._connection import wrap
from tidydiff._source import to_relation

DIALECTS = [
    "postgres",
    "snowflake",
    "bigquery",
    "tsql",
    "oracle",
    "databricks",
    "trino",
    "redshift",
]


@pytest.mark.parametrize("dialect", DIALECTS)
def test_generated_sql_round_trips(dialect: str) -> None:
    left = to_relation("analytics.orders", dialect)
    right = to_relation("SELECT * FROM staging.orders WHERE region = 'EU'", dialect)
    plan = _sql.JoinPlan(left, right, ("order_id",), ("status", "amount"), {"amount": 0.01})
    queries = [
        plan.summary(),
        plan.sample(_sql.BOTH, 5),
        _sql.key_quality(left, ("order_id",)),
        _sql.probe_columns(right),
    ]
    for query in queries:
        sql = query.sql(dialect=dialect)
        assert sqlglot.parse_one(sql, read=dialect) is not None


def test_tsql_uses_top() -> None:
    plan = _sql.JoinPlan(to_relation("a", "tsql"), to_relation("b", "tsql"), ("id",), ("x",), {})
    assert "TOP 3" in plan.sample(_sql.ONLY_LEFT, 3).sql(dialect="tsql")


def test_unknown_driver_needs_dialect() -> None:
    with pytest.raises(ValueError, match="dialect="):
        wrap(object(), None)
    assert wrap(object(), "postgres").dialect == "postgres"
