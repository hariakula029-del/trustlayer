"""
Export the star schema and trust tables to CSV files for Tableau.

Tableau Public can't connect to DuckDB directly, so we hand it the final,
trusted tables as files. Personal details (names, emails, phone numbers) are
NOT exported: dashboards don't need them, and Tableau Public is public.

Run after `dbt build` (from the trustlayer folder):
    python scripts/export_for_tableau.py
"""

import sys
from pathlib import Path

import duckdb

PROJECT_DIR = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_DIR / "warehouse" / "trustlayer.duckdb"
OUT_DIR = PROJECT_DIR / "tableau" / "data"

EXPORTS = {
    # Star schema
    "fct_orders": "select * from marts.fct_orders",
    "fct_order_items": "select * from marts.fct_order_items",
    "dim_customers": """
        select * exclude (first_name, last_name, email, phone)
        from marts.dim_customers
    """,
    "dim_products": "select * from marts.dim_products",
    "dim_date": "select * from marts.dim_date",
    "fct_acquisition_daily": "select * from marts.fct_acquisition_daily",
    "fct_support_tickets": "select * from marts.fct_support_tickets",
    # Trust layer: BrightCart (fake) and Olist (real) in the same files, with a
    # "dataset" column, so one Tableau dashboard can switch between them.
    "kpi_trust_scores": """
        select * exclude (scored_at), 'BrightCart' as dataset from trust.kpi_trust_scores
        union all by name
        select * exclude (scored_at), 'Olist' as dataset from olist_trust.olist_kpi_trust_scores
    """,
    "dq_checks": """
        select * exclude (checked_at), 'BrightCart' as dataset from trust.dq_checks
        union all by name
        select * exclude (checked_at), 'Olist' as dataset from olist_trust.olist_dq_checks
    """,
    "revenue_waterfall": """
        select *, 'BrightCart' as dataset from trust.revenue_waterfall
        union all by name
        select *, 'Olist' as dataset from olist_trust.olist_revenue_waterfall
    """,
}


def main(db_path):
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(db_path), read_only=True)
    for name, sql in EXPORTS.items():
        path = OUT_DIR / f"{name}.csv"
        con.execute(f"COPY ({sql}) TO '{path}' (HEADER, DELIMITER ',')")
        rows = con.execute(f"select count(*) from ({sql})").fetchone()[0]
        print(f"{name + '.csv':<28}{rows:>8,} rows")
    con.close()
    print(f"\nSaved to {OUT_DIR}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else DB_PATH)
