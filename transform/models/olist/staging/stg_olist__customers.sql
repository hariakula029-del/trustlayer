-- customer_id is per ORDER; customer_unique_id is the real PERSON.
select
    customer_id,
    customer_unique_id                   as person_id,
    customer_city                        as city,
    customer_state                       as state
from {{ source('olist_raw', 'customers') }}
