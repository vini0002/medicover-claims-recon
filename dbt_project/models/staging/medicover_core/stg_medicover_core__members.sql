-- MediCover's member register. One row per member.
--
-- MediCover's own systems are trusted, so values are cast strictly: a bad
-- date or amount here means the load is broken, and the run should fail.

with source as (

    select * from {{ source('medicover_core', 'members') }}

),

cleaned as (

    select
        trim(source.member_id)                       as member_id,
        trim(source.first_name)                      as first_name,
        trim(source.last_name)                       as last_name,
        upper(trim(source.sex))                      as sex,
        to_date(source.date_of_birth, 'YYYY-MM-DD')  as date_of_birth,
        upper(trim(source.postcode))                 as postcode,
        to_date(source.join_date, 'YYYY-MM-DD')      as join_date,
        source._file_name                            as source_file,
        source._loaded_at                            as loaded_at

    from source

)

select * from cleaned
