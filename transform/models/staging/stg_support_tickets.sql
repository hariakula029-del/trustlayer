-- stg_support_tickets: one clean row per support ticket.
--
-- What this fixes:
--   MESS #18  email typed with capitals     -> lowercase, trimmed (so it can join to customers)
--   MESS #19  resolved before created       -> resolution time set to null and flagged

with source as (

    select * from {{ source('raw', 'support_tickets') }}

),

typed as (

    select
        trim(ticket_id)                                 as ticket_id,
        nullif(trim(order_id), '')                      as order_id,
        lower(trim(customer_email))                     as customer_email,
        cast(created_at as timestamp)                   as created_at,
        cast(resolved_at as timestamp)                  as resolved_at,
        lower(trim(reason))                             as reason,
        lower(trim(priority))                           as priority,
        cast(cast(satisfaction_score as double) as integer)
                                                        as satisfaction_score,
        _source_file,
        _loaded_at
    from source

)

select
    ticket_id,
    order_id,
    customer_email,
    created_at,
    resolved_at,
    reason,
    priority,
    satisfaction_score,

    resolved_at is not null                             as is_resolved,
    coalesce(resolved_at < created_at, false)           as has_invalid_resolution_time,

    case
        when resolved_at >= created_at
            then round(date_diff('minute', created_at, resolved_at) / 60.0, 1)
    end                                                 as resolution_hours,

    _source_file,
    _loaded_at

from typed
