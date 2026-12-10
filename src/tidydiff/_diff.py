from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import Any

from sqlglot import exp

from tidydiff import _sql
from tidydiff._connection import Connection, wrap
from tidydiff._local import copy_into, require_duckdb
from tidydiff._result import DiffError, DiffResult, KeyQuality, Samples, SchemaDiff
from tidydiff._source import is_sql, register_frame, to_relation

Source = str | exp.Expr | Any
Runner = Callable[[exp.Expr], list[tuple[Any, ...]]]


class _Side:
    """One side of a diff: a relation and the connection it lives on."""

    def __init__(self, source: Source, con: Any, dialect: str | None) -> None:
        if not is_sql(source):
            con = con if con is not None and hasattr(con, "register") else require_duckdb()
            source = register_frame(con, source)
        if con is None:
            raise ValueError("Pass con=... (a DB-API connection) when comparing tables or queries")
        self.conn: Connection = wrap(con, dialect)
        self.relation = to_relation(source, self.conn.dialect)

    def columns(self, queries: list[str]) -> list[str]:
        sql = _sql.probe_columns(self.relation).sql(dialect=self.conn.dialect)
        queries.append(sql)
        return self.conn.column_names(sql)


def _find(name: str, columns: Sequence[str]) -> str | None:
    """Exact match first, then a unique case-insensitive one (Oracle and Snowflake upper-case)."""
    if name in columns:
        return name
    matches = [c for c in columns if c.casefold() == name.casefold()]
    return matches[0] if len(matches) == 1 else None


class _Columns:
    """Column pairing between the sides; names in results use the left side's spelling."""

    def __init__(
        self,
        left_cols: Sequence[str],
        right_cols: Sequence[str],
        key: Sequence[str],
        columns: Sequence[str] | None,
        exclude: Sequence[str],
    ) -> None:
        self.left: dict[str, str] = {}
        self.right: dict[str, str] = {}
        self.key = tuple(self._pair(k, left_cols, right_cols, "Key column") for k in key)
        skip = {c.casefold() for c in (*self.key, *exclude)}
        if columns is not None:
            chosen = [self._pair(c, left_cols, right_cols, "Column") for c in columns]
            self.schema = SchemaDiff()
        else:
            chosen = [c for c in left_cols if _find(c, right_cols) is not None]
            for c in chosen:
                self._pair(c, left_cols, right_cols, "Column")
            paired_right = set(self.right.values())
            self.schema = SchemaDiff(
                only_left=tuple(
                    c for c in left_cols if c not in self.left and c.casefold() not in skip
                ),
                only_right=tuple(
                    c for c in right_cols if c not in paired_right and c.casefold() not in skip
                ),
            )
        self.compared = tuple(c for c in chosen if c.casefold() not in skip)

    def _pair(
        self, name: str, left_cols: Sequence[str], right_cols: Sequence[str], what: str
    ) -> str:
        lname, rname = _find(name, left_cols), _find(name, right_cols)
        if lname is None or rname is None:
            raise KeyError(f"{what} {name!r} is missing on one side")
        self.left[lname] = lname
        self.right[lname] = rname
        return lname

    def resolve(self, name: str) -> str | None:
        return _find(name, self.compared)

    def names(self) -> list[str]:
        return [*self.key, *self.compared]


def _same_connection(left: _Side, right: _Side) -> bool:
    return left.conn.raw is right.conn.raw


def _localize(
    left: _Side, right: _Side, names: Sequence[str], batch_size: int, queries: list[str]
) -> tuple[Connection, exp.Expr, exp.Expr]:
    """Copy only the needed columns of both sides into one local DuckDB."""
    local = wrap(require_duckdb(), "duckdb")
    tables = ("__tidydiff_left", "__tidydiff_right")
    for side, table in zip((left, right), tables, strict=True):
        sql = side.relation.unnest().sql(dialect=side.conn.dialect)
        queries.append(sql)
        copy_into(local.raw, side.conn, sql, table, batch_size)
    types = [
        dict(local.fetch(f'SELECT column_name, column_type FROM (DESCRIBE "{t}")')) for t in tables
    ]
    as_text = {
        n for n in names if types[0][n] != types[1][n] and "VARCHAR" in (types[0][n], types[1][n])
    }
    relations: list[exp.Expr] = []
    for table in tables:
        projections = [
            exp.alias_(exp.cast(exp.column(n, quoted=True), "VARCHAR"), n, quoted=True)
            if n in as_text
            else exp.column(n, quoted=True)
            for n in names
        ]
        relations.append(
            exp.select(*projections).from_(exp.to_table(table, quoted=True)).subquery()
        )
    return local, relations[0], relations[1]


