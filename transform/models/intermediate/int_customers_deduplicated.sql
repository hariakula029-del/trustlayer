-- int_customers_deduplicated: one row per real PERSON (not per account).
--
-- Details come from the main (oldest) account. If the main account is
-- missing the acquisition channel or phone, we borrow it from the other account.

with accounts as (

    select
        c.*,
        m.person_id,
        m.is_main_account,
        m.has_duplicate_account
    from {{ ref('stg_customers') }} as c
    inner join {{ ref('int_customer_id_map') }} as m
        on c.customer_id = m.customer_id

),

borrowed as (

    -- Best known value across ALL accounts of the person
    select
        person_id,
        max(acquisition_channel) as any_acquisition_channel,
        max(phone)               as any_phone,
        count(*)                 as account_count
    from accounts
    group by person_id

)

select
    a.person_id                                         as customer_id,
    a.first_name,
    a.last_name,
    a.email,
    coalesce(a.phone, b.any_phone)                      as phone,
    a.city,
    a.state,
    a.country,
    a.signup_date,
    coalesce(a.acquisition_channel, b.any_acquisition_channel, 'unknown')
                                                        as acquisition_channel,
    a.is_marketing_opt_in,
    b.account_count,
    a.has_duplicate_account

from accounts as a
inner join borrowed as b
    on a.person_id = b.person_id
where a.is_main_account
