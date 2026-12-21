"""
Root-cause analysis: for every alert, answer "WHY did this number move?"

Steps:
  1. Group alert days into INCIDENTS (same KPI, days close together).
  2. For each incident, run four checks:
     a. Missing data?     A feed sent nothing                        -> DATA PROBLEM
     b. Raw vs trusted?   Raw jumped but the trusted number did not  -> DATA PROBLEM
     c. Not settled yet?  Very recent days, many orders still pending -> NOT SETTLED YET
     d. Who drove it?     Split the change by segment (channel, new vs repeat ...)
  3. Give each incident a verdict and a one-line explanation.

"Who drove it" (contribution analysis):
  For each segment, compare the incident days with that segment's normal level
  (the average of the 28 days before the incident). The segment's share of the
  total change tells you where the change came from.
    - one segment explains >= 60% of the change, far more than its usual share
      -> "driven by <segment>"
    - otherwise -> "broad: every segment moved" (a business-wide change)

Run:
  python scripts/anomaly_alerts.py    <- first, makes docs/anomaly_alerts.csv
  python scripts/root_cause.py
Output:
  docs/root_cause.csv
"""

import subprocess
import sys
import tempfile
from pathlib import Path

import duckdb
import pandas as pd

PROJECT_DIR = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_DIR / "warehouse" / "trustlayer.duckdb"
ALERTS_PATH = PROJECT_DIR / "docs" / "anomaly_alerts.csv"
OUT_PATH = PROJECT_DIR / "docs" / "root_cause.csv"

BASELINE_DAYS = 28          # "normal" = the 28 days before the incident
MAX_GAP_DAYS = 2            # alert days this close together are one incident
DRIVER_SHARE = 0.60         # one segment explains at least 60% of the change ...
DRIVER_LIFT = 0.25          # ... and at least 25 points more than its usual share
RATIO_CHANGE = 0.25         # raw/trusted ratio moved 25%+ -> the raw feed is off
RECENT_DAYS = 7             # incidents in the last 7 days of data may not be settled
PENDING_LIFT = 3.0          # pending orders at 3x their usual share -> not settled


# ---------------------------------------------------------------
# 1. Generic analysis (works on any data)
# ---------------------------------------------------------------
def group_incidents(alerts: pd.DataFrame) -> pd.DataFrame:
    """Alert days of the same KPI and direction, at most MAX_GAP_DAYS apart, become one incident."""
    alerts = alerts.sort_values(["kpi", "alert_type", "date"]).copy()
    new_incident = (
        (alerts["kpi"] != alerts["kpi"].shift())
        | (alerts["alert_type"] != alerts["alert_type"].shift())
        | ((alerts["date"] - alerts["date"].shift()).dt.days > MAX_GAP_DAYS)
    )
    alerts["incident_id"] = new_incident.cumsum()
    return alerts.groupby("incident_id").agg(
        kpi=("kpi", "first"),
        layer=("layer", "first"),
        alert_type=("alert_type", "first"),
        start=("date", "min"),
        end=("date", "max"),
        alert_days=("date", "count"),
        worst_change_pct=("change_pct", lambda c: c.abs().max() if c.notna().any() else None),
    ).reset_index(drop=True)


def window_masks(index: pd.DatetimeIndex, start, end):
    """True/False for the incident days, and for the BASELINE_DAYS before them."""
    during = (index >= start) & (index <= end)
    before = (index >= start - pd.Timedelta(days=BASELINE_DAYS)) & (index < start)
    return during, before


def find_driver(by_segment: pd.DataFrame, start, end) -> str:
    """
    by_segment: rows = days, columns = segments of ONE dimension, values = the KPI.
    Returns a sentence saying which segment drove the change, or that it was broad.
    """
    during, before = window_masks(by_segment.index, start, end)
    n_days = (end - start).days + 1
    normal = by_segment[before].mean() * n_days           # expected total per segment
    actual = by_segment[during].sum()
    change = (actual - normal).fillna(0)
    total_change = change.sum()
    if total_change == 0 or not before.any():
        return None, 0.0, 0.0

    share = change / total_change                         # share of the change
    usual = normal / normal.sum()                         # usual share of the total
    top = share.idxmax()
    return top, share[top], usual.get(top, 0.0)


