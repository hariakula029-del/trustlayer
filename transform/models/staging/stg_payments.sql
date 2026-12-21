-- stg_payments: one clean row per payment attempt or refund.
--
-- What this fixes:
--   MESS #12  timestamps in UTC        -> also give the US Eastern time, to match orders
--   MESS #15  refunds stored positive  -> net_amount: money IN is +, money OUT is -
--   MESS #13  failed attempts          -> net_amount is 0 for anything that didn't move money

with source as (

    select * from {{ source('raw', 'payments') }}

)

select
    trim(payment_id)                                    as payment_id,
    trim(order_id)                                      as order_id,

    cast(created_at_utc as timestamp)                   as paid_at_utc,
    -- The source uses a fixed 5-hour offset. With real data, use proper
    -- time zone conversion so daylight saving time is handled.
    cast(created_at_utc as timestamp) - interval 5 hour as paid_at_eastern,

    lower(trim(method))                                 as payment_method,
    lower(trim(status))                                 as payment_status,
    cast(amount as decimal(12, 2))                      as amount,

    case lower(trim(status))
        when 'succeeded' then  cast(amount as decimal(12, 2))
        when 'refunded'  then -cast(amount as decimal(12, 2))
        else 0
    end                                                 as net_amount,

    _source_file,
    _loaded_at

from source
