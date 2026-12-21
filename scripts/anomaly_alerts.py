"""
KPI anomaly alerts: flag days when a number is far from its normal range.

How "normal" is decided (for every day, every KPI):
  - look at the previous 28 days (never the day itself, never the future)
  - normal level  = the MEDIAN of those 28 days
  - normal wobble = the MEDIAN distance from that level (called MAD)
  - score = how many "wobbles" today is away from normal
  - ALERT when the score is 4 or more AND today is at least 25% off normal
Medians are used instead of averages so one crazy day does not shift "normal".

Two kinds of alerts:
  spike/drop   the value is far above or below normal
  missing      a feed that normally sends data every day sent nothing

Each KPI is watched in two layers:
  raw       what a careless dashboard would show (raw tables, no cleaning)
  trusted   the official definition from the semantic layer
An alert in "raw" only usually means a DATA problem; an alert in "trusted" means
the official number really moved (the root-cause step looks into which one).

The detector itself (detect_spikes, detect_missing) knows nothing about BrightCart:
it takes any daily series, so the same code runs on the real Olist data later.

Run:
  python scripts/anomaly_alerts.py
Output:
  docs/anomaly_alerts.csv
"""

import subprocess
import sys
import tempfile
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

PROJECT_DIR = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_DIR / "warehouse" / "trustlayer.duckdb"
OUT_PATH = PROJECT_DIR / "docs" / "anomaly_alerts.csv"

WINDOW_DAYS = 28      # how many past days define "normal"
MIN_SCORE = 4.0       # how many "wobbles" away counts as unusual
MIN_CHANGE = 0.25     # and at least 25% off normal, so tiny wobbles never alert


# ---------------------------------------------------------------
# 1. The detector (works on any daily series)
# ---------------------------------------------------------------
def detect_spikes(values: pd.Series) -> pd.DataFrame:
    """values: one number per day (index = date). Returns one row per alert."""
    values = values.sort_index()  # rolling windows need the days in order
    past = values.shift(1)  # only days BEFORE today
    normal = past.rolling(WINDOW_DAYS, min_periods=WINDOW_DAYS).median()
    wobble = past.rolling(WINDOW_DAYS, min_periods=WINDOW_DAYS).apply(
        lambda w: np.median(np.abs(w - np.median(w))), raw=True
    ) * 1.4826  # scales the MAD so it is comparable to a standard deviation
    score = (values - normal) / wobble.replace(0, np.nan)
    change = (values - normal) / normal.replace(0, np.nan)

    is_alert = (score.abs() >= MIN_SCORE) & (change.abs() >= MIN_CHANGE)
    alerts = pd.DataFrame({
        "date": values.index,
        "alert_type": np.where(score > 0, "spike", "drop"),
        "actual": values.values,
        "normal": normal.values,
        "low": (normal - MIN_SCORE * wobble).clip(lower=0).values,  # no KPI here can go below 0
        "high": (normal + MIN_SCORE * wobble).values,
        "change_pct": (change * 100).values,
        "score": score.values,
    })
    return alerts[is_alert.values]


def detect_missing(values: pd.Series, all_days: pd.DatetimeIndex) -> pd.DataFrame:
    """Days with no data at all, in a feed that normally has data every day."""
    missing = all_days.difference(values.dropna().index)
    return pd.DataFrame({"date": missing, "alert_type": "missing"})


# ---------------------------------------------------------------
# 2. BrightCart's daily KPIs, in both layers
# ---------------------------------------------------------------
TRUSTED_KPIS = ["net_sales", "completed_orders", "refund_rate", "late_delivery_rate", "marketing_spend"]


def trusted_daily() -> pd.DataFrame:
    """Official daily KPIs straight from the semantic layer (MetricFlow)."""
    with tempfile.TemporaryDirectory() as tmp:
        csv_path = Path(tmp) / "trusted_daily.csv"
        subprocess.run(
            ["mf", "query", "--metrics", ",".join(TRUSTED_KPIS),
             "--group-by", "metric_time__day", "--order", "metric_time__day",
             "--csv", str(csv_path), "--quiet"],
            cwd=PROJECT_DIR / "transform", capture_output=True, text=True, check=True,
        )
        df = pd.read_csv(csv_path, parse_dates=["metric_time__day"])
    return df.rename(columns={"metric_time__day": "date"}).set_index("date")


