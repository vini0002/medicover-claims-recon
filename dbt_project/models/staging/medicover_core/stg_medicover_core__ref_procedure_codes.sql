-- Reference list of 30 OPCS-4 style procedure codes.
--
-- MediCover's own systems are trusted, so values are cast strictly: a bad
-- date or amount here means the load is broken, and the run should fail.

with source as (

    select * from {{ source('medicover_core', 'ref_procedure_codes') }}

),

cleaned as (

    select
        upper(trim(source.procedure_code))                  as procedure_code,
        trim(source.description)                            as description,
        trim(source.specialty)                              as specialty,
        cast(source.typical_min_cost_gbp as number(12, 2))  as typical_min_cost_gbp,
        cast(source.typical_max_cost_gbp as number(12, 2))  as typical_max_cost_gbp,
        source._file_name                                   as source_file,
        source._loaded_at                                   as loaded_at

    from source

)

select * from cleaned
