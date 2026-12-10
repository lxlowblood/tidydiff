# Getting started

## Install

=== "uv"

    ```bash
    uv add tidydiff            # SQL tables over your own connection
    uv add "tidydiff[duckdb]"  # also dataframes and cross-database diffs
    ```

=== "pip"

    ```bash
    pip install tidydiff
    pip install "tidydiff[duckdb]"
    ```

tidydiff needs Python 3.11+. Its only required dependency is SQLGlot; database drivers are
yours to pick.

## Your first diff

```python
--8 < --"examples/getting_started.py:1:16"
```

```text
DIFF  key=order_id  dialect=duckdb
  rows       left=4  right=4
  only left  1
  only right 1
  changed    2
  unchanged  1
  columns with differences:
    status  1
    amount  1
  sample only left:
    {'order_id': 3, 'status': 'shipped', 'amount': Decimal('12.00')}
  sample only right:
    {'order_id': 4, 'status': 'pending', 'amount': Decimal('99.00')}
  sample changed:
    {'order_id': 1, 'status': ('shipped', 'delivered')}
    {'order_id': 5, 'amount': (Decimal('8.25'), Decimal('8.30'))}
```

How to read it:

- **only left / only right**: keys that exist on one side only.
- **changed**: keys on both sides with at least one different value.
- **columns with differences**: how many matched rows differ in each column.
- **samples**: a few example rows per kind of difference. Changed rows show `(left, right)`.

## Use the result in code

`diff_tables` returns a [`DiffResult`](api.md):

```python
result.ok  # False
result.changed  # 2
result.column_mismatches  # {'status': 1, 'amount': 1}
result.samples.changed  # ({'order_id': 1, 'status': ('shipped', 'delivered')}, ...)
result.to_dict()  # plain dict, ready for json.dumps
result.queries  # the exact SQL that ran
```

## Ignore tiny numeric differences

```python
diff_tables("orders", "orders_v2", key="order_id", con=con, tolerance={"amount": 0.1})
# column_mismatches == {'status': 1, 'amount': 0}
```

## Next steps

- [Comparing in one database](guide/same-database.md): queries, keys, columns, tolerance.
- [Comparing across databases](guide/cross-database.md): migrations and dataframes.
- [Testing and CI](guide/testing.md): `assert_no_diff` and JSON output.
