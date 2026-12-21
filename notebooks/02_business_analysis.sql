-- ============================================================
-- 02_business_analysis.sql - BrightCart's four business questions
-- Run inside the DuckDB shell:  .read notebooks/02_business_analysis.sql
--
-- Customers are only compared if their first order was at least
-- 6 months before the data ends (before 2026-06-01), so everyone has had
-- time to come back. This is called a fair "observation window".
-- ============================================================

-- Q1. Which acquisition channel gives the best return on ad spend?
--     LTV is net sales per customer. Profit LTV applies the 50.5% gross margin.
WITH cac AS (
    SELECT channel,
           sum(spend) / nullif(sum(new_customers), 0) AS cac
    FROM marts.fct_acquisition_daily
    GROUP BY channel
),
ltv AS (
    SELECT acquisition_channel AS channel,
           count(*)                                    AS customers,
           avg(is_repeat_customer::int)                AS repeat_rate,
           avg(lifetime_net_sales)                     AS ltv
    FROM marts.dim_customers
    WHERE first_order_date < '2026-06-01'
    GROUP BY 1
)
SELECT l.channel,
       l.customers,
       round(100 * l.repeat_rate, 1)                   AS repeat_pct,
       round(c.cac, 2)                                 AS cac,
       round(l.ltv, 2)                                 AS ltv,
       round(l.ltv * 0.505, 2)                         AS profit_ltv,
       round(l.ltv * 0.505 / nullif(c.cac, 0), 2)      AS profit_ltv_to_cac
FROM ltv l LEFT JOIN cac c USING (channel)
ORDER BY profit_ltv_to_cac DESC NULLS LAST;

-- Q2. Does a late FIRST delivery stop customers from coming back?
SELECT first_order_was_late,
       count(*)                                        AS customers,
       round(100 * avg(is_repeat_customer::int), 1)    AS repeat_pct,
       round(avg(lifetime_net_sales), 2)               AS avg_ltv
FROM marts.dim_customers
WHERE first_order_date < '2026-06-01' AND first_order_was_late IS NOT NULL
GROUP BY 1;

-- Q2b. Where do late deliveries happen?
SELECT sales_channel,
       d.is_holiday_season,
       count(*) FILTER (WHERE delivered_at IS NOT NULL)                 AS delivered,
       round(100 * avg(is_delivered_late::int), 1)                      AS late_pct
FROM marts.fct_orders o JOIN marts.dim_date d ON o.order_date = d.date_day
WHERE delivered_at IS NOT NULL
GROUP BY 1, 2
ORDER BY late_pct DESC;

-- Q3. Do big first-order discounts create loyal customers?
SELECT first_order_discount_rate,
       count(*)                                        AS customers,
       round(100 * avg(is_repeat_customer::int), 1)    AS repeat_pct,
       round(avg(lifetime_net_sales), 2)               AS avg_ltv
FROM marts.dim_customers
WHERE first_order_date < '2026-06-01'
GROUP BY 1
ORDER BY 1;

-- Q4. Which product categories make (and lose) money?
SELECT p.category,
       round(sum(i.line_amount) FILTER (WHERE i.order_status = 'completed'), 0)             AS completed_sales,
       round(100 * sum(i.line_gross_profit) FILTER (WHERE i.order_status = 'completed')
             / sum(i.line_amount) FILTER (WHERE i.order_status = 'completed'
                                          AND i.line_cost IS NOT NULL), 1)                    AS margin_pct,
       round(100 * avg((i.order_status = 'refunded')::int)
             FILTER (WHERE i.order_status IN ('completed', 'refunded')), 1)                   AS refund_pct,
       round(sum(i.line_amount) FILTER (WHERE i.order_status = 'refunded'), 0)              AS refunded_sales
FROM marts.fct_order_items i JOIN marts.dim_products p USING (product_id)
WHERE p.category <> 'Unknown'
GROUP BY 1
ORDER BY margin_pct;
