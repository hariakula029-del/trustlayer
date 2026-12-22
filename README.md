# TrustLayer: can we trust these numbers?

[![dbt tests](https://github.com/hariakula029-del/trustlayer/actions/workflows/dbt-tests.yml/badge.svg)](https://github.com/hariakula029-del/trustlayer/actions/workflows/dbt-tests.yml)

Most dashboards show a number. TrustLayer also shows **whether you should believe it**.

It is an end-to-end analytics project for an e-commerce business: messy raw data →
a tested dbt warehouse → a semantic layer of official KPIs → a **Trust Score for every KPI** →
anomaly alerts with root-cause verdicts → Tableau dashboards. It runs on two datasets:

| Dataset | What it is | Why |
|---|---|---|
| **BrightCart** | Synthetic store data with 19 data problems planted on purpose | Every problem has a known answer, so every check can be proven to work |
| **Olist** | 99,441 real orders from a Brazilian marketplace (2016–2018) | Proves the same methods hold up on real, unplanned problems |

One Dataset dropdown switches every dashboard between the two.

---

## Key results

**1. The "obvious" revenue number is wrong, and by how much.**
Adding up every amount in the raw tables overstates revenue badly. A step-by-step
waterfall explains every cent of the gap (a dbt test fails if even one cent is unexplained):

| | Naive revenue | Trusted net sales | Overstated by |
|---|---|---|---|
| BrightCart | $6.26M | $4.27M | **47%** (duplicates, a cents incident, refunds, tax, shipping) |
| Olist (real) | R$16.01M | R$13.22M | **21%** (orders with no items, cancellations, undelivered orders, freight) |

**2. An AI analyst is only as accurate as the data layer it queries.**
The same model (Gemini 3.5 Flash Lite) answered 30 business questions three ways:

| AI analyst queries… | Correct |
|---|---|
| Raw tables | 8 / 30 (27%) |
| Clean dbt tables | 25 / 30 (83%) |
| Semantic layer (governed KPIs) | **30 / 30 (100%)** |

*Illustrative, not a research result: one model, 30 questions, written by me knowing the data's traps.*

**Ask TrustLayer** turns this into a tool: type any business question, the AI asks the
semantic layer (it never writes SQL), and every answer comes with the Trust Score of the KPIs it used.

```
$ python benchmark/ask.py "What is customer acquisition cost by channel?"

ANSWER
  Customer acquisition cost ranges from $9.01 for email up to $59.19 for google_ads.

CAN WE TRUST IT?
  Customer acquisition cost (CAC): Trust Score 82.3 (Low)
    WARNING: Customers without acquisition channel. Customers with no channel can't be credited to any channel
    Treat this as a direction to check, not a fact to act on.
```

Questions the data can't answer (e.g. "How many employees?") get an honest "I can't answer that", not a guess.

**3. Alerts that say *why*, not just *what*.**
Anomaly detection (rolling 28-day median + MAD) caught **4 of 4** planted incidents in BrightCart.
Each alert then gets a verdict: **DATA PROBLEM**, **NOT SETTLED YET**, **THIN DATA**,
**BUSINESS CHANGE** or **ONE-DAY BLIP**, with the segment that drove it.
On real Olist data this surfaced:
- **Black Friday 2017** (1,176 orders in one day) correctly classified as a business change, not an error
- **84 days with zero orders** (Oct 2016 – Jan 2017): a data gap, flagged before anyone reads it as a sales collapse
- **Late deliveries, July 9–15, 2018**, driven by São Paulo customers (61% of late orders vs 24% normally)
- **A review-score "crash" in Sep 2018** that is really just 20 orders, so it's marked THIN DATA, not a crisis

**4. Finance and Marketing can both be right.**
Marketing reports gross bookings, Finance reports net sales. TrustLayer defines both
officially and bridges them to the cent: the gap is 29.5% at BrightCart and 19.8% at Olist.

---

## Dashboards

**Executive overview** (Olist, real data)
![Executive overview](docs/dashboard_executive.png)

**Can we trust these numbers?** Trust Score per KPI, revenue waterfall, quality checks
![Trust dashboard](docs/dashboard_trust.png)

**What changed, and can we trust it?** Alerts, incidents with verdicts, Finance vs Marketing gap
![Monitoring dashboard](docs/dashboard_monitoring.png)

---

## How it works

```
raw CSVs ──► DuckDB (raw) ──► dbt staging ──► intermediate ──► marts (star schema)
                                                                   │
                       ┌───────────────────────────────────────────┤
                       ▼                                           ▼
            MetricFlow semantic layer                    Trust layer
            (29 governed metrics)                        quality checks → Trust Score per KPI
                       │                                           │
                       └──────────► Tableau dashboards ◄───────────┘
                                    alerts · root cause · AI benchmark
```

| Layer | What it does | Where |
|---|---|---|
| Data generation | 2 years of BrightCart data with 19 planted problems (fixed seed) | `scripts/generate_data.py`, `docs/data_issues.md` |
| Staging | Cleans each source: types, spelling, units, duplicates | `transform/models/staging/` |
| Intermediate | Joins and fixes: customer de-duplication, payment netting | `transform/models/intermediate/` |
| Marts | Star schema: order and item facts, customer / product / date dimensions, SCD2 snapshot, incremental model | `transform/models/marts/` |
| Semantic layer | One official definition per KPI (net sales, AOV, CAC, repeat rate…) | `transform/models/semantic/` |
| Trust layer | Quality checks, weighted into a 0–100 Trust Score per KPI | `transform/models/trust/`, `transform/seeds/` |
| Real data | Same layers rebuilt for Olist, with 11 real-data quality checks | `transform/models/olist/` |
| Analysis | Alerts, root cause, Finance vs Marketing, business findings | `scripts/`, `docs/` |
| AI benchmark | Raw SQL vs clean SQL vs semantic layer | `benchmark/` |

**Trust Score.** Each quality check (e.g. "customers with no acquisition channel")
lowers the score of the KPIs it affects, by its failure rate times a weight.
Weights are judgment calls and are written down in `transform/seeds/kpi_trust_rules.csv`.
A finding built on a low-trust KPI is presented as a direction to test, not a fact
(see `docs/business_analysis.md`).

**Testing.** 105 dbt tests (uniqueness, relationships, accepted values, and custom
tests such as "the waterfall adds up to the cent") run on every push through
GitHub Actions, which rebuilds the whole warehouse from scratch.

## Tech stack

DuckDB · dbt (dbt-duckdb) · MetricFlow · Python (pandas) · SQL · Tableau · GitHub Actions · Gemini API (benchmark)

---

## Run it yourself

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

python scripts/generate_data.py          # create BrightCart data
mkdir -p warehouse && python scripts/load_raw.py

cd transform
dbt build --exclude path:models/olist olist_kpi_trust_rules assert_olist_revenue_waterfall_adds_up
mf query --metrics net_sales --group-by metric_time__month   # ask the semantic layer
cd ..

python scripts/anomaly_alerts.py         # alerts
python scripts/root_cause.py             # verdicts
python scripts/revenue_definitions.py    # Finance vs Marketing bridge
python benchmark/ask.py                  # ask your own questions (needs GEMINI_API_KEY in .env)
```

### With the real data (Olist)

1. Download the [Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) from Kaggle
2. Put the 9 CSV files in `data/olist/`
3. Run:

```bash
python scripts/load_olist.py
cd transform && dbt build --select path:models/olist olist_kpi_trust_rules && cd ..
python scripts/anomaly_alerts.py --dataset olist
python scripts/root_cause.py --dataset olist
python scripts/revenue_definitions.py --dataset olist
```

Dashboards: `python scripts/export_for_tableau.py` and `python scripts/export_monitoring.py --dataset brightcart` / `--dataset olist`,
then open `tableau/brightcart.twb`.

---

## Honest limitations

- **BrightCart is synthetic.** Its patterns were planted, so finding them proves the methods work, not that they are new insights. That is why the project also runs on Olist.
- **Olist has no product cost, marketing spend, refunds or tax**, so gross margin and CAC can't be computed for it. The dashboards show those as "not tracked" rather than guessing.
- **Olist amounts are in Brazilian reais (R$).** The dashboards display a $ sign for both datasets.
- **The AI benchmark is small** (one model, 30 questions) and illustrative.
- **Trust Score weights are judgment calls**, documented so they can be challenged.

## Data and license

Olist data: [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/), by Olist, used here for non-commercial portfolio purposes.
The CSVs are not stored in this repository. Download them from Kaggle (link above).

---

Built by **Hari Priya Lakshmi Akula**.
