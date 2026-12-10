from __future__ import annotations

from typing import Any

import pytest

from tidydiff import DiffError, assert_no_diff, diff_tables


def test_counts_and_column_mismatches(con: Any) -> None:
    result = diff_tables("customers_old", "customers_new", key="customer_id", con=con)
    assert (result.left_rows, result.right_rows) == (4, 4)
    assert (result.only_left, result.only_right) == (1, 1)
    assert (result.changed, result.unchanged) == (2, 1)
    assert result.column_mismatches == {"name": 0, "country": 1, "balance": 1}
    assert not result.ok


def test_samples(con: Any) -> None:
    result = diff_tables("customers_old", "customers_new", key="customer_id", con=con)
    assert result.samples.only_left == (
        {"customer_id": 4, "name": "Dave", "country": "US", "balance": 42.10},
    )
    assert result.samples.only_right[0]["customer_id"] == 5
    assert result.samples.changed == (
        {"customer_id": 2, "country": ("UK", "FR")},
        {"customer_id": 3, "balance": (None, 15.00)},
    )


def test_identical_tables_match(con: Any) -> None:
    result = assert_no_diff("customers_old", "customers_old", key="customer_id", con=con)
    assert result.ok
    assert result.unchanged == 4
    assert "MATCH" in result.summary()


def test_assert_no_diff_raises_with_result(con: Any) -> None:
    with pytest.raises(DiffError) as info:
        assert_no_diff("customers_old", "customers_new", key="customer_id", con=con)
    assert info.value.result.changed == 2
    assert "country" in str(info.value)


def test_queries_as_sources(con: Any) -> None:
    result = diff_tables(
        "SELECT * FROM customers_old WHERE customer_id <= 3",
        "SELECT * FROM customers_new WHERE customer_id <= 3;",
        key=["customer_id"],
        con=con,
        columns=["name", "balance"],
    )
    assert (result.only_left, result.only_right, result.changed) == (0, 0, 1)
    assert result.columns == ("name", "balance")


def test_exclude(con: Any) -> None:
    result = diff_tables(
        "customers_old", "customers_new", key="customer_id", con=con, exclude=["country"]
    )
    assert "country" not in result.column_mismatches
    assert result.changed == 1


def test_tolerance(con: Any) -> None:
    con.execute("UPDATE customers_new SET balance = 120.504 WHERE customer_id = 1")
    strict = diff_tables("customers_old", "customers_new", key="customer_id", con=con)
    loose = diff_tables(
        "customers_old", "customers_new", key="customer_id", con=con, tolerance={"balance": 0.01}
    )
    assert strict.column_mismatches["balance"] == 2
    assert loose.column_mismatches["balance"] == 1


def test_composite_key(con: Any) -> None:
    result = diff_tables("customers_old", "customers_new", key=("customer_id", "country"), con=con)
    assert (result.only_left, result.only_right) == (2, 2)
    assert result.samples.only_left[0] == {
        "customer_id": 2,
        "country": "UK",
        "name": "Bob",
        "balance": 80.0,
    }


def test_schema_difference(con: Any) -> None:
    con.execute("ALTER TABLE customers_new ADD COLUMN email TEXT")
    result = diff_tables("customers_old", "customers_new", key="customer_id", con=con)
    assert result.schema.only_right == ("email",)
    assert "email" not in result.columns
    assert "columns only in right: email" in result.summary()


def test_duplicate_and_null_keys(con: Any) -> None:
    con.execute("INSERT INTO customers_new VALUES (1, 'Alice', 'US', 1.0)")
    con.execute("INSERT INTO customers_new VALUES (NULL, 'Ghost', 'US', 1.0)")
    result = diff_tables("customers_old", "customers_new", key="customer_id", con=con)
    assert result.right_keys.duplicates == 1
    assert result.right_keys.nulls == 1
    assert result.left_keys.ok
    assert not result.ok


def test_disable_samples(con: Any) -> None:
    result = diff_tables("customers_old", "customers_new", key="customer_id", con=con, sample=0)
    assert result.samples.changed == ()


def test_to_dict_is_plain(con: Any) -> None:
    data = diff_tables("customers_old", "customers_new", key="customer_id", con=con).to_dict()
    assert data["ok"] is False
    assert data["schema"] == {"only_left": (), "only_right": ()}
    assert data["queries"]


def test_empty_tables(con: Any) -> None:
    result = diff_tables(
        "SELECT * FROM customers_old WHERE 1 = 0",
        "SELECT * FROM customers_new WHERE 1 = 0",
        key="customer_id",
        con=con,
    )
    assert result.ok
    assert result.unchanged == 0


@pytest.mark.parametrize(
    ("kwargs", "error"),
    [
        ({"key": "missing"}, KeyError),
        ({"key": []}, ValueError),
        ({"key": "customer_id", "columns": ["nope"]}, KeyError),
        ({"key": "customer_id", "tolerance": {"name": 1.0}, "exclude": ["name"]}, KeyError),
    ],
)
def test_bad_arguments(con: Any, kwargs: dict[str, Any], error: type[Exception]) -> None:
    with pytest.raises(error):
        diff_tables("customers_old", "customers_new", con=con, **kwargs)


def test_without_full_outer_join(con: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from tidydiff._connection import Connection  # noqa: PLC0415

    monkeypatch.setattr(Connection, "full_outer_join", property(lambda _self: False))
    result = diff_tables("customers_old", "customers_new", key="customer_id", con=con)
    assert (result.only_left, result.only_right, result.changed, result.unchanged) == (1, 1, 2, 1)
    assert result.samples.only_right[0]["customer_id"] == 5


def test_column_names_match_case_insensitively(con: Any) -> None:
    result = diff_tables(
        "customers_old",
        'SELECT customer_id AS "CUSTOMER_ID", name AS "Name", country, balance FROM customers_new',
        key="CUSTOMER_ID",
        con=con,
    )
    assert result.key == ("customer_id",)
    assert result.column_mismatches == {"name": 0, "country": 1, "balance": 1}
    assert result.schema.ok
