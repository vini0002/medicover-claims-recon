-- One row per bordereau file received. received_date decides whether a
-- ledger payment came before the file (the "already paid" check in Step 3).

with source as (

    select * from {{ source('partner_bordereaux', 'bordereau_manifest') }}

),

cleaned as (

    select
        trim(source.file_path)                       as file_path,
        trim(source.provider_id)                     as provider_id,
        trim(source.bordereau_period)                as bordereau_period,
        to_date(source.received_date, 'YYYY-MM-DD')  as received_date,
        lower(trim(source.file_format))              as file_format,
        cast(source.row_count as integer)            as row_count,
        source._file_name                            as source_file,
        source._loaded_at                            as loaded_at

    from source

)

select * from cleaned
