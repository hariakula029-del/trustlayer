-- olist_dq_checks: data quality checks on the REAL Olist data.
--
-- Nobody planted these problems: they are in the data Olist published.
-- Same columns as dq_checks (BrightCart), so both can be shown side by side.

with orders as (

    select * from {{ ref('olist_fct_orders') }}

),

items as (

    select * from {{ ref('olist_fct_order_items') }}

),

day_range as (

    select min(order_date) as first_day, max(order_date) as last_day,
           count(distinct order_date) as days_with_orders
    from orders

),

checks as (

    select
        'O01' as check_id,
        'Orders with no items' as check_name,
        'completeness' as quality_dimension,
        'Orders that have no item rows, so their value is unknown' as description,
        count(*) as rows_checked,
        count(*) filter (where has_no_items) as rows_failed
    from orders

    union all
    select
        'O02', 'Payment does not match items + shipping', 'accuracy',
        'Orders where what the customer paid differs from item prices plus shipping by more than 1 BRL',
        count(*) filter (where item_count > 0),
        count(*) filter (where is_payment_mismatch)
    from orders

    union all
    select
        'O03', 'Shipped before payment approval', 'validity',
        'Orders handed to the carrier before the payment was approved (impossible order of events)',
        count(*) filter (where shipped_at is not null and approved_at is not null),
        count(*) filter (where is_shipped_before_approval)
    from orders

    union all
    select
        'O04', 'Delivered before payment approval', 'validity',
        'Orders delivered to the customer before the payment was approved',
        count(*) filter (where delivered_at is not null and approved_at is not null),
        count(*) filter (where is_delivered_before_approval)
    from orders

    union all
    select
        'O05', 'Delivered orders without delivery date', 'completeness',
        'Orders marked delivered that have no delivery date, so lateness cannot be measured',
        count(*) filter (where order_status = 'delivered'),
        count(*) filter (where order_status = 'delivered' and delivered_at is null)
    from orders

    union all
    select
        'O06', 'Cancelled orders with a delivery date', 'validity',
        'Orders marked cancelled that were nevertheless delivered',
        count(*) filter (where status_group = 'cancelled'),
        count(*) filter (where status_group = 'cancelled' and delivered_at is not null)
    from orders

    union all
    select
        'O07', 'Sales with unknown category', 'completeness',
        'Share of delivered sales (in BRL) for products with no category',
        sum(price) filter (where status_group = 'completed'),
        sum(price) filter (where status_group = 'completed' and is_missing_category)
    from items

    union all
    select
        'O08', 'Orders with more than one review', 'uniqueness',
        'Orders reviewed more than once; the latest review is used',
        count(*) filter (where review_count > 0),
        count(*) filter (where review_count > 1)
    from orders

    union all
    select
        'O09', 'Customer IDs that are the same person', 'uniqueness',
        'Olist gives a new customer_id for every order; these IDs belong to a person already counted',
        count(*),
        count(*) - count(distinct person_id)
    from orders

    union all
    select
        'O10', 'Days with no orders', 'completeness',
        'Calendar days between the first and last order with no orders at all (a gap in the feed)',
        date_diff('day', r.first_day, r.last_day) + 1,
        date_diff('day', r.first_day, r.last_day) + 1 - r.days_with_orders
    from day_range as r

    union all
    select
        'O11', 'Orders not settled yet', 'timeliness',
        'Orders still in progress (created, approved, invoiced, processing, shipped)',
        count(*),
        count(*) filter (where status_group = 'in_progress')
    from orders

)

select
    check_id,
    check_name,
    quality_dimension,
    description,
    cast(rows_checked as double)                                    as rows_checked,
    cast(coalesce(rows_failed, 0) as double)                        as rows_failed,
    round(100.0 * coalesce(rows_failed, 0) / nullif(rows_checked, 0), 2)
                                                                    as failure_pct,
    case when coalesce(rows_failed, 0) = 0 then 'pass' else 'issue' end
                                                                    as status,
    current_timestamp                                               as checked_at
from checks
