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

On the real Olist data the same two definitions live in the dbt mart
olist_fct_orders (Olist has no tax or refund data, so the bridge is shorter).

Run:
  python scripts/revenue_definitions.py                    BrightCart (fake)
  python scripts/revenue_definitions.py --dataset olist    Olist (real, in BRL)
Output:
  docs/finance_vs_marketing.csv  or  docs/olist/finance_vs_marketing.csv
"""

import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

import duckdb
import pandas as pd

PROJECT_DIR = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_DIR / "warehouse" / "trustlayer.duckdb"
OUT_PATHS = {
    "brightcart": PROJECT_DIR / "docs" / "finance_vs_marketing.csv",
    "olist": PROJECT_DIR / "docs" / "olist" / "finance_vs_marketing.csv",
}
CURRENCY = {"brightcart": "$", "olist": "R$"}

# The bridge, in order: (column, plain-English reason)
STEPS = [
    ("cancelled", "Cancelled orders (never paid)"),
    ("refunded", "Refunded orders (money given back)"),
    ("pending", "Pending orders (not settled yet)"),
    ("tax", "Tax (belongs to the government)"),
    ("shipping", "Shipping charged to customers"),
]
OLIST_STEPS = [
    ("cancelled", "Cancelled or unavailable orders"),
    ("pending", "Orders not delivered yet"),
    ("shipping", "Shipping (freight) charged"),
]
STEPS_BY_DATASET = {"brightcart": STEPS, "olist": OLIST_STEPS}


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


def olist_monthly() -> pd.DataFrame:
    """Both definitions and the bridge per month, from the Olist dbt mart."""
    with duckdb.connect(str(DB_PATH), read_only=True) as con:
        return con.sql("""
            select
                strftime(order_date, '%Y-%m')                                       as month,
                sum(gross_bookings)                                                 as gross_bookings,
                sum(net_sales)                                                      as net_sales,
                sum(gross_bookings) filter (where status_group = 'cancelled')       as cancelled,
                sum(gross_bookings) filter (where status_group = 'in_progress')     as pending,
                sum(freight)        filter (where status_group = 'completed')       as shipping,
                count(*)                                                            as orders
            from olist_marts.olist_fct_orders
            group by 1
            order by 1
        """).df().fillna(0)


def print_bridge(row: pd.Series, title: str, steps: list, cur: str) -> None:
    print(f"\n{title}")
    print(f"  {'Marketing: gross bookings':38} {cur}{row['gross_bookings']:>14,.2f}")
    for column, reason in steps:
        print(f"  {'- ' + reason:38} {cur}{-row[column]:>14,.2f}")
    print(f"  {'= Finance: net sales':38} {cur}{row['net_sales']:>14,.2f}")
    print(f"  Marketing's number is {row['gap_pct']:.1f}% higher than Finance's")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dataset", choices=OUT_PATHS, default="brightcart")
    dataset = parser.parse_args().dataset
    steps, cur, out_path = STEPS_BY_DATASET[dataset], CURRENCY[dataset], OUT_PATHS[dataset]

    if dataset == "brightcart":
        try:
            official = official_monthly()  # MetricFlow first: it opens the database itself
        except subprocess.CalledProcessError as error:
            sys.exit(f"MetricFlow query failed:\n{error.stderr}")
        with duckdb.connect(str(DB_PATH), read_only=True) as con:
            bridge = bridge_monthly(con)
        df = official.merge(bridge, on="month", how="left")
    else:
        df = olist_monthly()
        df[["gross_bookings", "net_sales"]] = df[["gross_bookings", "net_sales"]].astype(float)
    for column, _ in steps:
        df[column] = df[column].astype(float)

    # The bridge must add up exactly: Marketing - every step = Finance
    df["unexplained"] = (df["gross_bookings"] - df[[c for c, _ in steps]].sum(axis=1) - df["net_sales"]).round(2)
    if (df["unexplained"].abs() > 0.01).any():
        sys.exit("The bridge does not add up:\n" + df[df["unexplained"].abs() > 0.01].to_string())

    df["gap"] = df["gross_bookings"] - df["net_sales"]
    df["gap_pct"] = df["gap"] / df["net_sales"].replace(0, float("nan")) * 100  # no sales -> no %
    df["pending_share_of_gap_pct"] = df["pending"] / df["gap"] * 100

    out_path.parent.mkdir(exist_ok=True)
    df.round(2).to_csv(out_path, index=False)

    total = df[["gross_bookings", "net_sales"] + [c for c, _ in steps]].sum()
    total["gap_pct"] = (total["gross_bookings"] - total["net_sales"]) / total["net_sales"] * 100
    print_bridge(total, f"ALL MONTHS ({df['month'].iloc[0]} to {df['month'].iloc[-1]})", steps, cur)
    # latest month with real volume (Olist's last months have only a handful of orders)
    big = df[df["gross_bookings"] >= 0.1 * df["gross_bookings"].median()]
    print_bridge(big.iloc[-1], f"LATEST MONTH WITH REAL VOLUME ({big.iloc[-1]['month']})", steps, cur)

    print("\nGap by month (how much higher Marketing's number is):")
    print(df[["month", "gross_bookings", "net_sales", "gap_pct"]]
          .to_string(index=False, formatters={"gross_bookings": (cur + "{:,.0f}").format,
                                              "net_sales": (cur + "{:,.0f}").format,
                                              "gap_pct": "{:.1f}%".format}))
    print("\nOK: Bridge adds up to the cent in every month")
    print(f"Saved {out_path.relative_to(PROJECT_DIR)}")


if __name__ == "__main__":
    main()
