-- dim_date: one row per calendar day.
--
-- Every fact table links to this by date, so dashboards can group by
-- week, month, quarter or holiday season without date math.

with days as (

    select cast(range as date) as date_day
    from range(date '2024-01-01', date '2027-01-01', interval 1 day)

)

select
    date_day,
    year(date_day)                                      as year,
    quarter(date_day)                                   as quarter,
    month(date_day)                                     as month,
    monthname(date_day)                                 as month_name,
    cast(date_trunc('month', date_day) as date)         as month_start,
    cast(date_trunc('week', date_day) as date)          as week_start,
    isodow(date_day)                                    as day_of_week,      -- 1 = Monday
    dayname(date_day)                                   as day_name,
    isodow(date_day) in (6, 7)                          as is_weekend,
    month(date_day) = 12
        or (month(date_day) = 11 and day(date_day) >= 15)
                                                        as is_holiday_season
from days
