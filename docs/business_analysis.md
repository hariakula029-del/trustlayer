# BrightCart business analysis: four findings, four decisions

**Data:** orders from January 2025 to November 2026, from the trusted warehouse.
Customer comparisons include only customers whose first order was before
June 1, 2026, so everyone had at least 6 months to come back.
Queries: `notebooks/02_business_analysis.sql`. Definitions: `docs/kpi_dictionary.md`.

**Every finding carries the Trust Score of the KPI it relies on.** A finding
built on a Low-trust number is a direction to test, not a fact to act on blindly.

## Summary

| # | Finding | Estimated value | Recommendation | Trust |
|---|---|---|---|---|
| 1 | TikTok customers are disloyal, yet TikTok is the 2nd most profitable paid channel | Avoids cutting a channel that returns $3.24 profit per $1 | **Keep TikTok. Fix its retention with email** | Low (CAC 82.3) |
| 2 | A late first delivery cuts repeat purchases from 62% to 36% | $138K net sales lost (about $70K profit) | **Fix holiday and marketplace delivery first** | High (100) |
| 3 | 20% welcome discounts attract one-time buyers; 10–15% don't | $211K net sales gap (about $107K profit) | **Cap first-order discounts at 15%** | High (99.8) |
| 4 | Clothing has the lowest margin and 2.4× the refund rate | $72K sales recoverable, plus margin upside | **Add size guidance; review clothing pricing** | Medium (88.5) |

---

## 1. TikTok: cheap, disloyal, and still worth keeping

| Channel | Cost to win a customer (CAC) | Repeat rate | Lifetime net sales | Profit per $1 of ad spend |
|---|---|---|---|---|
| Email | $9.01 | 65.9% | $266 | **$14.93** |
| **TikTok** | **$23.03** | **38.0%** | **$148** | **$3.24** |
| Meta | $49.97 | 56.6% | $215 | $2.17 |
| Google | $59.19 | 60.8% | $232 | $1.98 |

*Profit per $1 = lifetime net sales × 50.5% gross margin ÷ CAC.*

**What the data says:** TikTok customers are the least loyal by far: only 38% order
again, against 57–66% for every other channel. Looking at loyalty alone, the obvious
move would be to cut TikTok. **That would be a mistake.** TikTok customers are so
cheap to win that each ad dollar still returns $3.24 in profit, more than Meta or Google.

**Recommendation:** keep the TikTok budget and attack the real problem, retention.
Email is the most efficient channel BrightCart has, so a welcome email series for
TikTok customers is the natural first test. Every point of repeat rate gained
raises the return on money BrightCart is already spending.

**Trust caveat (Low):** CAC has a Low Trust Score (82.3). 8% of customers have no recorded
channel, so every channel's CAC is slightly overstated, and TikTok's feed was missing
10 days in August 2025. The ranking is clear enough to act on, but the exact ratios
should be re-checked once channel tracking is fixed.

## 2. A late first delivery loses the customer

| First delivery | Customers | Ordered again | Lifetime net sales |
|---|---|---|---|
| On time | 11,819 | **61.9%** | $244 |
| Late | 1,937 | **36.0%** | $173 |

**Where lateness happens:**

| Channel | Normal season | Holiday season |
|---|---|---|
| Marketplace | 19.3% late | **31.0% late** |
| Web | 11.0% | 24.3% |
| Mobile app | 10.9% | 23.8% |

**What it costs:** customers whose first order arrived late are worth $71 less each.
Across 1,937 customers, that is about **$138K in net sales (about $70K in profit)**.

**Recommendation:** delivery is a retention problem, not just an operations one.
Fix the two worst spots first: the marketplace partner (late 1 in 5 times, even
outside the holidays) and holiday capacity. For first orders that do arrive late,
test a proactive apology with a small credit, which costs less than losing the customer.

**Trust (High):** late delivery rate 100. No known data issues.

## 3. The 20% welcome discount buys one-time shoppers

| First-order discount | Customers | Ordered again | Lifetime net sales |
|---|---|---|---|
| None | 7,622 | 61.9% | $252 |
| 10% | 2,350 | 61.0% | $241 |
| 15% | 1,798 | 61.2% | $232 |
| **20%** | 2,804 | **46.4%** | **$156** |

**What the data says:** discounts up to 15% have no effect on loyalty. At 20%
there's a cliff: the repeat rate falls 15 points. Deep discounts attract deal
hunters who don't come back.

**What it costs:** compared with 15%-discount customers, the 2,804 customers who got
20% off are worth $75 less each, about **$211K in net sales (about $107K in profit)**.

**Recommendation:** cap welcome discounts at 15%. The data shows 15% keeps
the conversion benefit without the loyalty cost.

**Trust (High):** net sales 99.8, repeat purchase rate 95.0.

## 4. Clothing quietly earns the least

| Category | Completed sales | Gross margin | Refund rate |
|---|---|---|---|
| **Clothing** | $496K | **36.5%** | **19.6%** |
| Other categories (average) | | 52.6% | 8.1% |

**What the data says:** clothing earns 16 points less margin than everything else,
and customers send it back 2.4 times as often, commonly a sizing problem in fashion
e-commerce. It's the only category where both numbers are bad.

**What it costs:** if clothing refunds matched other categories, about **$72K** in
refunded sales would have been kept. Raising clothing's margin from 36.5% to 45% (through
pricing or supplier terms) would add about **$42K** in profit on today's sales.

**Recommendation:** add size guides and fit reviews to clothing pages to cut refunds,
and review clothing prices and supplier costs. Until then, a clothing sale is worth
noticeably less profit than the same sale in any other category.

**Trust (Medium):** gross margin 88.5. 5% of sales have no product cost in the catalog,
so margins are calculated on the 95% that do.

---

## Also worth knowing

- **Holiday paradox:** November has the highest net sales and the lowest average
  order value ($102 vs about $110), because holiday discounts drive more, smaller orders.
- **Customer satisfaction is low (2.99 / 5), but treat it with care:** only 40% of
  customers answer the survey (Trust Low, 82.1). Late-delivery tickets score lowest.

## How confident are these numbers?

Every figure comes from the trusted warehouse: duplicates removed, the September 2026
cents incident corrected, and revenue reconciled order by order against the payment
processor. The data is synthetic (see `docs/business_patterns.md`), which made it
possible to confirm that the pipeline recovers the true behavior built into it.
