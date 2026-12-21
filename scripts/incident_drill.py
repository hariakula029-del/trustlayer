"""
Data incident drill: break the raw data on purpose, then see if the pipeline catches it.

Like a fire drill. Real data teams practice incidents so that, when one
really happens, the tests catch it before a wrong number reaches a dashboard.

Scenarios:
  new_status      The order system starts sending a new status, "Shipped",
                  for recent orders (schema drift).
  payment_outage  The payment processor's export misses the last 4 days.

Run one:
  python scripts/incident_drill.py new_status
  cd transform && dbt build          <- watch the tests catch it

Undo (reload the clean raw data, then rebuild):
  python scripts/load_raw.py
  cd transform && dbt build
"""

import sys
from pathlib import Path

import duckdb

DB_PATH = Path(__file__).resolve().parent.parent / "warehouse" / "trustlayer.duckdb"

SCENARIOS = {
    "new_status": (
        "The order system now sends 'Shipped' instead of 'completed' for orders from Nov 28 onward.",
        """
        UPDATE raw.orders
        SET status = 'Shipped'
        WHERE order_ts >= '2026-11-28'
          AND lower(status) IN ('completed', 'complete')
        """,
    ),
    "payment_outage": (
        "The payment processor's export is missing every payment from Nov 27 onward.",
        """
        DELETE FROM raw.payments
        WHERE created_at_utc >= '2026-11-27'
        """,
    ),
}


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in SCENARIOS:
        print("Choose a scenario:", ", ".join(SCENARIOS))
        sys.exit(1)

    name = sys.argv[1]
    db_path = sys.argv[2] if len(sys.argv) > 2 else DB_PATH
    story, sql = SCENARIOS[name]

    con = duckdb.connect(str(db_path))
    affected = con.execute(sql).fetchone()[0]
    con.close()

    print(f"INCIDENT INJECTED: {name}")
    print(f"  {story}")
    print(f"  Rows affected: {affected:,}")
    print("\nNext: cd transform && dbt build   (then see what the tests caught)")
    print("Undo: python scripts/load_raw.py  then  dbt build")


if __name__ == "__main__":
    main()
