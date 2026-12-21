-- dim_products: one row per product, plus one "Unknown product" row.
--
-- The Unknown row catches order lines whose product was deleted from the
-- catalog (MESS #8), so their revenue is never silently lost in a join.

with products as (

    select * from {{ ref('stg_products') }}

)

select
    product_id,
    product_name,
    category,
    unit_price,
    unit_cost,
    case
        when unit_cost is not null and unit_price > 0
            then round((unit_price - unit_cost) / unit_price, 4)
    end                                                 as margin_rate,
    unit_cost is not null                               as has_known_cost,
    is_active
from products

union all

select
    'UNKNOWN'                                           as product_id,
    'Unknown product (deleted from catalog)'            as product_name,
    'Unknown'                                           as category,
    null                                                as unit_price,
    null                                                as unit_cost,
    null                                                as margin_rate,
    false                                               as has_known_cost,
    false                                               as is_active
