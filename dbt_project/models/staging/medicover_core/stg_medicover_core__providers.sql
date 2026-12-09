-- The three partner hospital groups.
--
-- MediCover's own systems are trusted, so values are cast strictly: a bad
-- date or amount here means the load is broken, and the run should fail.

with source as (

    select * from {{ source('medicover_core', 'providers') }}

),

cleaned as (

    select
        trim(source.provider_id)                           as provider_id,
        trim(source.provider_name)                         as provider_name,
        trim(source.region)                                as region,
        lower(trim(source.bordereau_format))               as bordereau_format,
        trim(source.date_format)                           as date_format,
        trim(source.amount_unit)                           as amount_unit,
        to_date(source.contract_start_date, 'YYYY-MM-DD')  as contract_start_date,
        source._file_name                                  as source_file,
        source._loaded_at                                  as loaded_at

    from source

)

select * from cleaned
