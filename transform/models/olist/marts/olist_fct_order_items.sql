-- One row per item sold, with its category and seller.
with items as (

    select * from {{ ref('stg_olist__order_items') }}

),

orders as (

    select order_id, person_id, order_date, status_group, is_delivered_late
    from {{ ref('olist_fct_orders') }}

)

select
    i.order_item_key,
    i.order_id,
    i.item_number,
    o.person_id,
    o.order_date,
    o.status_group,
    o.is_delivered_late,
    i.product_id,
    coalesce(p.category, 'unknown')            as category,
    coalesce(p.is_missing_category, true)      as is_missing_category,
    i.seller_id,
    s.state                                    as seller_state,
    i.price,
    i.freight
from items as i
left join orders                        as o on i.order_id = o.order_id
left join {{ ref('stg_olist__products') }} as p on i.product_id = p.product_id
left join {{ ref('stg_olist__sellers') }}  as s on i.seller_id = s.seller_id
