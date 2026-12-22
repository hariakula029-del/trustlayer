"""
Ask TrustLayer: type any business question about BrightCart and get an answer
from the semantic layer, with a warning when the answer relies on a KPI whose
Trust Score is Medium or Low.

How it works:
  1. The AI turns the question into a semantic-layer request (metrics,
     dimensions, filters). It never writes SQL: MetricFlow does, from the
     official KPI definitions.
  2. MetricFlow runs the request on the warehouse.
  3. The Trust Score of every KPI used is looked up in trust.kpi_trust_scores.
  4. The AI writes a short answer from the result rows only, and the trust
     warnings are added underneath, word for word from the trust layer.

Run (from the trustlayer folder):
    python benchmark/ask.py                                      # type questions
    python benchmark/ask.py "What was CAC by channel in 2026?"   # one question
"""

import json
import sys

import duckdb

from analysts import SemanticAnalyst
from llm import DailyQuotaExceeded, ask_json
from tools import DB_PATH, QueryError, run_semantic

SHOW_ROWS = 12

EXTRA_RULES = """
This time a person is asking, not a test:
- The result may be a table. Group by whatever the question asks for, and only use
  limit when the question asks for a top N or a single "which".
- If the question cannot be answered with these metrics and dimensions, reply
  {"cannot_answer": "<one short sentence explaining what data is missing>"}.
"""

ANSWER_RULES = """You write short answers for business people at BrightCart.
Use ONLY the result rows you are given. Do not add facts, causes or advice.
Write 1 to 3 plain sentences. Format numbers for people: money with $ and commas,
rates (fractions between 0 and 1) as percents with one decimal, months as "Oct 2026".
If there are many rows, mention only the highest and the lowest (never more than 3 values).
Reply as JSON: {"answer": "<text>"}"""


def trust_for(metrics):
    """Trust Score rows for the KPIs used (helper metrics have no score of their own)."""
    con = duckdb.connect(str(DB_PATH), read_only=True)
    rows = con.execute(
        "select metric_name, metric_label, trust_score, trust_level, main_issue, main_issue_explanation "
        "from trust.kpi_trust_scores where list_contains(?, metric_name) order by trust_score",
        [metrics]).fetchall()
    con.close()
    return rows


def request_for(question, analyst):
    """Ask the AI for a semantic-layer request, run it, and retry once if it fails."""
    prompt = f"Question: {question}"
    for attempt in range(2):
        request, _ = ask_json(analyst.system, prompt)
        if request.get("cannot_answer"):
            return request, None
        try:
            if not request.get("metrics"):
                raise QueryError("The reply must include a metrics list.")
            return request, run_semantic(request)
        except QueryError as e:
            if attempt == 1:
                raise
            prompt += (f"\n\nYour previous request:\n{json.dumps(request)}\n"
                       f"It failed with: {e}\nFix it and reply again.")


def tidy(value):
    """Round long decimals and drop midnight times, for display only."""
    text = str(value)
    if text.endswith(" 00:00:00"):
        return text[:-9]
    try:
        number = float(text)
    except ValueError:
        return text
    return f"{number:,.4f}" if abs(number) < 1 else f"{number:,.2f}"


def show_table(rows):
    if not rows:
        print("  (no rows)")
        return
    columns = list(rows[0])
    shown = [{c: tidy(r[c]) for c in columns} for r in rows[:SHOW_ROWS]]
    widths = [max(len(c), *(len(str(r[c])) for r in shown)) for c in columns]
    print("  " + "  ".join(c.ljust(w) for c, w in zip(columns, widths)))
    for r in shown:
        print("  " + "  ".join(str(r[c]).ljust(w) for c, w in zip(columns, widths)))
    if len(rows) > SHOW_ROWS:
        print(f"  ... {len(rows) - SHOW_ROWS} more rows")


def ask(question, analyst):
    print("\nThinking...")
    try:
        request, rows = request_for(question, analyst)
    except QueryError as e:
        print(f"Sorry, the semantic layer could not answer that: {e}")
        return
    if rows is None:
        print(f"I can't answer that from BrightCart's KPIs: {request['cannot_answer']}")
        return

    # time series read best in date order (MetricFlow returns groups unordered)
    time_columns = [c for c in (request.get("group_by") or []) if c.startswith("metric_time")]
    if time_columns and not request.get("order") and rows and time_columns[0] in rows[0]:
        rows.sort(key=lambda r: r[time_columns[0]])

    reply, _ = ask_json(ANSWER_RULES, f"Question: {question}\nResult rows:\n{json.dumps(rows[:50])}")
    print(f"\nANSWER\n  {reply.get('answer', '(no answer)')}")

    print("\nDATA")
    show_table(rows)

    print("\nCAN WE TRUST IT?")
    scores = trust_for(request["metrics"])
    if not scores:
        print("  No Trust Score for these metrics (they are helper metrics).")
    for name, label, score, level, issue, explanation in scores:
        print(f"  {label}: Trust Score {score:.1f} ({level})")
        if level != "High":
            print(f"    WARNING: {issue}. {explanation}")
            if level == "Low":
                print("    Treat this as a direction to check, not a fact to act on.")

    how = {k: request[k] for k in ("metrics", "group_by", "where", "start_date", "end_date",
                                   "order", "limit") if request.get(k)}
    print(f"\nHOW IT WAS COMPUTED (semantic layer request)\n  {json.dumps(how)}")


def main():
    analyst = SemanticAnalyst()
    analyst.system += EXTRA_RULES
    try:
        if len(sys.argv) > 1:
            ask(" ".join(sys.argv[1:]), analyst)
            return
        print("Ask TrustLayer about BrightCart (orders Jan 2025 - Nov 2026). Type 'quit' to stop.")
        while True:
            question = input("\nYour question: ").strip()
            if question.lower() in {"quit", "exit", "q", ""}:
                break
            ask(question, analyst)
    except DailyQuotaExceeded as e:
        print(f"\n{e} Try again tomorrow.")


if __name__ == "__main__":
    main()
