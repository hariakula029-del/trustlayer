select
    seller_id,
    seller_city      as city,
    seller_state     as state
from {{ source('olist_raw', 'sellers') }}
