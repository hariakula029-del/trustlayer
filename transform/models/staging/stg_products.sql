-- stg_products: one clean row per product.
--
-- What this fixes:
--   MESS #5  category typed differently ("home and kitchen", "BEAUTY", "electronics ")
--
-- Kept as-is (and tested): MESS #6, products with no unit cost.

with source as (

    select * from {{ source('raw', 'products') }}

)

select
    trim(product_id)                                    as product_id,
    trim(product_name)                                  as product_name,

    case lower(trim(replace(category, ' and ', ' & ')))
        when 'electronics'    then 'Electronics'
        when 'home & kitchen' then 'Home & Kitchen'
        when 'beauty'         then 'Beauty'
        when 'clothing'       then 'Clothing'
        when 'sports'         then 'Sports'
        when 'toys'           then 'Toys'
        when 'books'          then 'Books'
        else 'Unknown'
    end                                                 as category,

    cast(unit_price as decimal(12, 2))                  as unit_price,
    cast(unit_cost  as decimal(12, 2))                  as unit_cost,
    cast(is_active as boolean)                          as is_active,

    _source_file,
    _loaded_at

from source
