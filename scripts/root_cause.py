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

Two more checks matter on real data:
  e. Thin data?        Very few orders that day, too few to judge     -> THIN DATA
  f. Known event?      One unusual day on a known calendar event       -> BUSINESS CHANGE

Run (after anomaly_alerts.py with the same --dataset):
  python scripts/root_cause.py                    BrightCart (fake)
  python scripts/root_cause.py --dataset olist    Olist (real)
Output:
  docs/root_cause.csv  or  docs/olist/root_cause.csv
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
DOCS = {"brightcart": PROJECT_DIR / "docs", "olist": PROJECT_DIR / "docs" / "olist"}

BASELINE_DAYS = 28          # "normal" = the 28 days before the incident
MAX_GAP_DAYS = 2            # alert days this close together are one incident
DRIVER_SHARE = 0.60         # one segment explains at least 60% of the change ...
DRIVER_LIFT = 0.25          # ... and at least 25 points more than its usual share
RATIO_CHANGE = 0.25         # raw/trusted ratio moved 25%+ -> the raw feed is off
RECENT_DAYS = 7             # incidents in the last 7 days of data may not be settled
PENDING_LIFT = 3.0          # pending orders at 3x their usual share -> not settled
MIN_DAILY_ORDERS = 20       # fewer orders per day than this -> too few to judge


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

# Calendar events we know about: (name, first day, last day)
BRIGHTCART_EVENTS = [
    ("holiday season", "2025-11-15", "2025-12-31"),
    ("holiday season", "2026-11-15", "2026-12-31"),
]
OLIST_EVENTS = [
    ("Black Friday week", "2017-11-20", "2017-11-28"),   # Black Friday was Nov 24, 2017
]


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
    """Raw revenue by channel, trusted net sales, the order status mix and volume, per day."""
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
    mix = to_table(status_mix)
    return {
        "raw_by_segment": to_table(raw_by_channel),
        "raw_label": "raw channel",
        "trusted_sales": trusted_sales.set_index("date")["value"].astype(float),
        "status_mix": mix,
        "pending_status": "pending",
        "daily_orders": mix.sum(axis=1),
        "events": BRIGHTCART_EVENTS,
    }


def brightcart_context() -> dict:
    segments = brightcart_segments()  # MetricFlow first: it opens the database itself
    with duckdb.connect(str(DB_PATH), read_only=True) as con:
        context = brightcart_raw(con)
    context["segments"] = segments
    return context


def pivot(df: pd.DataFrame) -> pd.DataFrame:
    """Long rows (date, segment, value) -> table of days x segments."""
    df["date"] = pd.to_datetime(df["date"])
    return df.pivot_table(index="date", columns="segment", values="value", aggfunc="sum").fillna(0)


def olist_context() -> dict:
    """The same pieces for the real Olist data, from the dbt marts and raw tables."""
    q = {
        # who drove net sales / orders / late deliveries
        "sales_state": """select order_date as date, customer_state as segment, sum(net_sales) as value
                          from olist_marts.olist_fct_orders group by all""",
        "sales_category": """select order_date as date, category as segment, sum(price) as value
                             from olist_marts.olist_fct_order_items where status_group = 'completed' group by all""",
        "orders_state": """select order_date as date, customer_state as segment, count(*) as value
                           from olist_marts.olist_fct_orders where status_group = 'completed' group by all""",
        "late_state": """select order_date as date, customer_state as segment, count(*) as value
                         from olist_marts.olist_fct_orders where is_delivered_late group by all""",
        "late_seller": """select order_date as date, seller_state as segment, count(distinct order_id) as value
                          from olist_marts.olist_fct_order_items where is_delivered_late group by all""",
        "low_reviews_state": """select order_date as date, customer_state as segment, count(*) as value
                                from olist_marts.olist_fct_orders where review_score <= 2 group by all""",
        # raw vs trusted
        "raw_by_payment": """select cast(o.order_purchase_timestamp as date) as date, p.payment_type as segment,
                                    sum(cast(p.payment_value as double)) as value
                             from olist_raw.orders as o join olist_raw.order_payments as p using (order_id)
                             group by all""",
        "trusted_sales": """select order_date as date, 'all' as segment, sum(net_sales) as value
                            from olist_marts.olist_fct_orders group by all""",
        "status_mix": """select order_date as date, status_group as segment, count(*) as value
                         from olist_marts.olist_fct_orders group by all""",
    }
    with duckdb.connect(str(DB_PATH), read_only=True) as con:
        t = {name: pivot(con.sql(sql).df()) for name, sql in q.items()}
    return {
        "segments": {
            "net_sales": {"customer state": t["sales_state"], "category": t["sales_category"]},
            "completed_orders": {"customer state": t["orders_state"]},
            "late_delivery_rate": {"customer state": t["late_state"], "seller state": t["late_seller"]},
            "average_review_score": {"customer state (1-2 star reviews)": t["low_reviews_state"]},
        },
        "raw_by_segment": t["raw_by_payment"],
        "raw_label": "payment type",
        "trusted_sales": t["trusted_sales"]["all"].astype(float),
        "status_mix": t["status_mix"],
        "pending_status": "in_progress",
        "daily_orders": t["status_mix"].sum(axis=1),
        "events": OLIST_EVENTS,
    }


