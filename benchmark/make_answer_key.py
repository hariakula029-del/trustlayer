"""
Build benchmark/answer_key.json: the official answer to every benchmark question.

Each answer is computed twice, in two independent ways:
  1. truth_sql   a hand-written SQL query on the clean marts
  2. gold        the semantic-layer (MetricFlow) request for the same question
If the two disagree, the script stops: either the question or a definition is wrong.

Run after `dbt build` (from the trustlayer folder):
    python benchmark/make_answer_key.py
"""

import json
from pathlib import Path

import yaml

from tools import is_correct, pick_answer, run_semantic, run_sql

BENCH_DIR = Path(__file__).resolve().parent
QUESTIONS = BENCH_DIR / "questions.yaml"
ANSWER_KEY = BENCH_DIR / "answer_key.json"


def semantic_answer(rows, request, answer_type):
    """For a number, read the first metric. For a label, read the first group-by column."""
    column = request["metrics"][0] if answer_type == "number" else (request.get("group_by") or [None])[0]
    return pick_answer(rows, answer_type, column)


def main():
    questions = yaml.safe_load(QUESTIONS.read_text())["questions"]
    key, problems = {}, []
    for q in questions:
        expected = pick_answer(run_sql(q["truth_sql"]), q["answer_type"])
        from_semantic = semantic_answer(run_semantic(q["gold"]), q["gold"], q["answer_type"])
        agree = is_correct(from_semantic, expected, q["answer_type"], tolerance=0.0001)
        print(f"{q['id']}  {'OK ' if agree else 'DIFF'}  sql={expected!r:<24} semantic={from_semantic!r}")
        if not agree:
            problems.append(q["id"])
        key[q["id"]] = {"answer": expected, "answer_type": q["answer_type"]}

    if problems:
        raise SystemExit(f"\nSQL and semantic layer disagree on: {', '.join(problems)}. Answer key not written.")
    ANSWER_KEY.write_text(json.dumps(key, indent=2) + "\n")
    print(f"\nAll {len(key)} answers agree. Wrote {ANSWER_KEY.name}")


if __name__ == "__main__":
    main()
