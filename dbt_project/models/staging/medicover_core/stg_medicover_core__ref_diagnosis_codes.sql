-- Reference list of ICD-10 diagnosis codes.
--
-- MediCover's own systems are trusted, so values are cast strictly: a bad
-- date or amount here means the load is broken, and the run should fail.

with source as (

    select * from {{ source('medicover_core', 'ref_diagnosis_codes') }}

),

cleaned as (

    select
        upper(trim(source.diagnosis_code))  as diagnosis_code,
        trim(source.description)            as description,
        source._file_name                   as source_file,
        source._loaded_at                   as loaded_at

    from source

)

select * from cleaned
