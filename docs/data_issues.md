# Known data issues in the raw BrightCart data

The generator (`scripts/generate_data.py`) plants these problems on purpose so
that the warehouse has to find and fix them. Each one is marked `MESS #n` in the code.

| # | Table | Issue | Business impact if not fixed |
|---|---|---|---|
| 1 | customers | Country written 4 ways (US, USA, United States, us) | Sales by country split into 4 groups |
| 2 | customers | 10% of signup dates in MM/DD/YYYY instead of YYYY-MM-DD | Dates fail to load or are read wrong |
| 3 | customers | 5% phone and 8% acquisition channel missing | Incomplete marketing attribution |
| 4 | customers | 3% duplicate accounts, email differs in case or spaces | Customer count overstated, CAC understated |
| 5 | products | Category typed differently (home and kitchen, BEAUTY, "electronics ") | Category sales split |
| 6 | products | 4% of products have no unit cost | Profit margin can't be computed for them |
| 7 | orders | 2% of orders reference customers that don't exist | Revenue with no customer attached |
| 8 | order_items | 0.5% of items reference deleted products | Revenue with no category attached |
| 9 | orders | Status spelled 8 ways (Completed, COMPLETE, Canceled...) | Completed and cancelled orders miscounted |
| 10 | orders | One-week incident (Sep 8–14, 2026): marketplace amounts sent in cents, while currency still says USD | Revenue spikes about 10x that week and looks like growth |
| 11 | orders | 1% of orders loaded twice | Revenue double counted |
| 12 | payments | Timestamps in UTC; order timestamps in US Eastern | Daily revenue differs between systems near midnight |
| 13 | payments | 3% failed attempts before the real payment | Payments overstated if failures are counted |
| 14 | payments | 5% split between gift card and another method | Payment count is not order count |
| 15 | payments | Refunds stored as positive amounts | Refunds added to revenue instead of subtracted |
| 16 | marketing_spend | TikTok missing 2025-08-10 to 2025-08-19 | Spend and CAC understated for August |
| 17 | marketing_spend | Meta rows for March 2026 duplicated | Spend overstated, ROAS understated |
| 18 | support_tickets | Linked by email, not customer ID; 20% different case | Tickets fail to join to customers |
| 19 | support_tickets | 1% resolved before created (clock bug) | Negative resolution times |

Also realistic but not errors: 10% of tickets have no order number, 6% are
still open, and only about 40% have a satisfaction score.
