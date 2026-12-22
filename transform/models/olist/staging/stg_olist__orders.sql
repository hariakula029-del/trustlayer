-- One row per order: typed timestamps, a simple status group, and flags for
-- timestamps that are in an impossible order (real problems in the source).

with source as (

    select * from {{ source('olist_raw', 'orders') }}

),

typed as (

    select
        order_id,
        customer_id,
        order_status,
        cast(order_purchase_timestamp as timestamp)       as purchased_at,
        cast(order_approved_at as timestamp)              as approved_at,
        cast(order_delivered_carrier_date as timestamp)   as shipped_at,
        cast(order_delivered_customer_date as timestamp)  as delivered_at,
        cast(order_estimated_delivery_date as timestamp)  as estimated_delivery_at
    from source

)

select
    *,
    cast(purchased_at as date)                            as order_date,
    -- Olist's 8 statuses, grouped like BrightCart's
    case
        when order_status = 'delivered' then 'completed'
        when order_status in ('canceled', 'unavailable') then 'cancelled'
        else 'in_progress'      -- created, approved, invoiced, processing, shipped
    end                                                   as status_group,
    delivered_at is not null                              as is_delivered,
    cast(delivered_at as date) > cast(estimated_delivery_at as date)
                                                          as is_delivered_late,
    -- impossible orderings: the source system recorded these, we can only flag them
    shipped_at < approved_at                              as is_shipped_before_approval,
    delivered_at < approved_at                            as is_delivered_before_approval
from typed
