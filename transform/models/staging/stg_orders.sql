-- stg_orders: one clean row per order.
--
-- What this fixes:
--   MESS #11  orders loaded twice   -> keep one row per order_id
--   MESS #9   8 status spellings     -> 4 standard values
--   (types)   everything is text     -> real dates, timestamps and numbers
--
-- What it does NOT fix (on purpose):
--   MESS #10  the cents incident     -> needs order_items to detect; fixed in intermediate
--   MESS #7   unknown customers      -> needs customers to detect; flagged in marts
-- Staging works on ONE source table at a time and never joins.

with source as (

    select * from {{ source('raw', 'orders') }}

),

deduplicated as (

    -- Number each copy of an order; the duplicates get row_num 2, 3, ...
    select
        *,
        row_number() over (partition by order_id order by _loaded_at) as row_num
    from source

),

cleaned as (

    select
        -- IDs
        trim(order_id)                                     as order_id,
        trim(customer_id)                                  as customer_id,

        -- When
        cast(order_ts as timestamp)                        as ordered_at,
        cast(order_ts as date)                             as order_date,

        -- Status: lowercase, then map the odd spellings to one standard value
        case lower(trim(status))
            when 'complete'  then 'completed'
            when 'canceled'  then 'cancelled'
            else lower(trim(status))
        end                                                as order_status,

        lower(trim(channel))                               as sales_channel,
        upper(trim(currency))                              as currency,

        -- Money, as exact decimals (never use floating point for money)
        cast(subtotal as decimal(12, 2))                   as subtotal,
        cast(discount as decimal(12, 2))                   as discount,
        cast(shipping as decimal(12, 2))                   as shipping,
        cast(tax      as decimal(12, 2))                   as tax,
        cast(total    as decimal(12, 2))                   as order_total,

        -- Delivery
        cast(promised_delivery_date as date)               as promised_delivery_date,
        cast(delivered_at as timestamp)                    as delivered_at,
        cast(delivered_at as date) > cast(promised_delivery_date as date)
                                                           as is_delivered_late,

        -- Lineage: where and when this row was loaded
        _source_file,
        _loaded_at

    from deduplicated
    where row_num = 1

)

select * from cleaned
