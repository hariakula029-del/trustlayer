"""
Shared helpers for the AI benchmark:

  run_sql(sql)           run one SELECT query safely and return the rows
  run_semantic(request)  turn a semantic-layer request into `mf query` and return the rows
  pick_answer(...)       read the final answer out of the result rows
  is_correct(...)        compare an answer with the official one

AI-written SQL is never trusted blindly: it runs on a read-only connection,
with file and network access switched off, one statement only, and a time limit.
"""

import csv
import re
import subprocess
import tempfile
import threading
from pathlib import Path

import duckdb

PROJECT_DIR = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_DIR / "warehouse" / "trustlayer.duckdb"
DBT_DIR = PROJECT_DIR / "transform"

SQL_TIMEOUT_SECONDS = 30
MF_TIMEOUT_SECONDS = 180
MAX_ROWS = 50


class QueryError(Exception):
    """The query could not run. The message is shown to the AI so it can fix it."""


# ---------- SQL ----------

def run_sql(sql):
    sql = sql.strip().rstrip(";").strip()
    if ";" in sql:
        raise QueryError("Only one SQL statement is allowed.")
    if not re.match(r"(?is)^\s*(select|with)\b", sql):
        raise QueryError("Only SELECT (or WITH ... SELECT) queries are allowed.")

    con = duckdb.connect(str(DB_PATH), read_only=True)
    timer = threading.Timer(SQL_TIMEOUT_SECONDS, con.interrupt)
    try:
        con.execute("SET enable_external_access = false")
        con.execute("SET lock_configuration = true")
        timer.start()
        cursor = con.execute(sql)
        columns = [d[0] for d in cursor.description]
        rows = cursor.fetchmany(MAX_ROWS)
    except duckdb.Error as e:
        raise QueryError(str(e).splitlines()[0][:500]) from e
    finally:
        timer.cancel()
        con.close()
    return [dict(zip(columns, row)) for row in rows]


# ---------- Semantic layer (MetricFlow) ----------

def mf_command(request):
    """Build the `mf query` command line from a semantic-layer request (a dict)."""
    if not request.get("metrics"):
        raise QueryError("The request needs at least one metric.")
    cmd = ["mf", "query", "--quiet", "--metrics", ",".join(request["metrics"])]
    if request.get("group_by"):
        cmd += ["--group-by", ",".join(request["group_by"])]
    for condition in request.get("where") or []:
        cmd += ["--where", condition]
    if request.get("start_date"):
        cmd += ["--start-time", str(request["start_date"])]
    if request.get("end_date"):
        cmd += ["--end-time", str(request["end_date"])]
    if request.get("order"):
        cmd += ["--order", ",".join(request["order"])]
    if request.get("limit"):
        cmd += ["--limit", str(int(request["limit"]))]
    return cmd


def run_semantic(request):
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "result.csv"
        cmd = mf_command(request) + ["--csv", str(out)]
        try:
            done = subprocess.run(cmd, cwd=DBT_DIR, capture_output=True, text=True,
                                  timeout=MF_TIMEOUT_SECONDS)
        except subprocess.TimeoutExpired as e:
            raise QueryError("The semantic layer query took too long.") from e
        if done.returncode != 0 or not out.exists():
            message = (done.stderr or done.stdout).strip().splitlines()
            # keep the useful part of MetricFlow's error, not the whole traceback
            useful = [line for line in message if line.strip() and not line.startswith("  File ")]
            raise QueryError(" ".join(useful[-6:])[:800] or "The semantic layer query failed.")
        with out.open() as f:
            rows = list(csv.DictReader(f))
    return rows[:MAX_ROWS]


# ---------- Reading and grading answers ----------

def to_number(value):
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).replace(",", "").replace("$", "").strip()
    try:
        return float(text)
    except ValueError:
        return None


def pick_answer(rows, answer_type, column=None):
    """The answer is the first row: its `column` if given, otherwise its first column."""
    if not rows:
        return None
    row = rows[0]
    key = column if column in row else next(iter(row))
    value = row[key]
    if answer_type == "number":
        return to_number(value)
    return None if value is None else str(value)


def normalize_label(value):
    text = str(value).strip().lower()
    month = re.match(r"^(\d{4})-(\d{2})", text)
    if month:
        return f"{month.group(1)}-{month.group(2)}"
    return re.sub(r"[^a-z0-9]", "", text)


def is_correct(answer, expected, answer_type, tolerance=0.005):
    """Numbers: within 0.5% of the official value (rates may also be given as percents).
    Labels: the same name, ignoring case, spaces and punctuation."""
    if answer is None:
        return False
    if answer_type == "label":
        return normalize_label(answer) == normalize_label(expected)
    answer, expected = float(answer), float(expected)

    def close(a):
        return abs(a - expected) <= tolerance * max(abs(expected), 1e-9)

    if close(answer):
        return True
    # a rate written as a percent (55.4 instead of 0.554) still counts
    return abs(expected) <= 1 and 1 < abs(answer) <= 100 and close(answer / 100)
