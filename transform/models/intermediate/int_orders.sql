-- int_orders: one row per order, with trusted amounts and links.
--
-- What this fixes:
--   MESS #10  the cents incident. We don't hard-code the dates. Instead we
--             compare each order's subtotal with the sum of its items:
--               subtotal = items            -> fine
--               subtotal = 100 x items      -> amounts were sent in cents; divide by 100
--               anything else               -> flagged as a mismatch
--   MESS #4   orders from a duplicate account are linked to the real person
--   MESS #7   orders from customers that don't exist are flagged, not dropped
--
-- It also adds each order's payment totals.

with orders as (

    select * from {{ ref('stg_orders') }}

),

item_totals as (

    select
        order_id,
        sum(line_amount) as items_subtotal,
        sum(quantity)    as units,
        count(*)         as line_count
    from {{ ref('stg_order_items') }}
    group by order_id

),

checked as (

    select
        o.*,
        i.items_subtotal,
        i.units,
        i.line_count,
        abs(o.subtotal - 100 * i.items_subtotal) < 1
            and o.subtotal > 0                          as is_amount_in_cents
    from orders as o
    left join item_totals as i
        on o.order_id = i.order_id

),

corrected as (

    select
        *,
        case when is_amount_in_cents then 100 else 1 end as divisor
    from checked

)

select
    c.order_id,
    c.customer_id                                       as account_id,
    m.person_id                                         as customer_id,
    m.person_id is null                                 as is_unknown_customer,

    c.ordered_at,
    c.order_date,
    c.order_status,
    c.sales_channel,

    -- Trusted amounts, always in dollars
    cast(c.subtotal    / c.divisor as decimal(12, 2))   as subtotal,
    cast(c.discount    / c.divisor as decimal(12, 2))   as discount,
    cast(c.shipping    / c.divisor as decimal(12, 2))   as shipping,
    cast(c.tax         / c.divisor as decimal(12, 2))   as tax,
    cast(c.order_total / c.divisor as decimal(12, 2))   as order_total,

    -- What the source originally sent, kept for auditing
    c.order_total                                       as order_total_as_sent,
    c.is_amount_in_cents,
    abs(c.subtotal / c.divisor - c.items_subtotal) >= 0.01
                                                        as has_amount_mismatch,

    c.items_subtotal,
    c.units,
    c.line_count,

    c.promised_delivery_date,
    c.delivered_at,
    c.is_delivered_late,

    coalesce(p.amount_paid, 0)                          as amount_paid,
    coalesce(p.amount_refunded, 0)                      as amount_refunded,
    coalesce(p.net_amount_paid, 0)                      as net_amount_paid,
    coalesce(p.failed_attempts, 0)                      as failed_payment_attempts,
    coalesce(p.is_split_payment, false)                 as is_split_payment,
    p.first_paid_at,
    p.refunded_at

from corrected as c
left join {{ ref('int_customer_id_map') }} as m
    on c.customer_id = m.customer_id
left join {{ ref('int_order_payments') }} as p
    on c.order_id = p.order_id