def raw_daily(con) -> dict:
    """What a careless dashboard would show: raw tables summed with no cleaning."""
    naive_revenue = con.sql("""
        select cast(order_ts as date) as date, sum(cast(total as double)) as value
        from raw.orders group by 1
    """).df()
    spend_by_channel = con.sql("""
        select cast(date as date) as date, channel, sum(cast(spend as double)) as value
        from raw.marketing_spend group by all
    """).df()

    series = {"naive_revenue": naive_revenue.set_index(pd.to_datetime(naive_revenue["date"]))["value"]}
    for channel, rows in spend_by_channel.groupby("channel"):
        series[f"spend_feed_{channel}"] = rows.set_index(pd.to_datetime(rows["date"]))["value"]
    return series


def brightcart_alerts() -> pd.DataFrame:
    trusted = trusted_daily()  # MetricFlow opens the database itself, so ask it first
    with duckdb.connect(str(DB_PATH), read_only=True) as con:
        raw = raw_daily(con)
    all_days = pd.date_range(trusted.index.min(), trusted.index.max(), freq="D")

    found = []
    for kpi in TRUSTED_KPIS:
        found.append(detect_spikes(trusted[kpi]).assign(kpi=kpi, layer="trusted"))
    found.append(detect_spikes(raw["naive_revenue"]).assign(kpi="naive_revenue", layer="raw"))
    for name, values in raw.items():
        if name.startswith("spend_feed_"):  # feeds are checked for gaps, not spikes
            found.append(detect_missing(values, all_days).assign(kpi=name, layer="raw"))

    alerts = pd.concat(found, ignore_index=True)
    columns = ["date", "kpi", "layer", "alert_type", "actual", "normal", "low", "high", "change_pct", "score"]
    return alerts[columns].sort_values(["date", "kpi"]).reset_index(drop=True)


# ---------------------------------------------------------------
# 3. Proof it works: did we catch what we planted?
# ---------------------------------------------------------------
# These problems were put into the fake data ON PURPOSE (scripts/generate_data.py),
# so we know exactly which days the alerts SHOULD find.
PLANTED = [
    ("Cents incident (MESS #10, data problem)", "naive_revenue", "2026-09-08", "2026-09-14"),
    ("TikTok feed outage (MESS #16, data problem)", "spend_feed_tiktok_ads", "2025-08-10", "2025-08-19"),
    ("Holiday rush starts Nov 15, 2025 (business)", "late_delivery_rate", "2025-11-15", "2025-11-21"),
    ("Holiday rush starts Nov 15, 2026 (business)", "late_delivery_rate", "2026-11-15", "2026-11-21"),
]


def check_planted(alerts: pd.DataFrame) -> None:
    print("\nDid the alerts catch the problems we planted?")
    for label, kpi, start, end in PLANTED:
        days = pd.date_range(start, end, freq="D")
        hits = alerts[(alerts["kpi"] == kpi) & alerts["date"].isin(days)]
        status = "caught" if len(hits) else "MISSED"
        print(f"  {'✅' if len(hits) else '❌'} {label}: {status} "
              f"({len(hits)} alert day(s) between {start} and {end})")


def main() -> None:
    try:
        alerts = brightcart_alerts()
    except subprocess.CalledProcessError as error:
        sys.exit(f"MetricFlow query failed:\n{error.stderr}")

    OUT_PATH.parent.mkdir(exist_ok=True)
    alerts.round({"actual": 4, "normal": 4, "low": 4, "high": 4, "change_pct": 1, "score": 1}).to_csv(OUT_PATH, index=False)

    print(f"{len(alerts)} alerts found\n")
    summary = alerts.groupby(["layer", "kpi", "alert_type"]).size().rename("alert_days")
    print(summary.to_string())
    check_planted(alerts)
    print(f"\nSaved {OUT_PATH.parent.name}/{OUT_PATH.name}")


if __name__ == "__main__":
    main()
