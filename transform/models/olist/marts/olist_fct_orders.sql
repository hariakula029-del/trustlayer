-- One row per Olist order, with money, delivery, review and trust flags.
--
-- Two "revenue" definitions, like BrightCart:
--   net_sales       Finance:   item prices of DELIVERED orders (no shipping)
--   gross_bookings  Marketing: item prices + shipping of EVERY order placed

with orders as (

    select * from {{ ref('stg_olist__orders') }}

),

customers as (

    select * from {{ ref('stg_olist__customers') }}

),

items as (

    select
        order_id,
        count(*)        as item_count,
        sum(price)      as items_value,
        sum(freight)    as freight
    from {{ ref('stg_olist__order_items') }}
    group by order_id

),

payments as (

    select
        order_id,
        sum(payment_value)                       as payment_value,
        count(*)                                 as payment_count,
        arg_max(payment_type, payment_value)     as main_payment_type
    from {{ ref('stg_olist__order_payments') }}
    group by order_id

),

reviews as (

    -- some orders have several reviews: keep the latest answered one
    select
        order_id,
        arg_max(review_score, review_answered_at)  as review_score,
        count(*)                                   as review_count
    from {{ ref('stg_olist__order_reviews') }}
    group by order_id

),

joined as (

    select
        o.order_id,
        c.person_id,
        c.state                                             as customer_state,
        o.order_status,
        o.status_group,
        o.order_date,
        o.purchased_at,
        o.approved_at,
        o.shipped_at,
        o.delivered_at,
        o.estimated_delivery_at,
        o.is_delivered,
        o.is_delivered_late,
        o.is_shipped_before_approval,
        o.is_delivered_before_approval,
        coalesce(i.item_count, 0)                           as item_count,
        coalesce(i.items_value, 0)                          as items_value,
        coalesce(i.freight, 0)                              as freight,
        coalesce(p.payment_value, 0)                        as payment_value,
        coalesce(p.payment_count, 0)                        as payment_count,
        p.main_payment_type,
        r.review_score,
        coalesce(r.review_count, 0)                         as review_count
    from orders as o
    left join customers as c on o.customer_id = c.customer_id
    left join items     as i on o.order_id = i.order_id
    left join payments  as p on o.order_id = p.order_id
    left join reviews   as r on o.order_id = r.order_id

)

select
    *,
    case when status_group = 'completed' then items_value else 0 end   as net_sales,
    items_value + freight                                              as gross_bookings,
    row_number() over (partition by person_id order by purchased_at, order_id)
                                                                       as customer_order_number,
    row_number() over (partition by person_id order by purchased_at, order_id) = 1
                                                                       as is_first_order,
    item_count = 0                                                     as has_no_items,
    -- what the customer paid vs what the items and shipping cost (1 real tolerance)
    item_count > 0 and abs(payment_value - (items_value + freight)) > 1
                                                                       as is_payment_mismatch
from joined
