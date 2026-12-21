-- int_order_payments: one row per order, summing up all its payment rows.
--
-- Turns the messy payment log (MESS #13 failed attempts, #14 split payments,
-- #15 refunds as separate rows) into simple per-order numbers.

with payments as (

    select * from {{ ref('stg_payments') }}

)

select
    order_id,

    sum(case when payment_status = 'succeeded' then amount else 0 end)  as amount_paid,
    sum(case when payment_status = 'refunded'  then amount else 0 end)  as amount_refunded,
    sum(net_amount)                                                     as net_amount_paid,

    count(*)                                                            as payment_rows,
    count(*) filter (where payment_status = 'failed')                  as failed_attempts,
    count(*) filter (where payment_status = 'succeeded') > 1           as is_split_payment,

    min(paid_at_eastern) filter (where payment_status = 'succeeded')   as first_paid_at,
    max(paid_at_eastern) filter (where payment_status = 'refunded')    as refunded_at

from payments
group by order_id
