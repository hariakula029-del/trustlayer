-- fct_order_items: one row per product line in an order.
--
-- Grain: one product in one order. Used for category sales and profit margin.

with items as (

    select * from {{ ref('stg_order_items') }}

),

products as (

    select * from {{ ref('dim_products') }}

),

orders as (

    select order_id, customer_id, order_date, order_status
    from {{ ref('fct_orders') }}

)

select
    i.order_item_id,
    i.order_id,
    o.customer_id,
    o.order_date,
    coalesce(p.product_id, 'UNKNOWN')                   as product_id,
    o.order_status,

    i.quantity,
    i.unit_price,
    i.line_amount,
    i.quantity * p.unit_cost                            as line_cost,      -- null if cost unknown
    i.line_amount - i.quantity * p.unit_cost            as line_gross_profit

from items as i
inner join orders as o
    on i.order_id = o.order_id
left join products as p
    on i.product_id = p.product_id
