"""
Load the REAL Olist e-commerce data into the DuckDB warehouse, schema "olist_raw".

Olist is a Brazilian marketplace that published about 100k real, anonymized orders
(2016-2018) on Kaggle under the CC BY-NC-SA 4.0 license (non-commercial use).
Download it from Kaggle ("Brazilian E-Commerce Public Dataset by Olist") and put
the 9 CSV files in data/olist/ (that folder is git-ignored).

Same rule as the BrightCart raw layer: store the data EXACTLY as the source sent
it, every column as text. Cleaning happens later, in dbt.

Run:  python scripts/load_olist.py
"""

import sys
from pathlib import Path

import duckdb

PROJECT_DIR = Path(__file__).resolve().parent.parent
OLIST_DIR = PROJECT_DIR / "data" / "olist"
DB_PATH = PROJECT_DIR / "warehouse" / "trustlayer.duckdb"

# warehouse table name -> Kaggle file name
TABLES = {
    "orders": "olist_orders_dataset.csv",
    "order_items": "olist_order_items_dataset.csv",
    "order_payments": "olist_order_payments_dataset.csv",
    "order_reviews": "olist_order_reviews_dataset.csv",
    "customers": "olist_customers_dataset.csv",
    "products": "olist_products_dataset.csv",
    "sellers": "olist_sellers_dataset.csv",
    "geolocation": "olist_geolocation_dataset.csv",
    "category_translation": "product_category_name_translation.csv",
}


def main(db_path):
    missing = [name for name in TABLES.values() if not (OLIST_DIR / name).exists()]
    if missing:
        sys.exit(f"Missing files in {OLIST_DIR}:\n  " + "\n  ".join(missing))

    con = duckdb.connect(str(db_path))
    con.execute("CREATE SCHEMA IF NOT EXISTS olist_raw")
    for table, file_name in TABLES.items():
        csv_path = OLIST_DIR / file_name
        # Review comments contain commas and line breaks inside quotes, so the
        # quote and escape characters are set explicitly for every file.
        con.execute(f"""
            CREATE OR REPLACE TABLE olist_raw.{table} AS
            SELECT
                *,
                '{file_name}'      AS _source_file,
                current_timestamp  AS _loaded_at
            FROM read_csv('{csv_path}', header = true, all_varchar = true,
                          quote = '"', escape = '"')
        """)
        rows = con.execute(f"SELECT count(*) FROM olist_raw.{table}").fetchone()[0]
        print(f"olist_raw.{table:<22}{rows:>10,} rows")
    con.close()
    print(f"\nWarehouse: {Path(db_path).name}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else DB_PATH)
