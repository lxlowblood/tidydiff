import sqlite3

import duckdb

from tidydiff import diff_tables

warehouse = duckdb.connect()
warehouse.execute("CREATE TABLE customers (customer_id INT, name TEXT, country TEXT)")
warehouse.execute(
    "INSERT INTO customers VALUES (1, 'Alice', 'US'), (2, 'Bob', 'UK'), (3, 'Carol', 'DE')"
)

app = sqlite3.connect(":memory:")
app.execute("CREATE TABLE customers (customer_id INTEGER, name TEXT, country TEXT)")
app.execute("INSERT INTO customers VALUES (1, 'Alice', 'US'), (2, 'Bob', 'FR'), (4, 'Dave', 'CA')")

result = diff_tables("customers", "customers", key="customer_id", con=warehouse, right_con=app)
print(result)
