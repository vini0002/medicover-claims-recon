-- Pre-authorisations: MediCover's approval, before treatment, for one
-- procedure at one provider up to an approved amount. Declined requests have
-- no approved amount and no valid_until date.
--
-- MediCover's own systems are trusted, so values are cast strictly: a bad
-- date or amount here means the load is broken, and the run should fail.

with source as (

    select * from {{ source('medicover_core', 'pre_authorisations') }}

),

cleaned as (

    select
        trim(source.auth_id)                               as auth_id,
        trim(source.member_id)                             as member_id,
        trim(source.policy_id)                             as policy_id,
        trim(source.provider_id)                           as provider_id,
        upper(trim(source.procedure_code))                 as procedure_code,
        upper(trim(source.diagnosis_code))                 as diagnosis_code,
        cast(source.approved_amount_gbp as number(12, 2))  as approved_amount_gbp,
        to_date(source.requested_date, 'YYYY-MM-DD')       as requested_date,
        to_date(source.approved_date, 'YYYY-MM-DD')        as approved_date,
        to_date(source.valid_until, 'YYYY-MM-DD')          as valid_until,
        trim(source.auth_status)                           as auth_status,
        source._file_name                                  as source_file,
        source._loaded_at                                  as loaded_at

    from source

)

select * from cleaned