# ---------------------------------------------------------------
# 3. The verdict for one incident
# ---------------------------------------------------------------
def event_context(start, end, events) -> str:
    names = [name for name, first, last in events
             if start <= pd.Timestamp(last) and end >= pd.Timestamp(first)]
    return ", ".join(sorted(set(names)))


def judge(incident, ctx, data_end) -> tuple:
    start, end, kpi = incident["start"], incident["end"], incident["kpi"]
    segments, raw = ctx["segments"], ctx

    # a. Missing data
    if incident["alert_type"] == "missing":
        if kpi == "order_feed":
            return ("DATA PROBLEM", f"no orders at all on {incident['alert_days']} day(s) in this period; "
                                    f"a live marketplace almost never sells nothing, so the feed most likely "
                                    f"lost these orders - ask the source before trusting totals for this period")
        feed = kpi.replace("spend_feed_", "")
        return ("DATA PROBLEM", f"the {feed} feed sent no rows for {incident['alert_days']} day(s); "
                                f"the trusted spend silently under-counts these days")

    # e. Thin data: too few orders to judge a trend or a rate
    during, before = window_masks(ctx["daily_orders"].index, start, end)
    orders_now, orders_usual = ctx["daily_orders"][during].mean(), ctx["daily_orders"][before].mean()
    if orders_now < MIN_DAILY_ORDERS:
        usual = f"normally {orders_usual:.0f}" if pd.notna(orders_usual) else "no usual level yet"
        return ("THIN DATA", f"only {orders_now:.0f} orders per day ({usual}); "
                             f"too few orders to judge, so treat this number as noise")

    # b. Raw vs trusted: did the raw number move away from the trusted one?
    if incident["layer"] == "raw":
        raw_total = raw["raw_by_segment"].sum(axis=1)
        ratio = (raw_total / raw["trusted_sales"]).dropna()
        during, before = window_masks(ratio.index, start, end)
        normal_ratio, incident_ratio = ratio[before].median(), ratio[during].median()
        driver = explain_drivers({raw["raw_label"]: raw["raw_by_segment"]}, start, end)
        if pd.notna(incident_ratio) and abs(incident_ratio / normal_ratio - 1) >= RATIO_CHANGE:
            return ("DATA PROBLEM", f"raw revenue was {incident_ratio:.1f}x trusted net sales "
                                    f"(normally {normal_ratio:.1f}x), so the raw feed is wrong, "
                                    f"not the business; {driver}")
        agree = (f"not a data problem: trusted net sales moved together with raw revenue "
                 f"(ratio {incident_ratio:.1f}x, normally {normal_ratio:.1f}x); {driver}")
        event = event_context(start, end, ctx["events"])
        if incident["alert_days"] >= 2 or event:
            return ("BUSINESS CHANGE", agree)
        return ("ONE-DAY BLIP", agree)

    # c. Not settled yet: the most recent days, with orders still pending
    if (data_end - end).days < RECENT_DAYS:
        mix = raw["status_mix"]
        pending_share = mix.get(raw["pending_status"], 0) / mix.sum(axis=1)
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
    event = event_context(start, end, ctx["events"])
    if incident["alert_days"] == 1 and event:
        return ("BUSINESS CHANGE", f"a known calendar event ({event}); {driver}")
    if incident["alert_days"] >= 2:
        return ("BUSINESS CHANGE", f"lasted {incident['alert_days']} alert days; {driver}")
    return ("ONE-DAY BLIP", f"a single unusual day, probably normal variation; {driver}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dataset", choices=DOCS, default="brightcart")
    dataset = parser.parse_args().dataset
    alerts_path, out_path = DOCS[dataset] / "anomaly_alerts.csv", DOCS[dataset] / "root_cause.csv"

    if not alerts_path.exists():
        sys.exit(f"Run python scripts/anomaly_alerts.py --dataset {dataset} first.")
    alerts = pd.read_csv(alerts_path, parse_dates=["date"])

    try:
        ctx = brightcart_context() if dataset == "brightcart" else olist_context()
    except subprocess.CalledProcessError as error:
        sys.exit(f"MetricFlow query failed:\n{error.stderr}")
    data_end = ctx["status_mix"].index.max()

    incidents = group_incidents(alerts)
    verdicts = incidents.apply(lambda row: judge(row, ctx, data_end), axis=1)
    incidents["verdict"] = [v[0] for v in verdicts]
    incidents["explanation"] = [v[1] for v in verdicts]
    incidents["context"] = incidents.apply(lambda r: event_context(r["start"], r["end"], ctx["events"]), axis=1)
    incidents = incidents.sort_values("start").reset_index(drop=True)

    out_path.parent.mkdir(exist_ok=True)
    incidents.to_csv(out_path, index=False)

    print(f"{len(alerts)} alert days -> {len(incidents)} incidents\n")
    print(incidents["verdict"].value_counts().to_string(), "\n")
    for _, r in incidents.iterrows():
        days = r["start"].strftime("%Y-%m-%d")
        if r["end"] != r["start"]:
            days += f" to {r['end'].strftime('%Y-%m-%d')}"
        context = f" [{r['context']}]" if r["context"] else ""
        print(f"{days}  {r['kpi']} {r['alert_type']}{context}")
        print(f"    {r['verdict']}: {r['explanation']}")
    print(f"\nSaved {out_path.relative_to(PROJECT_DIR)}")


if __name__ == "__main__":
    main()
