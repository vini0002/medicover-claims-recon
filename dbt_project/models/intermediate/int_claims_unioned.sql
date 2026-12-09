-- All three hospitals' claim lines in one table, plus the date each file was
-- received (from the bordereau manifest).
--
-- Grain: one row per claim line received, duplicates included.
-- claim_line_id is unique even for exact duplicate rows: occurrence numbers
-- the copies of an identical line within one file.

with hospital_claims as (

    select * from {{ ref('stg_partner_bordereaux__hospital_a_claims') }}
    union all
    select * from {{ ref('stg_partner_bordereaux__hospital_b_claims') }}
    union all
    select * from {{ ref('stg_partner_bordereaux__hospital_c_claims') }}

),

manifest as (

    select * from {{ ref('stg_partner_bordereaux__bordereau_manifest') }}

),

numbered as (

    select
        hospital_claims.*,
        row_number() over (
            partition by
                hospital_claims.source_file,
                hospital_claims.claim_id,
                hospital_claims.member_id,
                hospital_claims.auth_id,
                hospital_claims.procedure_code,
                hospital_claims.diagnosis_code,
                hospital_claims.treatment_date_raw,
                hospital_claims.claim_amount_raw
            order by hospital_claims.loaded_at
        ) as occurrence_in_file

    from hospital_claims

)

select
    {{ dbt_utils.generate_surrogate_key([
        'numbered.source_file',
        'numbered.claim_id',
        'numbered.occurrence_in_file'
    ]) }}                                   as claim_line_id,
    numbered.claim_id,
    numbered.provider_id,
    numbered.member_id,
    numbered.auth_id,
    numbered.patient_surname,
    numbered.patient_dob,
    numbered.procedure_code,
    numbered.diagnosis_code,
    numbered.treatment_date,
    numbered.claim_amount_gbp,
    numbered.treatment_date_raw,
    numbered.claim_amount_raw,
    numbered.bordereau_period,
    manifest.received_date,
    numbered.occurrence_in_file,
    numbered.source_file,
    numbered.loaded_at

from numbered
left join manifest
    on  numbered.provider_id = manifest.provider_id
    and numbered.bordereau_period = manifest.bordereau_period
