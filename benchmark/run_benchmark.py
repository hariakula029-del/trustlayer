"""
Run the TrustLayer AI benchmark: three AI analysts answer the same 30 business
questions, and each answer is graded against the official answer key.

Run from the trustlayer folder (after make_answer_key.py):
    python benchmark/run_benchmark.py                       # everything
    python benchmark/run_benchmark.py --questions Q01,Q12   # a quick test
    python benchmark/run_benchmark.py --analysts semantic   # one analyst
    python benchmark/run_benchmark.py --resume              # continue the last run

Every answer is saved to benchmark/results/run_<model>_<time>.jsonl as it
arrives, and a summary is printed and saved at the end. If the free tier's
daily limit is reached, the run stops cleanly; --resume continues it later
(for example the next day) without asking the same questions again.
"""

import argparse
import csv
import json
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import yaml

from analysts import answer, build_analysts
from llm import MODEL, DailyQuotaExceeded
from tools import is_correct

BENCH_DIR = Path(__file__).resolve().parent
RESULTS_DIR = BENCH_DIR / "results"
PAUSE_SECONDS = 4  # stay under the free tier's requests-per-minute limit


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--questions", help="comma-separated ids, e.g. Q01,Q12 (default: all)")
    parser.add_argument("--analysts", help="comma-separated: raw_sql,clean_sql,semantic (default: all)")
    parser.add_argument("--resume", action="store_true",
                        help=f"continue the latest run of {MODEL} instead of starting a new one")
    args = parser.parse_args()

    questions = yaml.safe_load((BENCH_DIR / "questions.yaml").read_text())["questions"]
    key = json.loads((BENCH_DIR / "answer_key.json").read_text())
    if args.questions:
        wanted = set(args.questions.split(","))
        questions = [q for q in questions if q["id"] in wanted]
    analysts = build_analysts()
    if args.analysts:
        wanted = set(args.analysts.split(","))
        analysts = [a for a in analysts if a.name in wanted]

    RESULTS_DIR.mkdir(exist_ok=True)
    records = []
    previous = sorted(RESULTS_DIR.glob(f"run_{MODEL}_*.jsonl"))
    if args.resume and previous:
        out_path = previous[-1]
        records = [json.loads(line) for line in out_path.read_text().splitlines() if line.strip()]
        # answers lost to a problem in OUR code (an unreadable reply) are asked again
        harness_errors = [r for r in records if (r.get("error") or "").startswith("model reply was not valid JSON")]
        if harness_errors:
            records = [r for r in records if r not in harness_errors]
            out_path.write_text("".join(json.dumps(r, default=str) + "\n" for r in records))
            print(f"Asking again {len(harness_errors)} questions whose reply could not be read")
        print(f"Resuming {out_path.name}: {len(records)} answers already saved")
    else:
        out_path = RESULTS_DIR / f"run_{MODEL}_{datetime.now():%Y%m%d_%H%M}.jsonl"
    stamp = out_path.stem.removeprefix(f"run_{MODEL}_")
    done = {(r["question_id"], r["analyst"]) for r in records}
    print(f"Model: {MODEL} | {len(questions)} questions x {len(analysts)} analysts -> {out_path.name}\n")

    with out_path.open("a") as out:
        for q in questions:
            expected = key[q["id"]]["answer"]
            for analyst in analysts:
                if (q["id"], analyst.name) in done:
                    continue
                started = time.time()
                try:
                    record = answer(analyst, q)
                except DailyQuotaExceeded as e:
                    left = len(questions) * len(analysts) - len(records)
                    print(f"\n⏸️  {e} {len(records)} answers saved, {left} to go.\n"
                          "    Run again with --resume when the limit resets (usually the next day).")
                    summarize(records, analysts, stamp)
                    return
                record.update({
                    "question_id": q["id"], "difficulty": q["difficulty"], "model": MODEL,
                    "expected": expected, "seconds": round(time.time() - started, 1),
                })
                record["correct"] = is_correct(record["answer"], expected, q["answer_type"])
                records.append(record)
                out.write(json.dumps(record, default=str) + "\n")
                out.flush()
                mark = "RIGHT" if record["correct"] else "WRONG"
                detail = record["error"] or f"{record['answer']!r} (expected {expected!r})"
                print(f"{q['id']} {analyst.name:<10} {mark} {str(detail)[:110]}")
                time.sleep(PAUSE_SECONDS)

    summarize(records, analysts, stamp)


def summarize(records, analysts, stamp):
    by = defaultdict(lambda: defaultdict(lambda: [0, 0]))  # analyst -> group -> [correct, total]
    tokens = defaultdict(lambda: [0, 0])
    for r in records:
        for group in ("all", r["difficulty"]):
            by[r["analyst"]][group][0] += r["correct"]
            by[r["analyst"]][group][1] += 1
        tokens[r["analyst"]][0] += r["tokens_in"]
        tokens[r["analyst"]][1] += r["tokens_out"]

    rows = []
    print("\nAccuracy")
    print(f"{'analyst':<10} {'all':>10} {'easy':>8} {'medium':>8} {'hard':>8} {'tokens in/out':>16}")
    for a in analysts:
        cells = {g: by[a.name][g] for g in ("all", "easy", "medium", "hard")}
        fmt = {g: (f"{c}/{t}" if t else "-") for g, (c, t) in cells.items()}
        print(f"{a.name:<10} {fmt['all']:>10} {fmt['easy']:>8} {fmt['medium']:>8} {fmt['hard']:>8} "
              f"{tokens[a.name][0]:>9,}/{tokens[a.name][1]:<,}")
        c, t = cells["all"]
        rows.append({"analyst": a.name, "model": MODEL, "correct": c, "total": t,
                     "accuracy": round(c / t, 3) if t else None,
                     **{f"{g}_correct": cells[g][0] for g in ("easy", "medium", "hard")},
                     **{f"{g}_total": cells[g][1] for g in ("easy", "medium", "hard")},
                     "tokens_in": tokens[a.name][0], "tokens_out": tokens[a.name][1]})

    summary_path = RESULTS_DIR / f"summary_{MODEL}_{stamp}.csv"
    with summary_path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"\nSaved {summary_path.name}")


if __name__ == "__main__":
    main()
