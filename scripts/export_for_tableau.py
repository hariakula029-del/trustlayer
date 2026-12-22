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

# Olist (real data) mapped onto BrightCart's columns so the Executive overview
# can switch datasets. "dataset" is the LAST column: Tableau reads text files by
# column position, so adding it anywhere else would shift every existing field.
# Olist has no product cost and no marketing channel: those stay empty.
EXPORTS = {
    # Star schema
    "fct_orders": """
        select *, 'BrightCart' as dataset from marts.fct_orders
        union all by name
        select
            order_id,
            person_id                          as customer_id,
            order_date,
            purchased_at                       as ordered_at,
            status_group                       as order_status,
            customer_order_number,
            is_first_order,
            items_value                        as subtotal,
            freight                            as shipping,
            gross_bookings                     as order_total,
            payment_value                      as amount_paid,
            net_sales,
            item_count                         as units,
            item_count                         as line_count,
            cast(estimated_delivery_at as date) as promised_delivery_date,
            delivered_at,
            is_delivered_late,
            'Olist'                            as dataset
        from olist_marts.olist_fct_orders
    """,
    "fct_order_items": """
        select *, 'BrightCart' as dataset from marts.fct_order_items
        union all by name
        select
            order_item_key                     as order_item_id,
            order_id,
            person_id                          as customer_id,
            order_date,
            product_id,
            status_group                       as order_status,
            1                                  as quantity,
            price                              as unit_price,
            price                              as line_amount,
            'Olist'                            as dataset
        from olist_marts.olist_fct_order_items
    """,
    "dim_customers": """
        select * exclude (first_name, last_name, email, phone), 'BrightCart' as dataset
        from marts.dim_customers
        union all by name
        select
            person_id                          as customer_id,
            state,
            'BR'                               as country,
            'Not tracked in Olist'             as acquisition_channel,
            first_order_date,
            total_orders,
            completed_orders,
            lifetime_net_sales,
            is_repeat_customer,
            'Olist'                            as dataset
        from olist_marts.olist_dim_customers
    """,
    "dim_products": """
        select *, 'BrightCart' as dataset from marts.dim_products
        union all by name
        select
            product_id,
            category,
            false                              as has_known_cost,
            'Olist'                            as dataset
        from olist_staging.stg_olist__products
    """,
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
