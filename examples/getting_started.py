import duckdb

from tidydiff import diff_tables

con = duckdb.connect()
con.execute("""
    CREATE TABLE orders AS SELECT * FROM (VALUES
        (1, 'shipped', 20.00), (2, 'pending', 35.50), (3, 'shipped', 12.00), (5, 'pending', 8.25)
    ) t(order_id, status, amount)
""")
con.execute("""
    CREATE TABLE orders_v2 AS SELECT * FROM (VALUES
        (1, 'delivered', 20.00), (2, 'pending', 35.50), (4, 'pending', 99.00), (5, 'pending', 8.30)
    ) t(order_id, status, amount)
""")

result = diff_tables("orders", "orders_v2", key="order_id", con=con)
print(result)
print()
print(result.ok, result.changed, result.column_mismatches)
print(result.samples.changed)
print()
loose = diff_tables("orders", "orders_v2", key="order_id", con=con, tolerance={"amount": 0.1})
print(loose.column_mismatches)
