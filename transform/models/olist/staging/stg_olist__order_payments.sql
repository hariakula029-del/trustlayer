-- One row per payment. Customers can split one order into several payments
-- (for example a voucher plus a credit card).
select
    order_id,
    cast(payment_sequential as integer)         as payment_number,
    payment_type,
    cast(payment_installments as integer)       as installments,
    cast(payment_value as decimal(12, 2))       as payment_value
from {{ source('olist_raw', 'order_payments') }}
