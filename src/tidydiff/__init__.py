"""Fast, in-database diffs of SQL tables, queries and dataframes."""

from tidydiff._diff import assert_no_diff, diff_tables
from tidydiff._result import DiffError, DiffResult, KeyQuality, Samples, SchemaDiff

__all__ = [
    "DiffError",
    "DiffResult",
    "KeyQuality",
    "Samples",
    "SchemaDiff",
    "assert_no_diff",
    "diff_tables",
]
