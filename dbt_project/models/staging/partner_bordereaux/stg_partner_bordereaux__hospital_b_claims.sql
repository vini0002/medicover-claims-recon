-- Hospital B sends one JSON document per month: a header (provider, period)
-- plus a "claims" array. RAW holds one VARIANT row per file, so the first job
-- here is to flatten the array into one row per claim line.
--
-- Same output columns, in the same order, as the Hospital A and C models.

with source as (

    select * from {{ source('partner_bordereaux', 'hospital_b_claims') }}

),

claim_lines as (

    select
        source.raw_json:provider.code::varchar        as provider_id,
        source.raw_json:bordereauPeriod::varchar      as bordereau_period,
        claim.value                                   as claim,
        source._file_name,
        source._loaded_at

    from source,
        lateral flatten(input => source.raw_json:claims) as claim

),

cleaned as (

    select
        -- ids
        trim(claim:claimId::varchar)                                   as claim_id,
        provider_id,
        nullif(trim(claim:patient.memberId::varchar), '')              as member_id,
        nullif(trim(claim:authorisationRef::varchar), '')              as auth_id,

        -- patient details
        upper(trim(claim:patient.surname::varchar))                    as patient_surname,
        try_to_date(claim:patient.dateOfBirth::varchar, 'YYYY-MM-DD')  as patient_dob,

        -- clinical codes
        upper(trim(claim:procedure.opcsCode::varchar))                 as procedure_code,
        upper(trim(claim:diagnosis.icd10Code::varchar))                as diagnosis_code,

        -- dates (ISO)
        try_to_date(claim:treatmentDate::varchar, 'YYYY-MM-DD')        as treatment_date,

        -- amounts arrive in pence
        cast(try_to_number(claim:amountPence::varchar) / 100 as number(12, 2))
                                                                       as claim_amount_gbp,

        -- raw values kept for the exceptions report
        claim:treatmentDate::varchar                                   as treatment_date_raw,
        claim:amountPence::varchar                                     as claim_amount_raw,

        -- lineage
        bordereau_period,
        _file_name                                                     as source_file,
        _loaded_at                                                     as loaded_at

    from claim_lines

)

select * from cleaned
