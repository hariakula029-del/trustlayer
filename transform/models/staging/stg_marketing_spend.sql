-- stg_marketing_spend: one clean row per channel per day.
--
-- What this fixes:
--   MESS #17  Meta re-sent March 2026  -> keep one row per day and channel
--
-- Not fixable here: MESS #16, TikTok's 10 missing days. Missing data can't
-- be cleaned - it can only be detected and reported (see the Trust Score).

with source as (

    select * from {{ source('raw', 'marketing_spend') }}

),

deduplicated as (

    select
        *,
        row_number() over (partition by date, channel order by _loaded_at) as row_num
    from source

)

select
    cast(date as date) || '|' || lower(trim(channel))   as spend_id,
    cast(date as date)                                  as spend_date,
    lower(trim(channel))                                as channel,
    trim(campaign_name)                                 as campaign_name,
    cast(spend as decimal(12, 2))                       as spend,
    cast(impressions as integer)                        as impressions,
    cast(clicks as integer)                             as clicks,

    _source_file,
    _loaded_at

from deduplicated
where row_num = 1
