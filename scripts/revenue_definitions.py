"""
Finance vs Marketing: two "revenue" numbers for the same month. Why do they differ?

  Marketing  gross_bookings  every order placed, full order total (tax + shipping),
                             counted the moment the customer checks out
  Finance    net_sales       only completed orders, subtotal minus discount,
                             no tax, no shipping, no cancelled/refunded/pending

Both numbers come from the semantic layer, where each has its own name, owner
and description, so nobody can mix them up. This script builds a BRIDGE that
walks from Marketing's number to Finance's number, one reason at a time, and
checks that the steps add up to the cent.

Run:
  python scripts/revenue_definitions.py
Output:
  docs/finance_vs_marketing.csv   (one row per month)
"""

import subprocess
import sys
import tempfile
from pathlib import Path

import duckdb
import pandas as pd

PROJECT_DIR = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_DIR / "warehouse" / "trustlayer.duckdb"
OUT_PATH = PROJECT_DIR / "docs" / "finance_vs_marketing.csv"

# The bridge, in order: (column, plain-English reason)
STEPS = [
    ("cancelled", "Cancelled orders (never paid)"),
    ("refunded", "Refunded orders (money given back)"),
    ("pending", "Pending orders (not settled yet)"),
    ("tax", "Tax (belongs to the government)"),
    ("shipping", "Shipping charged to customers"),
]


def official_monthly() -> pd.DataFrame:
    """Both definitions per month, straight from the semantic layer."""
    with tempfile.TemporaryDirectory() as tmp:
        csv_path = Path(tmp) / "out.csv"
        subprocess.run(
            ["mf", "query", "--metrics", "gross_bookings,net_sales",
             "--group-by", "metric_time__month", "--order", "metric_time__month",
             "--csv", str(csv_path), "--quiet"],
            cwd=PROJECT_DIR / "transform", capture_output=True, text=True, check=True,
        )
        df = pd.read_csv(csv_path, parse_dates=["metric_time__month"])
    df["month"] = df["metric_time__month"].dt.strftime("%Y-%m")
    return df[["month", "gross_bookings", "net_sales"]]


def bridge_monthly(con) -> pd.DataFrame:
    """How much each reason takes away, per month (from the trusted orders table)."""
    return con.sql("""
        select
            strftime(order_date, '%Y-%m')                                     as month,
            sum(order_total) filter (where order_status = 'cancelled')        as cancelled,
            sum(order_total) filter (where order_status = 'refunded')         as refunded,
            sum(order_total) filter (where order_status = 'pending')          as pending,
            sum(tax)         filter (where order_status = 'completed')        as tax,
            sum(shipping)    filter (where order_status = 'completed')        as shipping
        from marts.fct_orders
        group by 1
    """).df().fillna(0)


def print_bridge(row: pd.Series, title: str) -> None:
    print(f"\n{title}")
    print(f"  {'Marketing: gross bookings':38} ${row['gross_bookings']:>14,.2f}")
    for column, reason in STEPS:
        print(f"  {'- ' + reason:38} ${-row[column]:>14,.2f}")
    print(f"  {'= Finance: net sales':38} ${row['net_sales']:>14,.2f}")
    print(f"  Marketing's number is {row['gap_pct']:.1f}% higher than Finance's")


def main() -> None:
    try:
        official = official_monthly()  # MetricFlow first: it opens the database itself
    except subprocess.CalledProcessError as error:
        sys.exit(f"MetricFlow query failed:\n{error.stderr}")
    with duckdb.connect(str(DB_PATH), read_only=True) as con:
        bridge = bridge_monthly(con)

    df = official.merge(bridge, on="month", how="left")
    for column, _ in STEPS:
        df[column] = df[column].astype(float)

    # The bridge must add up exactly: Marketing - every step = Finance
    df["unexplained"] = (df["gross_bookings"] - df[[c for c, _ in STEPS]].sum(axis=1) - df["net_sales"]).round(2)
    if (df["unexplained"].abs() > 0.01).any():
        sys.exit("The bridge does not add up:\n" + df[df["unexplained"].abs() > 0.01].to_string())

    df["gap"] = df["gross_bookings"] - df["net_sales"]
    df["gap_pct"] = df["gap"] / df["net_sales"] * 100
    df["pending_share_of_gap_pct"] = df["pending"] / df["gap"] * 100

    OUT_PATH.parent.mkdir(exist_ok=True)
    df.round(2).to_csv(OUT_PATH, index=False)

    total = df[["gross_bookings", "net_sales"] + [c for c, _ in STEPS]].sum()
    total["gap_pct"] = (total["gross_bookings"] - total["net_sales"]) / total["net_sales"] * 100
    print_bridge(total, "ALL MONTHS (Jan 2025 - Nov 2026)")
    print_bridge(df.iloc[-1], f"LATEST MONTH ({df.iloc[-1]['month']})")

    print("\nGap by month (how much higher Marketing's number is):")
    print(df[["month", "gross_bookings", "net_sales", "gap_pct"]]
          .to_string(index=False, formatters={"gross_bookings": "${:,.0f}".format,
                                              "net_sales": "${:,.0f}".format,
                                              "gap_pct": "{:.1f}%".format}))
    print("\n✅ Bridge adds up to the cent in every month")
    print(f"Saved {OUT_PATH.parent.name}/{OUT_PATH.name}")


if __name__ == "__main__":
    main()
