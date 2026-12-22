-- The real-data waterfall must add up exactly: naive revenue minus every
-- decrease must equal net sales. Returns a row (= fails) if a cent is unexplained.

with w as (select * from {{ ref('olist_revenue_waterfall') }})

select
    (select sum(amount) from w where step_number = 1 or step_type = 'decrease') as explained,
    (select amount from w where step_name = 'Net sales')                       as net_sales
where abs(
    (select sum(amount) from w where step_number = 1 or step_type = 'decrease')
  - (select amount from w where step_name = 'Net sales')
) >= 0.01
