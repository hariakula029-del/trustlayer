"""
The three AI analysts. They get the same questions and the same conventions;
only what they can SEE and USE differs:

  raw_sql    sees the raw source tables (as loaded, messy) and writes SQL
  clean_sql  sees the cleaned dbt marts (with dbt's documentation) and writes SQL
  semantic   sees the semantic layer's metrics and dimensions and asks MetricFlow,
             which writes the SQL from the official definitions

To be fair, every analyst gets a short description of its data: columns, a few
sample rows, and the values of low-cardinality columns (like a real analyst
would look up before writing a query). Each analyst may fix its query once if
it fails.
"""

import json
import subprocess
from pathlib import Path

import duckdb

from llm import ask_json
from tools import DB_PATH, DBT_DIR, QueryError, pick_answer, run_semantic, run_sql

BENCH_DIR = Path(__file__).resolve().parent
MANIFEST = DBT_DIR / "target" / "manifest.json"
CATALOG = BENCH_DIR / "semantic_catalog.json"

HIDDEN_COLUMNS = {"first_name", "last_name", "email", "phone", "customer_email"}  # personal data
MAX_VALUES = 12  # list the values of columns with at most this many distinct values

COMMON_RULES = """You are a data analyst at BrightCart, an online store.
The data covers orders from 2025-01-01 to 2026-11-30.
Answer conventions:
- money is in US dollars
- rates and shares are fractions between 0 and 1 (55% = 0.55)
- months are written YYYY-MM
- "all time" or no date in the question means all the data
Reply with JSON only."""


# ---------- Describing the data to each analyst ----------

def describe_schema(schema, notes=None):
    """Tables, columns, types, sample rows and small value lists for one schema."""
    notes = notes or {}
    con = duckdb.connect(str(DB_PATH), read_only=True)
    tables = [r[0] for r in con.execute(
        "select table_name from information_schema.tables where table_schema = ? order by 1",
        [schema]).fetchall()]
    parts = []
    for table in tables:
        full = f"{schema}.{table}"
        columns = con.execute(
            "select column_name, data_type from information_schema.columns "
            "where table_schema = ? and table_name = ? order by ordinal_position",
            [schema, table]).fetchall()
        rows = con.execute(f"select count(*) from {full}").fetchone()[0]
        lines = [f"TABLE {full}  ({rows:,} rows)"]
        if table in notes and notes[table]["description"]:
            lines.append(f"  description: {notes[table]['description']}")
        for name, dtype in columns:
            line = f"  - {name} {dtype}"
            col_note = notes.get(table, {}).get("columns", {}).get(name)
            if col_note:
                line += f"  -- {col_note}"
            if name not in HIDDEN_COLUMNS:
                distinct = con.execute(f'select count(distinct "{name}") from {full}').fetchone()[0]
                if 0 < distinct <= MAX_VALUES:
                    values = [r[0] for r in con.execute(
                        f'select distinct "{name}" from {full} order by 1 nulls last').fetchall()]
                    line += f"  values: {values}"
            lines.append(line)
        sample = con.execute(f"select * from {full} using sample reservoir(3 rows) repeatable (42)").fetchall()
        names = [c[0] for c in columns]
        lines.append("  sample rows:")
        for row in sample:
            shown = {n: ("<hidden>" if n in HIDDEN_COLUMNS else (None if v is None else str(v)))
                     for n, v in zip(names, row)}
            lines.append(f"    {json.dumps(shown)}")
        parts.append("\n".join(lines))
    con.close()
    return "\n\n".join(parts)


def marts_notes():
    """dbt's own documentation of the marts (model and column descriptions)."""
    manifest = json.loads(MANIFEST.read_text())
    notes = {}
    for node in manifest["nodes"].values():
        if node["resource_type"] == "model" and node["schema"] == "marts":
            notes[node["name"]] = {
                "description": node.get("description", ""),
                "columns": {c: d["description"] for c, d in node["columns"].items() if d.get("description")},
            }
    return notes


def semantic_catalog():
    """Metrics (official + helpers) and the dimensions each one can use. Built once, then cached."""
    if CATALOG.exists():
        return json.loads(CATALOG.read_text())
    manifest = json.loads(MANIFEST.read_text())
    metrics = []
    for m in sorted(manifest["metrics"].values(), key=lambda m: m["name"]):
        listed = subprocess.run(["mf", "list", "dimensions", "--metrics", m["name"]],
                                cwd=DBT_DIR, capture_output=True, text=True, check=True).stdout
        dims = sorted(line.split("•", 1)[1].strip() for line in listed.splitlines() if "•" in line)
        metrics.append({
            "name": m["name"],
            "label": m["label"],
            "description": m.get("description") or "",
            "helper": bool(m["config"]["meta"].get("helper")),
            "dimensions": dims,
        })
    con = duckdb.connect(str(DB_PATH), read_only=True)
    values = {
        "order__sales_channel": "select distinct sales_channel from marts.fct_orders",
        "order__order_status": "select distinct order_status from marts.fct_orders",
        "customer__acquisition_channel": "select distinct acquisition_channel from marts.dim_customers",
        "acquisition_day__channel": "select distinct channel from marts.fct_acquisition_daily",
        "product__category": "select distinct category from marts.dim_products",
        "ticket__reason": "select distinct reason from marts.fct_support_tickets",
        "ticket__priority": "select distinct priority from marts.fct_support_tickets",
    }
    values = {dim: sorted(r[0] for r in con.execute(sql).fetchall()) for dim, sql in values.items()}
    con.close()
    catalog = {"metrics": metrics, "dimension_values": values}
    CATALOG.write_text(json.dumps(catalog, indent=2) + "\n")
    return catalog


