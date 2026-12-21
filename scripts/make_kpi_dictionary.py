"""
Generate docs/kpi_dictionary.md: a plain-English guide to every official KPI.

Everything comes from the project itself, so the dictionary can never go
out of date:
  - meaning, owner, question  -> metrics.yml (via dbt's manifest)
  - formula                   -> the semantic models
  - current value             -> MetricFlow
  - Trust Score and caveat    -> trust.kpi_trust_scores

Run after `dbt build` (from the trustlayer folder):
    python scripts/make_kpi_dictionary.py
"""

import csv
import json
import subprocess
import tempfile
from datetime import date
from pathlib import Path

import duckdb

PROJECT_DIR = Path(__file__).resolve().parent.parent
DBT_DIR = PROJECT_DIR / "transform"
MANIFEST = DBT_DIR / "target" / "manifest.json"
DB_PATH = PROJECT_DIR / "warehouse" / "trustlayer.duckdb"
OUT_PATH = PROJECT_DIR / "docs" / "kpi_dictionary.md"

LEVEL_ICON = {"High": "🟢", "Medium": "🟡", "Low": "🔴"}
AGG_WORDS = {"sum": "Sum of", "count": "Count of", "average": "Average of", "count_distinct": "Distinct count of"}


def load_metrics():
    manifest = json.loads(MANIFEST.read_text())
    measures = {}
    for sm in manifest["semantic_models"].values():
        for m in sm["measures"]:
            measures[m["name"]] = (m, sm["name"])
    metrics = {m["name"]: m for m in manifest["metrics"].values()}
    return metrics, measures


def measure_text(measure_name, measures):
    m, model = measures[measure_name]
    expr = m.get("expr") or m["name"]
    return f"{AGG_WORDS.get(m['agg'], m['agg'])} `{expr}` in *{model}*"


def formula(metric, metrics, measures):
    params = metric["type_params"]
    if metric["type"] == "simple":
        return measure_text(params["measure"]["name"], measures)
    if metric["type"] == "ratio":
        num, den = metrics[params["numerator"]["name"]], metrics[params["denominator"]["name"]]
        return (f"**{num['label']}** ÷ **{den['label']}**<br>"
                f"• {num['label']}: {formula(num, metrics, measures)}<br>"
                f"• {den['label']}: {formula(den, metrics, measures)}")
    return metric["type"]


def current_values(names):
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "kpis.csv"
        subprocess.run(["mf", "query", "--metrics", ",".join(names), "--csv", str(out)],
                       cwd=DBT_DIR, check=True, capture_output=True)
        with out.open() as f:
            row = next(csv.DictReader(f))
    return {k: float(v) for k, v in row.items() if v}


def fmt(value, kind):
    if value is None:
        return "–"
    if kind == "money":
        return f"${value / 1e6:,.2f}M" if value >= 1e6 else f"${value:,.2f}" if value < 1000 else f"${value:,.0f}"
    if kind == "percent":
        return f"{value:.1%}"
    if kind == "score":
        return f"{value:.2f} / 5"
    return f"{value:,.0f}"


def main():
    metrics, measures = load_metrics()
    official = [m for m in metrics.values() if not m["config"]["meta"].get("helper")]
    official.sort(key=lambda m: (m["config"]["meta"]["owner"], m["label"]))

    values = current_values([m["name"] for m in official])
    con = duckdb.connect(str(DB_PATH), read_only=True)
    trust = {r[0]: r[1:] for r in con.execute(
        "select metric_name, trust_score, trust_level, main_issue, main_issue_explanation "
        "from trust.kpi_trust_scores").fetchall()}
    con.close()

    lines = [
        "# BrightCart KPI dictionary",
        "",
        f"*Generated automatically on {date.today():%B %d, %Y} from the semantic layer and the Trust Score. "
        "Do not edit by hand: run `python scripts/make_kpi_dictionary.py`.*",
        "",
        "Every number below has **one** official definition. Dashboards, analysts and the AI "
        "analyst all use these definitions, so the same question always gets the same answer.",
        "",
        "**Trust levels:** 🟢 High (95+) use with confidence · 🟡 Medium (85–95) mention the caveat · "
        "🔴 Low (below 85) explain the gap before deciding anything",
        "",
        "## Summary",
        "",
        "| KPI | Question it answers | Current value | Trust | Owner |",
        "|---|---|---|---|---|",
    ]
    for m in official:
        meta = m["config"]["meta"]
        score, level = trust[m["name"]][:2]
        lines.append(f"| [{m['label']}](#{m['name']}) | {meta['question']} | "
                     f"{fmt(values.get(m['name']), meta['format'])} | "
                     f"{LEVEL_ICON[level]} {score:.1f} | {meta['owner']} |")

    lines += ["", "## Definitions", ""]
    for m in official:
        meta = m["config"]["meta"]
        score, level, issue, why = trust[m["name"]]
        lines += [
            f'<a id="{m["name"]}"></a>',
            f"### {m['label']}",
            "",
            f"**Question:** {meta['question']}  ",
            f"**Definition:** {m['description']}  ",
            f"**Owner:** {meta['owner']} · **Metric name:** `{m['name']}`  ",
            f"**Current value:** {fmt(values.get(m['name']), meta['format'])} (all time)",
            "",
            f"**Formula:** {formula(m, metrics, measures)}",
            "",
            f"**Trust:** {LEVEL_ICON[level]} **{score:.1f} ({level})**"
            + (f". Main caveat: *{issue}*. {why}." if issue else ". No known data quality issues."),
            "",
        ]

    OUT_PATH.write_text("\n".join(lines))
    print(f"Saved {OUT_PATH} ({len(official)} KPIs)")


if __name__ == "__main__":
    main()
