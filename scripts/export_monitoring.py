"""
Export the monitoring results (alerts, root causes, Finance vs Marketing) for Tableau.

Every file has a "dataset" column. Running this for one dataset replaces only
that dataset's rows, so BrightCart (fake) and Olist (real) can live in the
same files, and ONE Tableau dashboard with a Dataset filter shows either.

Run (after anomaly_alerts.py, root_cause.py and revenue_definitions.py):
    python scripts/export_monitoring.py                    BrightCart
    python scripts/export_monitoring.py --dataset olist    Olist (real)
Output (tableau/data):
    monitor_daily.csv       one row per day: net sales + the most serious alert that day
    monitor_incidents.csv   one row per incident: verdict + explanation
    monitor_gap.csv         one row per month: Marketing vs Finance revenue
    monitor_bridge.csv      the Marketing -> Finance bridge, step by step
"""

import argparse
from pathlib import Path

import duckdb
import pandas as pd

from anomaly_alerts import DB_PATH, trusted_daily
from revenue_definitions import STEPS_BY_DATASET

PROJECT_DIR = Path(__file__).resolve().parent.parent
OUT_DIR = PROJECT_DIR / "tableau" / "data"
DATASETS = {   # --dataset value -> (name shown in Tableau, folder with the results)
    "brightcart": ("BrightCart", PROJECT_DIR / "docs"),
    "olist": ("Olist", PROJECT_DIR / "docs" / "olist"),
}
DATASET = "BrightCart"   # set in main()

# Most serious first: the daily chart shows the worst verdict of the day
SEVERITY = ["DATA PROBLEM", "NOT SETTLED YET", "THIN DATA", "BUSINESS CHANGE", "ONE-DAY BLIP"]


def daily_with_verdicts(daily_sales: pd.Series, incidents: pd.DataFrame) -> pd.DataFrame:
    """One row per day: net sales, plus the most serious incident touching that day."""
    days = []
    for _, inc in incidents.iterrows():
        for day in pd.date_range(inc["start"], inc["end"], freq="D"):
            days.append({"date": day, "verdict": inc["verdict"], "kpi": inc["kpi"],
                         "explanation": inc["explanation"]})
    touched = pd.DataFrame(days)
    touched["rank"] = touched["verdict"].map(SEVERITY.index)
    worst = (touched.sort_values("rank").groupby("date")
             .agg(verdict=("verdict", "first"), explanation=("explanation", "first"),
                  alert_kpis=("kpi", lambda k: ", ".join(sorted(set(k))))))

    df = daily_sales.rename("net_sales").to_frame().join(worst)
    df["verdict"] = df["verdict"].fillna("No alert")
    df["has_alert"] = df["verdict"] != "No alert"
    return df.reset_index().rename(columns={"index": "date"})


def gap_by_month(fvm: pd.DataFrame) -> pd.DataFrame:
    """Monthly Marketing vs Finance, flagging months whose gap is far from usual."""
    usual = fvm["gap_pct"].median()
    fvm = fvm[fvm["net_sales"] > 0]   # months with no sales have no gap %
    out = fvm[["month", "gross_bookings", "net_sales", "gap", "gap_pct", "pending"]].copy()
    out["gap_vs_usual_pts"] = out["gap_pct"] - usual
    out["gap_flag"] = out["gap_vs_usual_pts"].abs().gt(5).map({True: "Unusual gap", False: "Usual gap"})
    return out


def bridge_steps(fvm: pd.DataFrame, steps: list) -> pd.DataFrame:
    """The bridge as rows (like revenue_waterfall), for all months and for the latest month."""
    rows = []
    # latest month with real volume (Olist's last months have only a handful of orders)
    latest = fvm[fvm["gross_bookings"] >= 0.1 * fvm["gross_bookings"].median()].iloc[-1]
    periods = {"All months": fvm.sum(numeric_only=True), f"Latest month ({latest['month']})": latest}
    for period, row in periods.items():
        rows.append((period, 1, "Marketing: gross bookings", "total", row["gross_bookings"]))
        for i, (column, reason) in enumerate(steps, start=2):
            rows.append((period, i, reason, "decrease", -row[column]))
        rows.append((period, len(steps) + 2, "Finance: net sales", "total", row["net_sales"]))
    return pd.DataFrame(rows, columns=["period", "step_number", "step_name", "step_type", "amount"])


def save(name: str, df: pd.DataFrame) -> None:
    """Replace this dataset's rows in the file, keep every other dataset's rows."""
    path = OUT_DIR / f"{name}.csv"
    df = df.assign(dataset=DATASET)
    for column in df.select_dtypes("datetime").columns:  # plain dates, no "00:00:00"
        df[column] = df[column].dt.strftime("%Y-%m-%d")
    df = df[["dataset"] + [c for c in df.columns if c != "dataset"]]
    if path.exists():
        others = pd.read_csv(path)
        df = pd.concat([others[others["dataset"] != DATASET], df], ignore_index=True)
    numbers = df.select_dtypes("number").columns
    df[numbers] = df[numbers].round(4)
    df.to_csv(path, index=False)
    print(f"{path.name:<24}{len(df):>6,} rows")


def olist_daily_sales() -> pd.Series:
    """Daily net sales from the Olist mart; days with no orders show as 0."""
    with duckdb.connect(str(DB_PATH), read_only=True) as con:
        df = con.sql("""select order_date as date, cast(sum(net_sales) as double) as net_sales
                        from olist_marts.olist_fct_orders group by 1""").df()
    sales = df.set_index(pd.to_datetime(df["date"]))["net_sales"].sort_index()
    return sales.reindex(pd.date_range(sales.index.min(), sales.index.max(), freq="D"), fill_value=0)


def main() -> None:
    global DATASET
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dataset", choices=DATASETS, default="brightcart")
    key = parser.parse_args().dataset
    DATASET, docs_dir = DATASETS[key]

    incidents = pd.read_csv(docs_dir / "root_cause.csv", parse_dates=["start", "end"])
    fvm = pd.read_csv(docs_dir / "finance_vs_marketing.csv")
    daily_sales = trusted_daily()["net_sales"] if key == "brightcart" else olist_daily_sales()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    save("monitor_daily", daily_with_verdicts(daily_sales, incidents))
    save("monitor_incidents", incidents)
    save("monitor_gap", gap_by_month(fvm))
    save("monitor_bridge", bridge_steps(fvm, STEPS_BY_DATASET[key]))
    print(f"\nSaved to {OUT_DIR.parent.name}/{OUT_DIR.name} (dataset = {DATASET})")


if __name__ == "__main__":
    main()
