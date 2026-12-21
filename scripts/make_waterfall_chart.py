"""
Draw the revenue waterfall (naive revenue -> net sales) as a PNG for the README.

Reads trust.revenue_waterfall from the warehouse - run `dbt build` first.

Run:  python scripts/make_waterfall_chart.py
"""

import sys
from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")                       # draw to a file, no window
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

PROJECT_DIR = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_DIR / "warehouse" / "trustlayer.duckdb"
OUT_PATH = PROJECT_DIR / "docs" / "revenue_waterfall.png"

# Colors (validated for color-blind readers)
TOTAL = "#257de0"        # blue: a revenue total
REMOVED = "#ec4647"      # red: dollars removed by one fix
INK = "#191919"
INK_2 = "#666666"
GRID = "#e7e7e7"
AXIS = "#c2c2c2"


def money(x):
    x = abs(x)
    return f"${x / 1e6:.2f}M" if x >= 1e6 else f"${x / 1e3:.0f}K"


def main(db_path):
    con = duckdb.connect(str(db_path), read_only=True)
    steps = con.execute(
        "select step_name, step_type, amount, running_total "
        "from trust.revenue_waterfall order by step_number"
    ).fetchall()
    con.close()

    fig, ax = plt.subplots(figsize=(11, 6.4), dpi=200)
    y = list(range(len(steps)))[::-1]          # first step at the top

    for row, (name, kind, amount, running) in zip(y, steps):
        amount, running = float(amount), float(running)
        if kind in ("total", "subtotal"):
            left, width, color = 0, running, TOTAL
            label = money(running)
        else:
            left, width, color = running, -amount, REMOVED
            label = "−" + money(amount)
        ax.barh(row, width, left=left, height=0.62, color=color, edgecolor="white", linewidth=1)
        ax.text(left + width + 40_000, row, label, va="center", ha="left",
                fontsize=10, color=INK, fontweight="bold" if kind == "total" else "normal")

    # Thin connectors: where each bar ends, the next one starts
    for (row, (_, kind, amount, running)), next_row in zip(zip(y, steps), y[1:]):
        ax.plot([float(running)] * 2, [row - 0.31, next_row + 0.31], color=AXIS, linewidth=0.8)

    ax.set_yticks(y)
    ax.set_yticklabels([s[0] for s in steps], fontsize=10.5, color=INK)
    ax.xaxis.set_major_formatter(lambda v, _: f"${v / 1e6:.0f}M")
    ax.tick_params(axis="x", colors=INK_2, labelsize=9)
    ax.tick_params(axis="y", length=0)
    ax.set_xlim(0, float(steps[0][3]) * 1.13)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(AXIS)

    naive, net = float(steps[0][3]), float(steps[-1][3])
    fig.text(0.02, 0.965, f"Naive revenue of {money(naive)} overstates BrightCart's net sales by {naive / net - 1:.0%}",
             ha="left", va="top", fontsize=14, fontweight="bold", color=INK)
    fig.text(0.02, 0.915, "Each red bar removes one data problem or non-revenue item. "
             f"Every dollar of the {money(naive - net)} gap is explained.",
             ha="left", va="top", fontsize=10, color=INK_2)
    ax.legend(handles=[Patch(color=TOTAL, label="Revenue total"), Patch(color=REMOVED, label="Removed")],
              loc="lower right", frameon=False, fontsize=9.5, labelcolor=INK_2)

    fig.tight_layout(rect=(0, 0, 1, 0.88))
    OUT_PATH.parent.mkdir(exist_ok=True)
    fig.savefig(OUT_PATH, facecolor="white")
    print(f"Saved {OUT_PATH}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else DB_PATH)
