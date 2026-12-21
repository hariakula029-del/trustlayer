-- stg_order_items: one clean row per product line in an order.
--
-- Kept as-is (and tested as a warning): MESS #8, items whose product was
-- deleted from the catalog.

with source as (

    select * from {{ source('raw', 'order_items') }}

)

select
    trim(order_item_id)                                 as order_item_id,
    trim(order_id)                                      as order_id,
    trim(product_id)                                    as product_id,
    cast(quantity as integer)                           as quantity,
    cast(unit_price as decimal(12, 2))                  as unit_price,
    cast(quantity as integer) * cast(unit_price as decimal(12, 2))
                                                        as line_amount,

    _source_file,
    _loaded_at

from source
