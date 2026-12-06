-- Worked example. Use this pattern for hospital B, hospital C and the core tables.
--
-- Staging rules:
--   1. One staging model per source table.
--   2. Rename to the shared column names, trim, fix case, cast types.
--   3. No joins and no business logic here.
--   4. Use try_ functions so bad values become NULL instead of breaking the run.
--      Keep the raw value too, so the exceptions report can show what was sent.
--
-- All three hospital models end with the same columns in the same order,
-- so Step 3 can union them.

with source as (

    select * from {{ source('partner_bordereaux', 'hospital_a_claims') }}

),

cleaned as (

    select
        -- ids
        trim(source.claim_id)                                    as claim_id,
        'PRV001'                                                 as provider_id,
        nullif(trim(source.member_no), '')                       as member_id,
        nullif(trim(source.pre_auth_ref), '')                    as auth_id,

        -- patient details (used to recover a missing member_id later)
        upper(trim(source.patient_surname))                      as patient_surname,
        try_to_date(trim(source.patient_dob), 'DD/MM/YYYY')      as patient_dob,

        -- clinical codes
        upper(trim(source.procedure_code))                       as procedure_code,
        upper(trim(source.diagnosis_code))                       as diagnosis_code,

        -- dates (dd/mm/yyyy)
        try_to_date(trim(source.treatment_date), 'DD/MM/YYYY')   as treatment_date,

        -- amounts (already in pounds)
        try_to_number(trim(source.claim_amount), 12, 2)          as claim_amount_gbp,

        -- raw values kept for the exceptions report
        source.treatment_date                                    as treatment_date_raw,
        source.claim_amount                                      as claim_amount_raw,

        -- lineage: file name looks like hospital_a/AVH_bordereau_2025-03.csv.gz
        regexp_substr(source._file_name, '[0-9]{4}-[0-9]{2}')    as bordereau_period,
        source._file_name                                        as source_file,
        source._loaded_at                                        as loaded_at

    from source

)

select * from cleaned