def explain_drivers(segments: dict, start, end) -> str:
    """Try every dimension and report the strongest concentrated driver, if any."""
    best = None
    for dimension, by_segment in segments.items():
        top, share, usual = find_driver(by_segment, start, end)
        if top is None:
            continue
        if share >= DRIVER_SHARE and share - usual >= DRIVER_LIFT:
            if best is None or share > best[2]:
                best = (dimension, top, share, usual)
    if best:
        dimension, top, share, usual = best
        # above 100% means the other segments moved the opposite way
        part = "all" if share >= 1 else f"{share:.0%}"
        return (f"driven by {dimension} = {top} ({part} of the change; "
                f"usually {usual:.0%} of the total)")
    return "broad: no single segment explains it, every part of the business moved"


# ---------------------------------------------------------------
# 2. BrightCart data for the checks
# ---------------------------------------------------------------
# Additive KPIs we can split by segment. Rates are explained through their numerator.
EXPLAIN_WITH = {
    "net_sales": "net_sales",
    "completed_orders": "completed_orders",
    "late_delivery_rate": "late_deliveries",
    "refund_rate": "refunded_orders",
    "marketing_spend": "marketing_spend",
}
ORDER_DIMENSIONS = {
    "sales channel": "order__sales_channel",
    "acquisition channel": "customer__acquisition_channel",
    "first order": "order__is_first_order",
}
SPEND_DIMENSIONS = {"ad channel": "acquisition_day__channel"}

# Calendar context we know about (shown next to the verdict, never used to decide it)
EVENTS = [("holiday season", "11-15", "12-31")]


def mf_daily(metrics: list, dimension: str) -> pd.DataFrame:
    """Official KPIs per day and segment, from the semantic layer."""
    with tempfile.TemporaryDirectory() as tmp:
        csv_path = Path(tmp) / "out.csv"
        subprocess.run(
            ["mf", "query", "--metrics", ",".join(metrics),
             "--group-by", f"metric_time__day,{dimension}", "--csv", str(csv_path), "--quiet"],
            cwd=PROJECT_DIR / "transform", capture_output=True, text=True, check=True,
        )
        df = pd.read_csv(csv_path, parse_dates=["metric_time__day"])
    return df.rename(columns={"metric_time__day": "date", dimension: "segment"})


def brightcart_segments() -> dict:
    """{kpi: {dimension label: days x segments table}} for every KPI we can explain."""
    order_metrics = ["net_sales", "completed_orders", "late_deliveries", "refunded_orders"]
    segments = {kpi: {} for kpi in EXPLAIN_WITH}
    for label, dimension in ORDER_DIMENSIONS.items():
        df = mf_daily(order_metrics, dimension)
        for kpi, metric in EXPLAIN_WITH.items():
            if metric in order_metrics:
                segments[kpi][label] = df.pivot_table(index="date", columns="segment", values=metric, aggfunc="sum").fillna(0)
    for label, dimension in SPEND_DIMENSIONS.items():
        df = mf_daily(["marketing_spend"], dimension)
        segments["marketing_spend"][label] = df.pivot_table(index="date", columns="segment", values="marketing_spend", aggfunc="sum").fillna(0)
    return segments


def brightcart_raw(con) -> dict:
    """Raw revenue by channel, trusted net sales, and the order status mix, per day."""
    raw_by_channel = con.sql("""
        select cast(order_ts as date) as date, channel as segment, sum(cast(total as double)) as value
        from raw.orders group by all
    """).df()
    trusted_sales = con.sql("""
        select order_date as date, sum(net_sales) as value
        from marts.fct_orders where order_status = 'completed' group by 1
    """).df()
    status_mix = con.sql("""
        select order_date as date, order_status as segment, count(*) as value
        from marts.fct_orders group by all
    """).df()

    def to_table(df):
        df["date"] = pd.to_datetime(df["date"])
        return df.pivot_table(index="date", columns="segment", values="value", aggfunc="sum").fillna(0)

    trusted_sales["date"] = pd.to_datetime(trusted_sales["date"])
    return {
        "raw_by_channel": to_table(raw_by_channel),
        "trusted_sales": trusted_sales.set_index("date")["value"].astype(float),
        "status_mix": to_table(status_mix),
    }


# ---------------------------------------------------------------
# 3. The verdict for one incident
# ---------------------------------------------------------------
def event_context(start, end) -> str:
    names = []
    for name, first, last in EVENTS:
        for year in {start.year, end.year}:
            if start <= pd.Timestamp(f"{year}-{last}") and end >= pd.Timestamp(f"{year}-{first}"):
                names.append(name)
    return ", ".join(sorted(set(names)))


