-- fct_acquisition_daily: one row per day per acquisition channel.
--
-- Puts ad spend and new customers side by side, so cost to acquire a
-- customer (CAC) can be calculated per channel. Organic and referral
-- customers appear with zero spend.

with spend as (

    select spend_date as activity_date, channel, sum(spend) as spend
    from {{ ref('fct_marketing_spend') }}
    group by 1, 2

),

new_customers as (

    select signup_date as activity_date, acquisition_channel as channel, count(*) as new_customers
    from {{ ref('dim_customers') }}
    where customer_id <> 'UNKNOWN'
    group by 1, 2

)

select
    coalesce(s.activity_date, n.activity_date) || '|' || coalesce(s.channel, n.channel)
                                                        as acquisition_day_id,
    coalesce(s.activity_date, n.activity_date)          as activity_date,
    coalesce(s.channel, n.channel)                      as channel,
    coalesce(s.channel, n.channel) in ('google_ads', 'meta_ads', 'tiktok_ads', 'email')
                                                        as is_paid_channel,
    coalesce(s.spend, 0)                                as spend,
    coalesce(n.new_customers, 0)                        as new_customers
from spend as s
full outer join new_customers as n
    on s.activity_date = n.activity_date
   and s.channel = n.channel
