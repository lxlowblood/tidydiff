from __future__ import annotations

import itertools
from typing import Any

import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError

_counter = itertools.count()


def is_sql(obj: object) -> bool:
    return isinstance(obj, str | exp.Expr)


def to_relation(source: str | exp.Expr, dialect: str) -> exp.Expr:
    """Turn a table name or a query into something usable in a FROM clause."""
    if isinstance(source, exp.Expr):
        parsed = source
    else:
        text = source.strip().rstrip(";")
        try:
            parsed = sqlglot.parse_one(text, read=dialect)
        except ParseError:
            return exp.to_table(text, dialect=dialect)
        if not isinstance(parsed, exp.Query):
            return exp.to_table(text, dialect=dialect)
    if isinstance(parsed, exp.Query):
        return parsed.subquery()
    return parsed


def register_frame(con: Any, frame: Any) -> str:
    """Expose a pandas, Polars or Arrow object to DuckDB under a fresh view name."""
    name = f"__tidydiff_frame_{next(_counter)}"
    con.register(name, frame)
    return name
