-- ============================================================
-- 01_first_look.sql - first SQL exploration of the raw data
-- Run inside the DuckDB shell:  .read notebooks/01_first_look.sql
-- ============================================================

-- Q1. How many rows does each table have?
SELECT 'customers' AS table_name, count(*) AS row_count FROM raw.customers
UNION ALL SELECT 'products',        count(*) FROM raw.products
UNION ALL SELECT 'orders',          count(*) FROM raw.orders
UNION ALL SELECT 'order_items',     count(*) FROM raw.order_items
UNION ALL SELECT 'payments',        count(*) FROM raw.payments
UNION ALL SELECT 'marketing_spend', count(*) FROM raw.marketing_spend
UNION ALL SELECT 'support_tickets', count(*) FROM raw.support_tickets;

-- Q2. How many different ways is order status written?  (MESS #9)
SELECT status, count(*) AS orders
FROM raw.orders
GROUP BY status
ORDER BY orders DESC;

-- Q3. Are any orders loaded twice?  (MESS #11)
--     Should be 0 if order_id is unique.
SELECT count(*) - count(DISTINCT order_id) AS duplicate_order_rows
FROM raw.orders;

-- Q4. The "naive" revenue: just add up every total.  (MESS #10, #11)
--     This is the WRONG answer a careless analyst would report.
SELECT round(sum(CAST(total AS DOUBLE)), 2) AS naive_revenue
FROM raw.orders;

-- Q5. Revenue by week around September 2026 - spot anything strange?  (MESS #10)
SELECT date_trunc('week', CAST(order_ts AS TIMESTAMP))::DATE AS week,
       count(*)                                              AS orders,
       round(sum(CAST(total AS DOUBLE)), 0)                  AS revenue_as_stored
FROM raw.orders
WHERE order_ts BETWEEN '2026-08-17' AND '2026-10-05'
GROUP BY week
ORDER BY week;