def diff_tables(
    left: Source,
    right: Source,
    *,
    key: str | Sequence[str],
    con: Any = None,
    dialect: str | None = None,
    right_con: Any = None,
    right_dialect: str | None = None,
    columns: Sequence[str] | None = None,
    exclude: Sequence[str] = (),
    tolerance: Mapping[str, float] | None = None,
    sample: int = 5,
    batch_size: int = 100_000,
) -> DiffResult:
    """Compare two tables, queries or dataframes row by row on ``key``.

    When both sides share a connection, all work runs inside that database as
    SQL generated by SQLGlot, so only counts and sample rows reach Python.
    When ``right_con`` points to another database, only the key and compared
    columns of each side are streamed into a local DuckDB and diffed there.

    Args:
        left: Table name, SELECT query, SQLGlot expression, or a pandas/Polars/Arrow object.
        right: Same as ``left``.
        key: Column or columns that identify a row on both sides.
        con: DB-API connection, SQLAlchemy Engine/Connection or SparkSession holding ``left``
            (and ``right`` unless ``right_con`` is given). Optional when both sides are
            dataframes.
        dialect: SQLGlot dialect of ``con``; detected when omitted.
        right_con: Connection for ``right`` when it lives in another database.
        right_dialect: SQLGlot dialect of ``right_con``; detected when omitted.
        columns: Columns to compare. Defaults to every shared non-key column.
        exclude: Columns to ignore.
        tolerance: Absolute tolerance per numeric column, e.g. ``{"amount": 0.01}``.
        sample: Example rows to fetch per kind of difference; 0 disables samples.
        batch_size: Rows fetched per round trip in cross-database mode.
    """
    keys = (key,) if isinstance(key, str) else tuple(key)
    if not keys:
        raise ValueError("key must name at least one column")
    tol = dict(tolerance or {})
    if con is None and not (is_sql(left) and is_sql(right)):
        con = require_duckdb()
    if right_con is None:
        right_con, right_dialect = con, right_dialect or dialect
    lside = _Side(left, con, dialect)
    rside = _Side(right, right_con, right_dialect)

    queries: list[str] = []
    cols = _Columns(lside.columns(queries), rside.columns(queries), keys, columns, exclude)
    unknown_tol = sorted(n for n in tol if cols.resolve(n) is None)
    if unknown_tol:
        raise KeyError(f"tolerance names columns that are not compared: {unknown_tol}")
    tol = {cols.resolve(n) or n: v for n, v in tol.items()}
    keys, chosen, schema = cols.key, cols.compared, cols.schema
    names = cols.names()
    lside.relation = _sql.select_columns(lside.relation, [cols.left[n] for n in names], names)
    rside.relation = _sql.select_columns(rside.relation, [cols.right[n] for n in names], names)

    if _same_connection(lside, rside):
        conn, lrel, rrel = lside.conn, lside.relation, rside.relation
        label = conn.dialect
    else:
        conn, lrel, rrel = _localize(lside, rside, names, batch_size, queries)
        label = f"{lside.conn.dialect} vs {rside.conn.dialect} (local duckdb)"

    def run(query: exp.Expr) -> list[tuple[Any, ...]]:
        sql = query.sql(dialect=conn.dialect)
        queries.append(sql)
        return conn.fetch(sql)

    left_rows = int(run(_sql.count_rows(lrel))[0][0])
    right_rows = int(run(_sql.count_rows(rrel))[0][0])
    left_keys = KeyQuality(*(int(v) for v in run(_sql.key_quality(lrel, keys))[0]))
    right_keys = KeyQuality(*(int(v) for v in run(_sql.key_quality(rrel, keys))[0]))

    plan = _sql.JoinPlan(lrel, rrel, keys, chosen, tol, conn.full_outer_join)
    only_left, only_right, changed, unchanged, *per_col = (
        int(v or 0) for v in run(plan.summary())[0]
    )

    samples = Samples()
    if sample > 0:
        samples = Samples(
            only_left=_fetch_samples(run, plan, _sql.ONLY_LEFT, sample, only_left),
            only_right=_fetch_samples(run, plan, _sql.ONLY_RIGHT, sample, only_right),
            changed=_fetch_samples(run, plan, _sql.BOTH, sample, changed),
        )

    return DiffResult(
        key=keys,
        columns=chosen,
        left_rows=left_rows,
        right_rows=right_rows,
        only_left=only_left,
        only_right=only_right,
        changed=changed,
        unchanged=unchanged,
        column_mismatches=dict(zip(chosen, per_col, strict=True)),
        schema=schema,
        left_keys=left_keys,
        right_keys=right_keys,
        samples=samples,
        dialect=label,
        queries=tuple(queries),
    )


def _fetch_samples(
    run: Runner, plan: _sql.JoinPlan, side: str, limit: int, count: int
) -> tuple[dict[str, Any], ...]:
    if count == 0:
        return ()
    nkey, ncol = len(plan.key), len(plan.columns)
    out: list[dict[str, Any]] = []
    for row in run(plan.sample(side, limit)):
        values = row[1:]
        record: dict[str, Any] = dict(zip(plan.key, values[:nkey], strict=True))
        triples = values[nkey : nkey + 3 * ncol]
        for i, column in enumerate(plan.columns):
            lv, rv, mismatch = triples[3 * i : 3 * i + 3]
            if side == _sql.ONLY_LEFT:
                record[column] = lv
            elif side == _sql.ONLY_RIGHT:
                record[column] = rv
            elif mismatch:
                record[column] = (lv, rv)
        out.append(record)
    return tuple(out)


def assert_no_diff(left: Source, right: Source, **kwargs: Any) -> DiffResult:
    """Like :func:`diff_tables`, but raise :class:`DiffError` when anything differs."""
    result = diff_tables(left, right, **kwargs)
    if not result.ok:
        raise DiffError(result)
    return result
