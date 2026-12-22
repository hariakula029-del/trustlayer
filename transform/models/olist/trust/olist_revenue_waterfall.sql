-- olist_revenue_waterfall: from the "naive" revenue to trusted net sales, on REAL data.
--
-- A careless analyst adds up every payment in Olist's payments table.
-- Each step removes ONE reason and shows how many reais it was worth.
-- The steps add up exactly (tested in assert_olist_revenue_waterfall_adds_up).

with orders as (

    select * from {{ ref('olist_fct_orders') }}

),

amounts as (

    select
        (select sum(cast(payment_value as decimal(14, 2)))
         from {{ source('olist_raw', 'order_payments') }})                            as naive_revenue,
        sum(payment_value) filter (where has_no_items)                                 as no_items,
        sum(payment_value - gross_bookings) filter (where not has_no_items)            as payment_difference,
        sum(gross_bookings)                                                            as gross_bookings,
        sum(gross_bookings) filter (where status_group = 'cancelled')                  as cancelled,
        sum(gross_bookings) filter (where status_group = 'in_progress')                as in_progress,
        sum(freight)        filter (where status_group = 'completed')                  as freight,
        sum(net_sales)                                                                 as net_sales
    from orders

),

steps as (

    select 1 as step_number, 'Naive revenue' as step_name, 'total' as step_type,
           naive_revenue as amount,
           'Every payment in the raw payments table added up' as explanation
    from amounts

    union all select 2, 'Payments for orders with no items', 'decrease', -no_items,
           'Money received for orders that have no products recorded (real data gap)' from amounts

    union all select 3, 'Payment vs price difference', 'decrease', -payment_difference,
           'Paid amount differs from item prices + shipping (installment interest, vouchers)' from amounts

    union all select 4, 'Gross bookings (Marketing)', 'subtotal', gross_bookings,
           'Item prices + shipping of every order placed' from amounts

    union all select 5, 'Cancelled or unavailable orders', 'decrease', -cancelled,
           'Orders that never shipped' from amounts

    union all select 6, 'Orders not delivered yet', 'decrease', -in_progress,
           'Created, approved, invoiced, processing or shipped - not settled' from amounts

    union all select 7, 'Shipping (freight)', 'decrease', -freight,
           'Passed through to the delivery company' from amounts

    union all select 8, 'Net sales', 'total', net_sales,
           'Official KPI: item prices of delivered orders' from amounts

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
