-- One row per failed check per claim line: the long form of the flags in
-- int_claims_matched. A clean claim line has no rows here.
--
-- error_type uses the same names as the generator's answer key, so Step 4 can
-- compare the two directly, and the exceptions mart (Step 5) builds on this.

with claims as (

    select * from {{ ref('int_claims_matched') }}

),

checks as (

    {%- set checks = [
        ('is_exact_duplicate',        'duplicate_exact',
            "'Exact copy of claim ' || claims.claim_id || ' in the same file'"),
        ('is_resubmission',           'duplicate_new_ref',
            "'Resubmission of claim ' || claims.duplicate_of_claim_id || ' under a new reference'"),
        ('is_missing_member_id',      'missing_member_id',
            "'Member ID is blank'"),
        ('is_invalid_procedure_code', 'invalid_procedure_code',
            "'Procedure code ' || coalesce(claims.procedure_code, '(blank)') || ' is not in the reference list'"),
        ('is_outside_policy_dates',   'outside_policy_dates',
            "'No policy covers treatment on ' || cast(claims.treatment_date as varchar)"),
        ('is_missing_preauth',        'no_matching_preauth',
            "'No approved pre-auth for reference ' || coalesce(claims.auth_id, '(blank)')"),
        ('is_over_preauth_amount',    'amount_exceeds_preauth',
            "'Claimed ' || cast(claims.claim_amount_gbp as varchar) || ' against ' || cast(claims.approved_amount_gbp as varchar) || ' approved'"),
        ('is_already_paid',           'already_paid',
            "'Paid on ' || cast(claims.first_payment_date as varchar) || ' (' || claims.first_payment_id || '), before the file arrived'"),
    ] -%}

    {%- for flag, error_type, detail in checks %}
    select
        claims.claim_line_id,
        claims.claim_id,
        claims.provider_id,
        claims.member_id,
        claims.bordereau_period,
        claims.received_date,
        claims.source_file,
        claims.claim_amount_gbp,
        '{{ error_type }}'      as error_type,
        {{ detail }}            as exception_detail

    from claims
    where claims.{{ flag }}
    {% if not loop.last %}union all{% endif %}
    {%- endfor %}

)

select * from checks
