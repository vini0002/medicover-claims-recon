-- What MediCover has already paid. claim_reference is renamed to claim_id
-- so it joins to the bordereau claims on (provider_id, claim_id).
--
-- MediCover's own systems are trusted, so values are cast strictly: a bad
-- date or amount here means the load is broken, and the run should fail.

with source as (

    select * from {{ source('medicover_core', 'payments_ledger') }}

),

cleaned as (

    select
        trim(source.payment_id)                        as payment_id,
        trim(source.claim_reference)                   as claim_id,
        trim(source.provider_id)                       as provider_id,
        trim(source.member_id)                         as member_id,
        trim(source.auth_id)                           as auth_id,
        cast(source.amount_paid_gbp as number(12, 2))  as amount_paid_gbp,
        to_date(source.payment_date, 'YYYY-MM-DD')     as payment_date,
        trim(source.payment_type)                      as payment_type,
        nullif(trim(source.bordereau_period), '')      as bordereau_period,
        source._file_name                              as source_file,
        source._loaded_at                              as loaded_at

    from source

)

select * from cleaned