# ---------- The analysts ----------

class SqlAnalyst:
    def __init__(self, name, schema, data_story, notes=None):
        self.name = name
        self.system = (
            f"{COMMON_RULES}\n\n"
            f"You answer by writing ONE DuckDB SQL query. {data_story}\n"
            "The query must return exactly one row, with the answer in the FIRST column.\n"
            'Reply as JSON: {"sql": "<your query>"}\n\n'
            f"DATABASE:\n{describe_schema(schema, notes)}"
        )

    def request(self, prompt):
        reply, tokens = ask_json(self.system, prompt)
        return reply.get("sql", ""), tokens

    def execute(self, sql, answer_type):
        return pick_answer(run_sql(sql), answer_type)


class SemanticAnalyst:
    name = "semantic"

    def __init__(self):
        catalog = semantic_catalog()
        metric_lines = []
        for m in catalog["metrics"]:
            kind = "helper" if m["helper"] else "official KPI"
            metric_lines.append(f"- {m['name']} ({kind}): {m['label']}. {m['description']}\n"
                                f"    dimensions: {', '.join(m['dimensions'])}")
        values = "\n".join(f"- {d}: {v}" for d, v in catalog["dimension_values"].items())
        self.system = (
            f"{COMMON_RULES}\n\n"
            "You answer by asking the company's semantic layer (MetricFlow). It holds the official, "
            "governed definition of every metric and writes the SQL itself. You choose metrics, "
            "dimensions and filters.\n"
            "Reply as JSON with these keys (leave out the ones you don't need):\n"
            '{"metrics": ["<metric>"], "group_by": ["<dimension>"], '
            '"where": ["<filter>"], "start_date": "YYYY-MM-DD", "end_date": "YYYY-MM-DD", '
            '"order": ["<metric or dimension, prefix - for descending>"], "limit": <n>}\n'
            "Rules:\n"
            "- For a number, put the metric that answers the question FIRST in metrics.\n"
            "- For a 'which ...' question, group by that dimension, order by the metric and use "
            "limit 1. The answer is read from the first group_by column of the first row.\n"
            "- start_date and end_date filter on the metric's own date (both inclusive).\n"
            "- To group by month use the dimension metric_time__month.\n"
            "- Filter syntax: \"{{ Dimension('ticket__priority') }} = 'high'\". "
            "For a true/false dimension: \"{{ Dimension('order__is_delivered_late') }}\".\n\n"
            f"METRICS:\n" + "\n".join(metric_lines) + f"\n\nDIMENSION VALUES:\n{values}"
        )

    def request(self, prompt):
        reply, tokens = ask_json(self.system, prompt)
        return reply, tokens

    def execute(self, request, answer_type):
        if not isinstance(request, dict) or not request.get("metrics"):
            raise QueryError("The reply must be a JSON object with a metrics list.")
        rows = run_semantic(request)
        column = request["metrics"][0] if answer_type == "number" else (request.get("group_by") or [None])[0]
        return pick_answer(rows, answer_type, column)


def build_analysts():
    return [
        SqlAnalyst(
            "raw_sql", "raw",
            "The tables are the raw data exactly as the source systems sent it (every column is text). "
            "Check the data carefully before trusting it.",
        ),
        SqlAnalyst(
            "clean_sql", "marts",
            "The tables are the company's cleaned, tested data warehouse (a star schema built with dbt).",
            notes=marts_notes(),
        ),
        SemanticAnalyst(),
    ]


def answer(analyst, question):
    """Ask one analyst one question. One retry if the query fails or returns nothing."""
    prompt = f"Question: {question['question']}\nAnswer type: {question['answer_type']}"
    record = {"analyst": analyst.name, "attempts": 0, "tokens_in": 0, "tokens_out": 0,
              "request": None, "answer": None, "error": None}
    for attempt in range(2):
        record["attempts"] += 1
        try:
            request, tokens = analyst.request(prompt)
        except (ValueError, json.JSONDecodeError) as e:
            record["error"] = f"model reply was not valid JSON: {e}"
            break
        record["tokens_in"] += tokens["input"]
        record["tokens_out"] += tokens["output"]
        record["request"] = request
        try:
            record["answer"] = analyst.execute(request, question["answer_type"])
            record["error"] = None if record["answer"] is not None else "the query returned no answer"
        except QueryError as e:
            record["error"] = str(e)
        if record["error"] is None:
            break
        prompt += (f"\n\nYour previous attempt:\n{json.dumps(request)}\n"
                   f"It failed with: {record['error']}\nFix it and reply again.")
    return record
