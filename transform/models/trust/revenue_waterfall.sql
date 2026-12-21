-- revenue_waterfall: from the "naive" revenue to trusted net sales, step by step.
--
-- A careless analyst adds up every total in the raw orders table.
-- Each step below removes ONE problem and shows how many dollars it was worth.
-- The steps add up exactly, so every dollar of the difference is explained.

with raw_orders as (

    select sum(cast(total as decimal(14, 2))) as amount
    from {{ source('raw', 'orders') }}

),

orders as (

    select * from {{ ref('int_orders') }}

),

amounts as (

    select
        (select amount from raw_orders)                                         as naive_revenue,
        sum(order_total_as_sent)                                                as after_dedup,
        sum(order_total)                                                        as after_cents_fix,
        sum(order_total) filter (where order_status = 'cancelled')              as cancelled,
        sum(order_total) filter (where order_status = 'refunded')               as refunded,
        sum(order_total) filter (where order_status = 'pending')                as pending,
        sum(order_total) filter (where order_status = 'completed')              as completed_total,
        sum(tax)         filter (where order_status = 'completed')              as tax,
        sum(shipping)    filter (where order_status = 'completed')              as shipping,
        sum(subtotal - discount) filter (where order_status = 'completed')      as net_sales
    from orders

),

steps as (

    select 1 as step_number, 'Naive revenue' as step_name, 'total' as step_type,
           naive_revenue as amount,
           'Every total in the raw orders table added up' as explanation
    from amounts

    union all select 2, 'Duplicate orders', 'decrease', after_dedup - naive_revenue,
           'Orders the order system loaded twice (MESS #11)' from amounts

    union all select 3, 'Cents incident', 'decrease', after_cents_fix - after_dedup,
           'Marketplace amounts sent in cents, Sep 8-14 2026 (MESS #10)' from amounts

    union all select 4, 'Cancelled orders', 'decrease', -cancelled,
           'Orders cancelled before payment - never revenue' from amounts

    union all select 5, 'Refunded orders', 'decrease', -refunded,
           'Money returned to the customer' from amounts

    union all select 6, 'Pending orders', 'decrease', -pending,
           'Not paid yet - may still be cancelled' from amounts

    union all select 7, 'Completed order value', 'subtotal', completed_total,
           'What customers actually paid and kept' from amounts

    union all select 8, 'Sales tax', 'decrease', -tax,
           'Collected for the government, not BrightCart''s money' from amounts

    union all select 9, 'Shipping fees', 'decrease', -shipping,
           'Passed through to the delivery company' from amounts

    union all select 10, 'Net sales', 'total', net_sales,
           'Official KPI: products sold, after discounts, completed orders only' from amounts

)

select
    step_number,
    step_name,
    step_type,
    cast(amount as decimal(14, 2))                                  as amount,
    -- Running total after this step (totals and subtotals reset it)
    cast(case
        when step_type in ('total', 'subtotal') then amount
        else sum(case when step_number = 1 then amount when step_type = 'decrease' then amount else 0 end)
                 over (order by step_number)
    end as decimal(14, 2))                                          as running_total,
    explanation
from steps
order by step_number
