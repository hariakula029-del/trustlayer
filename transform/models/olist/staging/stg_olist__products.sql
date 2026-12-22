-- Products with English category names. Missing categories become 'unknown'.
with products as (

    select * from {{ source('olist_raw', 'products') }}

),

translation as (

    select * from {{ source('olist_raw', 'category_translation') }}

)

select
    p.product_id,
    coalesce(p.product_category_name, 'unknown')                       as category_pt,
    -- 2 categories have no English name in Olist's own translation file
    coalesce(t.product_category_name_english, p.product_category_name, 'unknown')
                                                                       as category,
    p.product_category_name is null                                    as is_missing_category,
    cast(p.product_weight_g as integer)                                as weight_g
from products as p
left join translation as t
    on p.product_category_name = t.product_category_name
