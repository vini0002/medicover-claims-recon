-- Annual policy periods. A member has one row per period; renewals
-- that change plan level are what the SCD2 snapshot will track in Step 5.
--
-- MediCover's own systems are trusted, so values are cast strictly: a bad
-- date or amount here means the load is broken, and the run should fail.

with source as (

    select * from {{ source('medicover_core', 'policies') }}

),

cleaned as (

    select
        trim(source.policy_id)                          as policy_id,
        trim(source.member_id)                          as member_id,
        trim(source.plan_level)                         as plan_level,
        cast(source.annual_limit_gbp as number(12, 2))  as annual_limit_gbp,
        cast(source.excess_gbp as number(12, 2))        as excess_gbp,
        to_date(source.start_date, 'YYYY-MM-DD')        as start_date,
        to_date(source.end_date, 'YYYY-MM-DD')          as end_date,
        trim(source.policy_status)                      as policy_status,
        source._file_name                               as source_file,
        source._loaded_at                               as loaded_at

    from source

)

select * from cleaned
