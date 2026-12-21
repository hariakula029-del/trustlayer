-- fct_support_tickets: one row per support ticket, linked to a customer.
--
-- Grain: one ticket. The help desk only stores an email (MESS #18), so we
-- find the customer two ways: through the ticket's order (most reliable),
-- or else through the email.

with tickets as (

    select * from {{ ref('stg_support_tickets') }}

),

orders as (

    select order_id, customer_id from {{ ref('fct_orders') }}

),

customers as (

    select customer_id, email from {{ ref('dim_customers') }}
    where customer_id <> 'UNKNOWN'

)

select
    t.ticket_id,
    t.order_id,
    coalesce(o.customer_id, c.customer_id, 'UNKNOWN')   as customer_id,
    case
        when o.customer_id is not null then 'order'
        when c.customer_id is not null then 'email'
        else 'not_matched'
    end                                                 as customer_match_method,
    cast(t.created_at as date)                          as created_date,
    t.created_at,
    t.resolved_at,
    t.reason,
    t.priority,
    t.satisfaction_score,
    t.is_resolved,
    t.resolution_hours,
    t.has_invalid_resolution_time

from tickets as t
left join orders as o
    on t.order_id = o.order_id
left join customers as c
    on t.customer_email = c.email
