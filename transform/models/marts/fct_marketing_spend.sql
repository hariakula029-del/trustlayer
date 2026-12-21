-- fct_marketing_spend: one row per paid channel per day.
--
-- Grain: one channel on one day. Note: TikTok has 10 missing days in
-- August 2025 (MESS #16). They are missing, not zero - the Trust Score
-- reports the gap.

select
    spend_id,
    spend_date,
    channel,
    campaign_name,
    spend,
    impressions,
    clicks,
    case when impressions > 0 then round(clicks / impressions, 4) end as click_through_rate
from {{ ref('stg_marketing_spend') }}
