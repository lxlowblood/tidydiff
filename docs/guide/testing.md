# Testing and CI

## pytest

```python
from tidydiff import assert_no_diff


def test_revenue_model_refactor(warehouse):
    assert_no_diff(
        "analytics.revenue",
        "analytics.revenue_v2",
        key="day",
        con=warehouse,
        tolerance={"revenue": 0.01},
    )
```

`assert_no_diff` takes the same arguments as `diff_tables` and raises `DiffError`, a subclass of
`AssertionError`. pytest prints the full summary, samples included. The result is on
`err.result` if you catch it.

## JSON for pipelines

```python
import json

result = diff_tables(...)
print(json.dumps(result.to_dict(), default=str, indent=2))
```

`to_dict()` contains every count, the schema and key checks, samples, the SQL that ran and
`ok`.

## Gate a job

```python
import sys

result = diff_tables(...)
print(result)
sys.exit(0 if result.ok else 1)
```

## What counts as a failure

`result.ok` is `True` only when all of these hold:

- no rows on one side only, no changed rows;
- no columns on one side only (unless you passed `columns=`);
- no duplicated or NULL keys on either side.

Use `result.rows_ok` to check rows alone.
