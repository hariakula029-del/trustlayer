-- stg_customers: one clean row per customer ACCOUNT.
--
-- What this fixes:
--   MESS #1  country written 4 ways          -> 'US'
--   MESS #2  two date formats                -> one real date
--   MESS #4  emails with capitals/spaces     -> lowercase, trimmed (so duplicates can be found)
--
-- Not here: merging the duplicate accounts (MESS #4) - that needs a rule
-- across rows, so it happens in intermediate (int_customers_deduplicated).

with source as (

    select * from {{ source('raw', 'customers') }}

)

select
    trim(customer_id)                                   as customer_id,
    trim(first_name)                                    as first_name,
    trim(last_name)                                     as last_name,
    lower(trim(email))                                  as email,
    nullif(trim(phone), '')                             as phone,
    trim(city)                                          as city,
    upper(trim(state))                                  as state,

    case
        when upper(trim(country)) in ('US', 'USA', 'UNITED STATES') then 'US'
        else upper(trim(country))
    end                                                 as country,

    -- Try the ISO format first, then the US format; whichever works wins
    coalesce(
        try_strptime(signup_date, '%Y-%m-%d'),
        try_strptime(signup_date, '%m/%d/%Y')
    )::date                                             as signup_date,

    lower(trim(acquisition_channel))                    as acquisition_channel,
    cast(marketing_opt_in as boolean)                   as is_marketing_opt_in,

    _source_file,
    _loaded_at

from source
