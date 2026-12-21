"""
Simulate a week of changes in the CRM, so the SCD2 snapshot has history to track.

About 2% of customers move to a new city, and about 2% change their
marketing preference. Run it BETWEEN two `dbt snapshot` runs.

Run:  python scripts/simulate_crm_update.py
"""

import sys
from pathlib import Path

import duckdb

DB_PATH = Path(__file__).resolve().parent.parent / "warehouse" / "trustlayer.duckdb"

NEW_HOMES = [
    ("Tampa", "FL"), ("Austin", "TX"), ("Denver", "CO"), ("Seattle", "WA"),
    ("Atlanta", "GA"), ("Chicago", "IL"), ("Phoenix", "AZ"), ("Boston", "MA"),
]


def main(db_path):
    con = duckdb.connect(str(db_path))
    cities = "[" + ", ".join(f"'{c}'" for c, _ in NEW_HOMES) + "]"
    states = "[" + ", ".join(f"'{s}'" for _, s in NEW_HOMES) + "]"

    # hash(...) picks the same customers every run, so results are repeatable
    moved = con.execute(f"""
        UPDATE raw.customers
        SET city  = {cities}[1 + CAST(hash(customer_id || 'move') % {len(NEW_HOMES)} AS BIGINT)],
            state = {states}[1 + CAST(hash(customer_id || 'move') % {len(NEW_HOMES)} AS BIGINT)],
            _loaded_at = current_timestamp
        WHERE hash(customer_id || 'move') % 50 = 0
          AND city <> {cities}[1 + CAST(hash(customer_id || 'move') % {len(NEW_HOMES)} AS BIGINT)]
    """).fetchone()[0]

    switched = con.execute("""
        UPDATE raw.customers
        SET marketing_opt_in = CASE WHEN lower(marketing_opt_in) = 'true' THEN 'False' ELSE 'True' END,
            _loaded_at = current_timestamp
        WHERE hash(customer_id || 'optin') % 50 = 0
    """).fetchone()[0]

    con.close()
    print(f"Customers who moved:                    {moved:,}")
    print(f"Customers who changed marketing choice: {switched:,}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else DB_PATH)
