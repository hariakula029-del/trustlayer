-- One row per real PERSON (customer_unique_id), not per customer_id.
select
    person_id,
    arg_max(customer_state, purchased_at)                          as state,
    min(order_date)                                                as first_order_date,
    count(*)                                                       as total_orders,
    count(*) filter (where status_group = 'completed')             as completed_orders,
    count(*) filter (where status_group = 'completed') >= 2        as is_repeat_customer,
    sum(net_sales)                                                 as lifetime_net_sales
from {{ ref('olist_fct_orders') }}
group by person_id
