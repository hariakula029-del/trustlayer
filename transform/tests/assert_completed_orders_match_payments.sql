-- Reconciliation test: for every COMPLETED order, the money the payment
-- processor received must equal the trusted order total.
--
-- Two different systems (the order system and the payment processor) must agree.
-- If this test returns rows, revenue in the warehouse can't be trusted.
-- A test passes when it returns ZERO rows.

select
    order_id,
    order_total,
    net_amount_paid,
    order_total - net_amount_paid as difference
from {{ ref('int_orders') }}
where order_status = 'completed'
  and abs(order_total - net_amount_paid) >= 0.01
