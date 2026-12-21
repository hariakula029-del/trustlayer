-- dq_checks: one row per data quality check, measured on the latest build.
--
-- These checks look at problems that REMAIN after cleaning - things the
-- pipeline could only detect, not fix - plus fixes that were automatic and
-- deserve a second look. Each check reports how much of the data is affected.
--
-- kpi_trust_scores turns these into a 0-100 Trust Score per KPI.

with completed_orders as (

    select * from {{ ref('int_orders') }} where order_status = 'completed'

),

completed_items as (

    select * from {{ ref('fct_order_items') }} where order_status = 'completed'

),

spend_range as (

    select min(spend_date) as first_day, max(spend_date) as last_day
    from {{ ref('fct_marketing_spend') }}

),

checks as (

    select
        'C01' as check_id,
        'Orders vs payments reconciliation' as check_name,
        'accuracy' as quality_dimension,
        'Completed orders whose total differs from what the payment processor received' as description,
        count(*) as rows_checked,
        count(*) filter (where abs(order_total - net_amount_paid) >= 0.01) as rows_failed
    from completed_orders

    union all
    select
        'C02', 'Amounts auto-corrected from cents', 'accuracy',
        'Orders sent in cents and divided by 100 automatically - verify with the marketplace partner',
        count(*),
        count(*) filter (where is_amount_in_cents)
    from {{ ref('int_orders') }}

    union all
    select
        'C03', 'Orders from unknown customers', 'completeness',
        'Orders whose customer does not exist in the CRM',
        count(*),
        count(*) filter (where is_unknown_customer)
    from {{ ref('fct_orders') }}

    union all
    select
        'C04', 'Customers without acquisition channel', 'completeness',
        'Customers the CRM never recorded a marketing channel for',
        count(*),
        count(*) filter (where acquisition_channel = 'unknown')
    from {{ ref('dim_customers') }}
    where customer_id <> 'UNKNOWN'

    union all
    select
        'C05', 'Sales with unknown product cost', 'completeness',
        'Share of completed sales (in dollars) whose product has no cost in the catalog',
        sum(line_amount),
        sum(line_amount) filter (where line_cost is null and product_id <> 'UNKNOWN')
    from completed_items

    union all
    select
        'C06', 'Sales of deleted products', 'validity',
        'Share of completed sales (in dollars) for products missing from the catalog',
        sum(line_amount),
        sum(line_amount) filter (where product_id = 'UNKNOWN')
    from completed_items

    union all
    select
        'C07', 'Missing marketing spend days', 'completeness',
        'Channel-days with no spend data, out of 4 paid channels x every day',
        4 * (date_diff('day', r.first_day, r.last_day) + 1),
        4 * (date_diff('day', r.first_day, r.last_day) + 1) - (select count(*) from {{ ref('fct_marketing_spend') }})
    from spend_range as r

    union all
    select
        'C08', 'Tickets with impossible resolution time', 'validity',
        'Resolved tickets whose resolution time is before their creation time',
        count(*) filter (where resolved_at is not null),
        count(*) filter (where has_invalid_resolution_time)
    from {{ ref('fct_support_tickets') }}

    union all
    select
        'C09', 'Tickets without a satisfaction answer', 'completeness',
        'Tickets where the customer did not answer the survey - CSAT is based on a sample',
        count(*),
        count(*) filter (where satisfaction_score is null)
    from {{ ref('fct_support_tickets') }}

    union all
    select
        'C10', 'Duplicate accounts merged by email', 'uniqueness',
        'Accounts merged into another account of the same person (a matching rule, not a certainty)',
        count(*),
        count(*) filter (where not is_main_account)
    from {{ ref('int_customer_id_map') }}

)

select
    check_id,
    check_name,
    quality_dimension,
    description,
    cast(rows_checked as double)                                    as rows_checked,
    cast(coalesce(rows_failed, 0) as double)                        as rows_failed,
    round(100.0 * coalesce(rows_failed, 0) / nullif(rows_checked, 0), 2)
                                                                    as failure_pct,
    case when coalesce(rows_failed, 0) = 0 then 'pass' else 'issue' end
                                                                    as status,
    current_timestamp                                               as checked_at
from checks
