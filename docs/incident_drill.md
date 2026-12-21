# Data incident drill

**Goal:** prove that bad source data is caught by tests **before** it reaches
a dashboard, a manager or an AI analyst.

**How:** `scripts/incident_drill.py` breaks the raw data on purpose, then
`dbt build` runs the full pipeline with its 100+ tests.

## Drill 1: schema drift ("Shipped")

| | |
|---|---|
| **What broke** | The order system started sending a new status, `Shipped`, for 67 orders from Nov 28, 2026 |
| **Real-world cause** | An engineering team adds a status without telling the data team |
| **Caught by** | `accepted_values` test on `stg_orders.order_status` (**FAIL**) |
| **What dbt did** | Stopped: skipped `int_orders`, `fct_orders`, the waterfall and everything downstream |
| **Impact on dashboards** | **None.** The mart tables kept the last good data (46,790 orders through Nov 30) |
| **Without the test** | 67 completed orders would silently vanish from net sales, because the KPI only counts `completed` |
| **Fix** | Agree with the order team on what `Shipped` means, map it in `stg_orders`, rebuild |

## Drill 2: payment processor outage

| | |
|---|---|
| **What broke** | The payment export lost 551 payment rows from Nov 27, 2026 onward |
| **Real-world cause** | An API outage or a failed export job at the payment processor |
| **Caught by** | Reconciliation test `assert_completed_orders_match_payments` (**FAIL**, 110 orders) |
| **What dbt did** | Stopped before `fct_orders`, `dim_customers` and all revenue tables |
| **Impact on dashboards** | **None.** Revenue stayed at the last reconciled value |
| **Without the test** | 110 orders would show as "completed but never paid," and paid revenue would look $10K+ short |
| **Fix** | Re-request the missing export from the processor, reload, rebuild |

## What this proves

1. **Tests act as a circuit breaker.** When a test fails, dbt does not build
   the tables that depend on it, so wrong numbers never replace right ones.
2. **Reconciliation catches what column tests can't.** Every column in Drill 2
   was valid; only comparing two independent systems revealed the gap.
3. **The cents incident (Sep 2026) was handled automatically.** It was detected
   by comparing orders with their items, corrected, and reported by Trust Score check C02.

## Next improvement

The dashboards keep showing the last good data, but nobody is told that the data
is stale. A production setup would add a freshness check and alert the
team (Slack or email) when a build fails.
