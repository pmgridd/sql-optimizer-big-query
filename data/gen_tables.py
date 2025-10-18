"""Generate TPC-H sample data with referential integrity.

Uses DuckDB's TPC-H extension to generate a subset of orders/lineitems/customers/parts
while preserving foreign key relationships. Produces CSV files in the data/ directory.
Scale controlled by orders target size (~200k orders = ~200MB total).
"""

import argparse
import os
import pathlib

import duckdb


def generate_tables(orders_target: int) -> None:
    """Generate TPC-H tables and export to CSV."""
    con = duckdb.connect(database=":memory:")

    ext_dir = os.path.expanduser("~/.duckdb/extensions")
    pathlib.Path(ext_dir).mkdir(parents=True, exist_ok=True)
    # con.execute(f"SET extension_directory='{ext_dir}';")
    con.execute("SET autoinstall_known_extensions=true;")
    # con.execute("SET custom_extension_repository='https://extensions.duckdb.org';")

    con.execute("""
        INSTALL httpfs;
        LOAD httpfs;
        INSTALL tpch;
        LOAD tpch;
        CALL dbgen(sf=1.0);
    """)

    # Sample orders deterministically via hash to preserve FK integrity
    con.execute("""
        CREATE TEMP VIEW sampled_orders AS
        SELECT *
        FROM orders
        WHERE hash(o_orderkey) % 1000 < 200
    """)

    con.execute(f"""
        CREATE TEMP VIEW orders_balanced AS
        SELECT * FROM sampled_orders
        LIMIT {orders_target}
    """)

    # Lineitems for sampled orders
    con.execute("""
        CREATE TEMP VIEW lineitem_balanced AS
        SELECT l.*
        FROM lineitem l
        JOIN orders_balanced o
          ON l.l_orderkey = o.o_orderkey
    """)

    # Customers referenced by sampled orders
    con.execute("""
        CREATE TEMP VIEW customer_balanced AS
        SELECT DISTINCT c.*
        FROM customer c
        JOIN orders_balanced o
          ON c.c_custkey = o.o_custkey
    """)

    # Parts referenced by lineitems
    con.execute("""
        CREATE TEMP VIEW part_balanced AS
        SELECT DISTINCT p.*
        FROM part p
        JOIN lineitem_balanced l
          ON p.p_partkey = l.l_partkey
    """)

    os.makedirs("data", exist_ok=True)
    for tbl in ["orders", "lineitem", "customer", "part"]:
        con.execute(
            f"COPY (SELECT * FROM {tbl}_balanced) "
            f"TO 'data/{tbl}.csv' WITH (HEADER, DELIMITER ',');"
        )

    for tbl in ["orders_balanced", "lineitem_balanced", "customer_balanced", "part_balanced"]:
        n = con.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
        print(f"{tbl}: {n:,} rows")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate TPC-H sample data")
    parser.add_argument(
        "--orders",
        type=int,
        default=200_000,
        help="Target number of orders to generate (default: 200,000)",
    )
    args = parser.parse_args()

    generate_tables(args.orders)
