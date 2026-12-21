-- fct_marketing_spend: one row per paid channel per day.
--
-- INCREMENTAL model: the first run builds the whole table. After that, each
-- run only processes the most recent days and merges them in, instead of
-- rebuilding two years of history. On big tables this saves time and money.
--
-- Why look back 3 days and not just 1? Ad platforms often correct the last
-- few days of spend after the fact (late-arriving data). Re-processing a
-- short window picks up those corrections; unique_key replaces the old rows.
--
-- To rebuild everything from scratch:  dbt build --full-refresh
--
-- Note: TikTok has 10 missing days in August 2025 (MESS #16). They are
-- missing, not zero - the Trust Score reports the gap.

{{
    config(
        materialized = 'incremental',
        unique_key = 'spend_id',
        incremental_strategy = 'delete+insert'
    )
}}

select
    spend_id,
    spend_date,
    channel,
    campaign_name,
    spend,
    impressions,
    clicks,
    case when impressions > 0 then round(clicks / impressions, 4) end as click_through_rate,
    current_timestamp as _processed_at

from {{ ref('stg_marketing_spend') }}

{% if is_incremental() %}
-- Only on incremental runs: take days from 3 days before the newest date already loaded
where spend_date >= (select max(spend_date) - interval 3 day from {{ this }})
{% endif %}
