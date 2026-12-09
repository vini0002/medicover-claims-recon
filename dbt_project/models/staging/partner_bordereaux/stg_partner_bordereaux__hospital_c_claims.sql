-- Hospital C: CSV with its own column names (claim_ref, auth_ref, ...),
-- stray spaces around most values and mixed-case codes. Everything is
-- trimmed, codes are upper-cased, and the columns are renamed to the shared
-- names used by the Hospital A and B models.

with source as (

    select * from {{ source('partner_bordereaux', 'hospital_c_claims') }}

),

cleaned as (

    select
        -- ids
        trim(source.claim_ref)                                   as claim_id,
        'PRV003'                                                 as provider_id,
        nullif(trim(source.member_id), '')                       as member_id,
        nullif(trim(source.auth_ref), '')                        as auth_id,

        -- patient details
        upper(trim(source.surname))                              as patient_surname,
        try_to_date(trim(source.dob), 'YYYY-MM-DD')              as patient_dob,

        -- clinical codes (sent as e.g. ' w37.1 ')
        upper(trim(source.proc_code))                            as procedure_code,
        upper(trim(source.diag_code))                            as diagnosis_code,

        -- dates (ISO)
        try_to_date(trim(source.treatment_date), 'YYYY-MM-DD')   as treatment_date,

        -- amounts (pounds, padded with spaces)
        try_to_number(trim(source.amount_gbp), 12, 2)            as claim_amount_gbp,

        -- raw values kept for the exceptions report
        source.treatment_date                                    as treatment_date_raw,
        source.amount_gbp                                        as claim_amount_raw,

        -- lineage: file name looks like hospital_c/TCG_bordereau_2025-03.csv
        regexp_substr(source._file_name, '[0-9]{4}-[0-9]{2}')    as bordereau_period,
        source._file_name                                        as source_file,
        source._loaded_at                                        as loaded_at

    from source

)

select * from cleaned