def judge(incident, segments, raw, data_end) -> tuple:
    start, end, kpi = incident["start"], incident["end"], incident["kpi"]

    # a. Missing data
    if incident["alert_type"] == "missing":
        feed = kpi.replace("spend_feed_", "")
        return ("DATA PROBLEM", f"the {feed} feed sent no rows for {incident['alert_days']} day(s); "
                                f"the trusted spend silently under-counts these days")

    # b. Raw vs trusted: did the raw number move away from the trusted one?
    if incident["layer"] == "raw":
        raw_total = raw["raw_by_channel"].sum(axis=1)
        ratio = (raw_total / raw["trusted_sales"]).dropna()
        during, before = window_masks(ratio.index, start, end)
        normal_ratio, incident_ratio = ratio[before].median(), ratio[during].median()
        driver = explain_drivers({"raw channel": raw["raw_by_channel"]}, start, end)
        if abs(incident_ratio / normal_ratio - 1) >= RATIO_CHANGE:
            return ("DATA PROBLEM", f"raw revenue was {incident_ratio:.1f}x trusted net sales "
                                    f"(normally {normal_ratio:.1f}x), so the raw feed is wrong, "
                                    f"not the business; {driver}")
        agree = (f"not a data problem: trusted net sales moved together with raw revenue "
                 f"(ratio {incident_ratio:.1f}x, normally {normal_ratio:.1f}x); {driver}")
        if incident["alert_days"] >= 2:
            return ("BUSINESS CHANGE", agree)
        return ("ONE-DAY BLIP", agree)

    # c. Not settled yet: the most recent days, with orders still pending
    if (data_end - end).days < RECENT_DAYS:
        mix = raw["status_mix"]
        pending_share = mix.get("pending", 0) / mix.sum(axis=1)
        during, before = window_masks(pending_share.index, start, end)
        now, usual = pending_share[during].mean(), pending_share[before].mean()
        if kpi != "marketing_spend" and now >= PENDING_LIFT * max(usual, 0.001):
            return ("NOT SETTLED YET", f"{now:.0%} of these orders are still pending (usually {usual:.0%}); "
                                       f"they will become completed or refunded, so this is not a real drop")
        if kpi == "marketing_spend":
            return ("NOT SETTLED YET", "the last days of the data; recent cost data is often incomplete, "
                                       "so check again in a few days before acting")

    # d. Who drove it?
    driver = explain_drivers(segments.get(kpi, {}), start, end)
    if incident["alert_days"] >= 2:
        return ("BUSINESS CHANGE", f"lasted {incident['alert_days']} alert days; {driver}")
    return ("ONE-DAY BLIP", f"a single unusual day, probably normal variation; {driver}")


def main() -> None:
    if not ALERTS_PATH.exists():
        sys.exit("Run python scripts/anomaly_alerts.py first.")
    alerts = pd.read_csv(ALERTS_PATH, parse_dates=["date"])

    try:
        segments = brightcart_segments()  # MetricFlow first: it opens the database itself
    except subprocess.CalledProcessError as error:
        sys.exit(f"MetricFlow query failed:\n{error.stderr}")
    with duckdb.connect(str(DB_PATH), read_only=True) as con:
        raw = brightcart_raw(con)
    data_end = raw["status_mix"].index.max()

    incidents = group_incidents(alerts)
    verdicts = incidents.apply(lambda row: judge(row, segments, raw, data_end), axis=1)
    incidents["verdict"] = [v[0] for v in verdicts]
    incidents["explanation"] = [v[1] for v in verdicts]
    incidents["context"] = incidents.apply(lambda r: event_context(r["start"], r["end"]), axis=1)
    incidents = incidents.sort_values("start").reset_index(drop=True)

    OUT_PATH.parent.mkdir(exist_ok=True)
    incidents.to_csv(OUT_PATH, index=False)

    print(f"{len(alerts)} alert days -> {len(incidents)} incidents\n")
    print(incidents["verdict"].value_counts().to_string(), "\n")
    for _, r in incidents.iterrows():
        days = r["start"].strftime("%Y-%m-%d")
        if r["end"] != r["start"]:
            days += f" to {r['end'].strftime('%Y-%m-%d')}"
        context = f" [{r['context']}]" if r["context"] else ""
        print(f"{days}  {r['kpi']} {r['alert_type']}{context}")
        print(f"    {r['verdict']}: {r['explanation']}")
    print(f"\nSaved {OUT_PATH.parent.name}/{OUT_PATH.name}")


if __name__ == "__main__":
    main()
