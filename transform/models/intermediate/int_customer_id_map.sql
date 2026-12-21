-- int_customer_id_map: links every customer ACCOUNT to one real PERSON.
--
-- Fixes MESS #4: 3% of people signed up twice. After staging cleaned the
-- emails (lowercase, no spaces), both accounts of the same person share an
-- email. We keep the OLDEST account as the "main" one; the newer account
-- points to it.
--
-- This is called identity resolution (or entity resolution).

with accounts as (

    select * from {{ ref('stg_customers') }}

),

ranked as (

    select
        customer_id,
        email,
        -- 1 = the oldest account for this email (ties broken by ID)
        row_number() over (
            partition by email
            order by signup_date, customer_id
        ) as account_rank,
        first_value(customer_id) over (
            partition by email
            order by signup_date, customer_id
        ) as person_id,
        count(*) over (partition by email) as accounts_for_email
    from accounts

)

select
    customer_id,                    -- the account ID used in orders
    person_id,                      -- the oldest account's ID = the person
    account_rank = 1                as is_main_account,
    accounts_for_email > 1          as has_duplicate_account
from ranked
