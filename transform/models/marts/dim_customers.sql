-- dim_customers: one row per real person, plus one "Unknown customer" row.
--
-- Besides who they are, it carries facts about each customer's history
-- (first order, lifetime value, was the first delivery late?) - this is
-- what the retention analysis on Day 3 is built on.

with customers as (

    select * from {{ ref('int_customers_deduplicated') }}

),

orders as (

    select * from {{ ref('fct_orders') }}
    where not is_unknown_customer

),

first_orders as (

    select
        customer_id,
        order_date          as first_order_date,
        sales_channel       as first_order_channel,
        discount_rate       as first_order_discount_rate,
        is_delivered_late   as first_order_was_late,
        order_status        as first_order_status
    from orders
    where is_first_order

),

history as (

    select
        customer_id,
        count(*)                                            as total_orders,
        count(*) filter (where order_status = 'completed')  as completed_orders,
        sum(net_sales)                                      as lifetime_net_sales,
        max(order_date)                                     as last_order_date
    from orders
    group by customer_id

)

select
    c.customer_id,
    c.first_name,
    c.last_name,
    c.email,
    c.phone,
    c.city,
    c.state,
    c.country,
    c.signup_date,
    cast(date_trunc('month', c.signup_date) as date)    as signup_cohort_month,
    c.acquisition_channel,
    c.is_marketing_opt_in,
    c.account_count,
    c.has_duplicate_account,

    f.first_order_date,
    f.first_order_channel,
    f.first_order_discount_rate,
    f.first_order_was_late,
    f.first_order_status,

    coalesce(h.total_orders, 0)                         as total_orders,
    coalesce(h.completed_orders, 0)                     as completed_orders,
    coalesce(h.lifetime_net_sales, 0)                   as lifetime_net_sales,
    h.last_order_date,
    coalesce(h.total_orders, 0) > 1                     as is_repeat_customer

from customers as c
left join first_orders as f
    on c.customer_id = f.customer_id
left join history as h
    on c.customer_id = h.customer_id

union all

select
    'UNKNOWN', 'Unknown', 'customer', null, null, null, null, null,
    null, null, 'unknown', null, 0, false,
    null, null, null, null, null,
    0, 0, 0, null, false
