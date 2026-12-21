"""
Load the raw CSV files into the DuckDB warehouse, in a schema named "raw".

Rule of the raw layer: store the data EXACTLY as the source sent it.
Every column is loaded as text (VARCHAR), so a bad value like "03/14/2025"
or "USD_CENTS" never stops the load. Cleaning happens later, in dbt.

Run:  python scripts/load_raw.py
"""

from pathlib import Path

import duckdb

PROJECT_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = PROJECT_DIR / "data" / "raw"
DB_PATH = PROJECT_DIR / "warehouse" / "trustlayer.duckdb"

TABLES = [
    "customers",
    "products",
    "orders",
    "order_items",
    "payments",
    "marketing_spend",
    "support_tickets",
]


def main():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(DB_PATH))
    con.execute("CREATE SCHEMA IF NOT EXISTS raw")

    for table in TABLES:
        csv_path = RAW_DIR / f"{table}.csv"
        # Full reload: replace the table each run, and record where and when it came from
        con.execute(f"""
            CREATE OR REPLACE TABLE raw.{table} AS
            SELECT
                *,
                '{csv_path.name}'  AS _source_file,
                current_timestamp  AS _loaded_at
            FROM read_csv('{csv_path}', header = true, all_varchar = true)
        """)
        rows = con.execute(f"SELECT count(*) FROM raw.{table}").fetchone()[0]
        print(f"raw.{table:<18}{rows:>9,} rows")

    con.close()
    print(f"\nWarehouse: {DB_PATH}")


if __name__ == "__main__":
    main()
