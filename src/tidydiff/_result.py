from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class SchemaDiff:
    """Columns that exist on only one side."""

    only_left: tuple[str, ...] = ()
    only_right: tuple[str, ...] = ()

    @property
    def ok(self) -> bool:
        return not self.only_left and not self.only_right


@dataclass(frozen=True)
class KeyQuality:
    """Duplicated and NULL key counts for one side."""

    duplicates: int = 0
    nulls: int = 0

    @property
    def ok(self) -> bool:
        return self.duplicates == 0 and self.nulls == 0


@dataclass(frozen=True)
class Samples:
    """A few example rows per kind of difference.

    ``changed`` rows map each differing column to a ``(left, right)`` pair.
    """

    only_left: tuple[dict[str, Any], ...] = ()
    only_right: tuple[dict[str, Any], ...] = ()
    changed: tuple[dict[str, Any], ...] = ()


@dataclass(frozen=True)
class DiffResult:
    """Outcome of :func:`tidydiff.diff_tables`.

    Attributes:
        key: Key columns, spelled as on the left side.
        columns: Compared non-key columns.
        left_rows: Row count of the left side.
        right_rows: Row count of the right side.
        only_left: Keys found only on the left.
        only_right: Keys found only on the right.
        changed: Keys on both sides with at least one differing column.
        unchanged: Keys on both sides with identical values.
        column_mismatches: Differing matched rows per column.
        schema: Columns that exist on one side only.
        left_keys: Duplicated and NULL keys on the left.
        right_keys: Duplicated and NULL keys on the right.
        samples: Example rows per kind of difference.
        dialect: Dialect used, or ``"a vs b (local duckdb)"`` across databases.
        queries: Every SQL statement that ran, in order.
    """

    key: tuple[str, ...]
    columns: tuple[str, ...]
    left_rows: int
    right_rows: int
    only_left: int
    only_right: int
    changed: int
    unchanged: int
    column_mismatches: Mapping[str, int]
    schema: SchemaDiff = field(default_factory=SchemaDiff)
    left_keys: KeyQuality = field(default_factory=KeyQuality)
    right_keys: KeyQuality = field(default_factory=KeyQuality)
    samples: Samples = field(default_factory=Samples)
    dialect: str = ""
    queries: tuple[str, ...] = ()

    @property
    def rows_ok(self) -> bool:
        return self.only_left == 0 and self.only_right == 0 and self.changed == 0

    @property
    def ok(self) -> bool:
        """True when rows, schema and keys all match."""
        return self.rows_ok and self.schema.ok and self.left_keys.ok and self.right_keys.ok

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["column_mismatches"] = dict(self.column_mismatches)
        data["ok"] = self.ok
        return data

    def summary(self) -> str:
        status = "MATCH" if self.ok else "DIFF"
        lines = [
            f"{status}  key={', '.join(self.key)}  dialect={self.dialect}",
            f"  rows       left={self.left_rows:,}  right={self.right_rows:,}",
            f"  only left  {self.only_left:,}",
            f"  only right {self.only_right:,}",
            f"  changed    {self.changed:,}",
            f"  unchanged  {self.unchanged:,}",
        ]
        mismatched = {c: n for c, n in self.column_mismatches.items() if n}
        if mismatched:
            lines.append("  columns with differences:")
            width = max(len(c) for c in mismatched)
            lines.extend(f"    {c.ljust(width)}  {n:,}" for c, n in mismatched.items())
        if self.schema.only_left:
            lines.append(f"  columns only in left:  {', '.join(self.schema.only_left)}")
        if self.schema.only_right:
            lines.append(f"  columns only in right: {', '.join(self.schema.only_right)}")
        for side, quality in (("left", self.left_keys), ("right", self.right_keys)):
            if quality.duplicates:
                lines.append(f"  {side} has {quality.duplicates:,} duplicated key values")
            if quality.nulls:
                lines.append(f"  {side} has {quality.nulls:,} rows with a NULL key")
        for label, rows in (
            ("only left", self.samples.only_left),
            ("only right", self.samples.only_right),
            ("changed", self.samples.changed),
        ):
            if rows:
                lines.append(f"  sample {label}:")
                lines.extend(f"    {row}" for row in rows)
        return "\n".join(lines)

    def __str__(self) -> str:
        return self.summary()


class DiffError(AssertionError):
    """Raised by :func:`tidydiff.assert_no_diff`; carries the full result."""

    def __init__(self, result: DiffResult) -> None:
        super().__init__(result.summary())
        self.result = result
