from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from sqlglot import exp

LEFT, RIGHT = "l", "r"
SIDE = "__td_side"
LEFT_FLAG, RIGHT_FLAG = "__td_l", "__td_r"
ONLY_LEFT, ONLY_RIGHT, BOTH = "L", "R", "B"


def _col(name: str, table: str | None = None) -> exp.Column:
    return exp.column(name, table=table, quoted=True)


def _alias(expression: exp.Expr, name: str) -> exp.Expr:
    return exp.alias_(expression, name, quoted=True)


def _int(value: int) -> exp.Expr:
    return exp.Literal.number(value)


def _sum(expression: exp.Expr) -> exp.Expr:
    return exp.func("COALESCE", exp.Sum(this=expression), _int(0))


def _when_sum(condition: exp.Expr) -> exp.Expr:
    return _sum(exp.Case().when(condition, _int(1)).else_(_int(0)))


def count_rows(relation: exp.Expr) -> exp.Select:
    return exp.select(exp.Count(this=exp.Star())).from_(_aliased(relation, "t"))


def select_columns(
    relation: exp.Expr, names: Sequence[str], aliases: Sequence[str]
) -> exp.Subquery:
    """Keep only ``names`` and rename them to ``aliases``."""
    projections = [
        _col(n) if n == a else _alias(_col(n), a) for n, a in zip(names, aliases, strict=True)
    ]
    return exp.select(*projections).from_(_aliased(relation, "t")).subquery()


def probe_columns(relation: exp.Expr) -> exp.Select:
    return exp.select(exp.Star()).from_(_aliased(relation, "t")).where(exp.false())


def _aliased(relation: exp.Expr, alias: str) -> exp.Expr:
    rel = relation.copy()
    if isinstance(rel, exp.Subquery | exp.Table):
        rel.set("alias", exp.TableAlias(this=exp.to_identifier(alias, quoted=True)))
        return rel
    return exp.alias_(rel, alias, quoted=True, table=True)


def key_quality(relation: exp.Expr, key: Sequence[str]) -> exp.Select:
    """Count duplicated key values and rows whose key has a NULL."""
    grouped = (
        exp.select(*(_col(k) for k in key))
        .from_(_aliased(relation, "t"))
        .group_by(*(_col(k) for k in key))
        .having(exp.GT(this=exp.Count(this=exp.Star()), expression=_int(1)))
    )
    duplicates = exp.select(exp.Count(this=exp.Star())).from_(_aliased(grouped.subquery(), "d"))
    any_null = exp.or_(*(exp.Is(this=_col(k), expression=exp.null()) for k in key))
    nulls = exp.select(exp.Count(this=exp.Star())).from_(_aliased(relation, "t")).where(any_null)
    return exp.select(
        _alias(duplicates.subquery(), "duplicates"), _alias(nulls.subquery(), "nulls")
    )


