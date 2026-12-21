-- fct_orders: one row per order. The main fact table.
--
-- Grain: one order. Amounts are trusted (cents incident corrected, verified
-- against payments). Orders from customers missing in the CRM point to the
-- 'UNKNOWN' customer instead of being dropped.

with orders as (

    select * from {{ ref('int_orders') }}

),

sequenced as (

    select
        *,
        -- 1st, 2nd, 3rd... order of this customer (unknown customers have no sequence)
        case when not is_unknown_customer then
            row_number() over (partition by customer_id order by ordered_at, order_id)
        end as customer_order_number
    from orders

)

select
    -- Keys
    order_id,
    coalesce(customer_id, 'UNKNOWN')                    as customer_id,
    order_date,

    -- Descriptive
    ordered_at,
    order_status,
    sales_channel,
    customer_order_number,
    customer_order_number = 1                           as is_first_order,

    -- Money (dollars)
    subtotal,
    discount,
    case when subtotal > 0 then round(discount / subtotal, 2) end
                                                        as discount_rate,
    shipping,
    tax,
    order_total,
    amount_paid,
    amount_refunded,
    net_amount_paid,

    -- Net sales: what BrightCart keeps from the products sold.
    -- Only completed orders count; excludes tax and shipping.
    case when order_status = 'completed' then subtotal - discount else 0 end
                                                        as net_sales,

    -- Size
    units,
    line_count,

    -- Delivery
    promised_delivery_date,
    delivered_at,
    is_delivered_late,

    -- Data quality flags (feed the Trust Score)
    is_unknown_customer,
    is_amount_in_cents,
    failed_payment_attempts,
    is_split_payment

from sequenced