@dataclass(frozen=True)
class JoinPlan:
    left: exp.Expr
    right: exp.Expr
    key: tuple[str, ...]
    columns: tuple[str, ...]
    tolerance: Mapping[str, float]
    full_outer: bool = True

    def _side_input(self, relation: exp.Expr, flag: str) -> exp.Subquery:
        names = [*self.key, *self.columns]
        select = exp.select(*(_col(n) for n in names), _alias(_int(1), flag))
        return select.from_(_aliased(relation, "t")).subquery()

    def _mismatch(self, name: str) -> exp.Case:
        lc, rc = _col(name, LEFT), _col(name, RIGHT)
        tol = self.tolerance.get(name)
        if tol is None:
            equal: exp.Expr = exp.EQ(this=lc, expression=rc)
        else:
            diff = exp.Abs(this=exp.Sub(this=lc.copy(), expression=rc.copy()))
            equal = exp.LTE(this=diff, expression=exp.Literal.number(tol))
        both_null = exp.and_(
            exp.Is(this=lc.copy(), expression=exp.null()),
            exp.Is(this=rc.copy(), expression=exp.null()),
        )
        one_null = exp.or_(
            exp.Is(this=lc.copy(), expression=exp.null()),
            exp.Is(this=rc.copy(), expression=exp.null()),
        )
        return (
            exp.Case()
            .when(both_null, _int(0))
            .when(one_null, _int(1))
            .when(equal, _int(0))
            .else_(_int(1))
        )

    def _absent(self, flag: str, table: str) -> exp.Expr:
        """True when the row has no match on ``table``; works where joins fill defaults."""
        return exp.EQ(this=exp.func("COALESCE", _col(flag, table), _int(0)), expression=_int(0))

    def _projections(self) -> list[exp.Expr]:
        side = (
            exp.Case()
            .when(self._absent(LEFT_FLAG, LEFT), exp.Literal.string(ONLY_RIGHT))
            .when(self._absent(RIGHT_FLAG, RIGHT), exp.Literal.string(ONLY_LEFT))
            .else_(exp.Literal.string(BOTH))
        )
        projections: list[exp.Expr] = [_alias(side, SIDE)]
        for i, k in enumerate(self.key):
            key = (
                exp.Case().when(self._absent(LEFT_FLAG, LEFT), _col(k, RIGHT)).else_(_col(k, LEFT))
            )
            projections.append(_alias(key, f"k{i}"))
        for i, c in enumerate(self.columns):
            projections.append(_alias(_col(c, LEFT), f"l{i}"))
            projections.append(_alias(_col(c, RIGHT), f"r{i}"))
            projections.append(_alias(self._mismatch(c), f"m{i}"))
        return projections

    def joined(self) -> exp.Query:
        """One row per matched or unmatched key, with a mismatch flag per column."""
        on = exp.and_(*(exp.EQ(this=_col(k, LEFT), expression=_col(k, RIGHT)) for k in self.key))
        left = self._side_input(self.left, LEFT_FLAG)
        left.set("alias", exp.TableAlias(this=exp.to_identifier(LEFT, quoted=True)))
        right = self._side_input(self.right, RIGHT_FLAG)
        right.set("alias", exp.TableAlias(this=exp.to_identifier(RIGHT, quoted=True)))
        if self.full_outer:
            return (
                exp.select(*self._projections())
                .from_(left)
                .join(right, on=on, join_type="FULL OUTER")
            )
        matched = (
            exp.select(*self._projections())
            .from_(left.copy())
            .join(right.copy(), on=on.copy(), join_type="LEFT")
        )
        right_only = (
            exp.select(*self._projections())
            .from_(right)
            .join(left, on=on, join_type="LEFT")
            .where(self._absent(LEFT_FLAG, LEFT))
        )
        return exp.union(matched, right_only, distinct=False)

    def _changed(self) -> exp.Expr:
        if not self.columns:
            return exp.false()
        total: exp.Expr = _col("m0", "j")
        for i in range(1, len(self.columns)):
            total = exp.Add(this=total, expression=_col(f"m{i}", "j"))
        return exp.GT(this=exp.paren(total, copy=False), expression=_int(0))

    def _is(self, side: str) -> exp.EQ:
        return exp.EQ(this=_col(SIDE, "j"), expression=exp.Literal.string(side))

    def summary(self) -> exp.Select:
        both = self._is(BOTH)
        projections: list[exp.Expr] = [
            _alias(_when_sum(self._is(ONLY_LEFT)), "only_left"),
            _alias(_when_sum(self._is(ONLY_RIGHT)), "only_right"),
            _alias(_when_sum(exp.and_(both.copy(), self._changed())), "changed"),
            _alias(_when_sum(exp.and_(both.copy(), exp.not_(self._changed()))), "unchanged"),
        ]
        for i in range(len(self.columns)):
            flag = exp.and_(both.copy(), exp.EQ(this=_col(f"m{i}", "j"), expression=_int(1)))
            projections.append(_alias(_when_sum(flag), f"c{i}"))
        return exp.select(*projections).from_(_aliased(self.joined().subquery(), "j"))

    def sample(self, side: str, limit: int) -> exp.Select:
        condition: exp.Expr = self._is(side)
        if side == BOTH:
            condition = exp.and_(condition, self._changed())
        return (
            exp.select(exp.Star())
            .from_(_aliased(self.joined().subquery(), "j"))
            .where(condition)
            .order_by(*(_col(f"k{i}", "j") for i in range(len(self.key))))
            .limit(limit)
        )
