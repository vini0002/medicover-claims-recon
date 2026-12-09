-- Matches every claim line to MediCover's own records and records the result
-- of each check as a true/false flag. One row per claim line.
--
-- Checks (each planted error type should trip exactly one):
--   is_exact_duplicate / is_resubmission   from int_claims_deduplicated
--   is_missing_member_id                   member_id blank
--   is_invalid_procedure_code              code not in the reference list
--   is_outside_policy_dates                no policy covers the treatment date
--   is_missing_preauth                     no approved pre-auth with that reference
--   is_over_preauth_amount                 claimed more than the pre-auth approved
--   is_already_paid                        ledger paid this claim before the file arrived
--
-- The exceptions mart (Step 5) turns these flags into one row per problem.

with claims as (

    select * from {{ ref('int_claims_deduplicated') }}

),

members as (

    select * from {{ ref('stg_medicover_core__members') }}

),

policies as (

    select * from {{ ref('stg_medicover_core__policies') }}

),

approved_preauths as (

    select * from {{ ref('stg_medicover_core__pre_authorisations') }}
    where auth_status = 'Approved'

),

procedure_codes as (

    select * from {{ ref('stg_medicover_core__ref_procedure_codes') }}

),

-- Earliest payment per claim. A claim reference is only unique within a provider.
payments as (

    select
        provider_id,
        claim_id,
        min(payment_date)       as first_payment_date,
        min(payment_id)         as first_payment_id,
        sum(amount_paid_gbp)    as total_paid_gbp

    from {{ ref('stg_medicover_core__payments_ledger') }}
    group by provider_id, claim_id

),

-- The policy period that covers each claim's treatment date, if any.
-- A member's periods never overlap, so this keeps at most one per claim line.
covering_policy as (

    select
        claims.claim_line_id,
        policies.policy_id,
        policies.plan_level

    from claims
    inner join policies
        on  claims.member_id = policies.member_id
        and claims.treatment_date between policies.start_date and policies.end_date
    qualify row_number() over (
        partition by claims.claim_line_id order by policies.start_date desc
    ) = 1

),

matched as (

    select
        claims.*,

        -- what each claim line matched to
        members.member_id is not null                       as is_known_member,
        covering_policy.policy_id,
        covering_policy.plan_level,
        approved_preauths.approved_amount_gbp,
        approved_preauths.valid_until                       as preauth_valid_until,
        payments.first_payment_id,
        payments.first_payment_date,

        -- checks
        claims.member_id is null                            as is_missing_member_id,

        procedure_codes.procedure_code is null              as is_invalid_procedure_code,

        claims.member_id is not null
            and covering_policy.policy_id is null           as is_outside_policy_dates,

        approved_preauths.auth_id is null                   as is_missing_preauth,

        coalesce(
            claims.claim_amount_gbp > approved_preauths.approved_amount_gbp,
            false
        )                                                   as is_over_preauth_amount,

        coalesce(
            payments.first_payment_date < claims.received_date,
            false
        )                                                   as is_already_paid

    from claims
    left join members
        on claims.member_id = members.member_id
    left join covering_policy
        on claims.claim_line_id = covering_policy.claim_line_id
    left join approved_preauths
        on claims.auth_id = approved_preauths.auth_id
    left join procedure_codes
        on claims.procedure_code = procedure_codes.procedure_code
    left join payments
        on  claims.provider_id = payments.provider_id
        and claims.claim_id = payments.claim_id

)

select
    matched.*,
    not (
        is_exact_duplicate
        or is_resubmission
        or is_missing_member_id
        or is_invalid_procedure_code
        or is_outside_policy_dates
        or is_missing_preauth
        or is_over_preauth_amount
        or is_already_paid
    )                                                       as is_clean

from matched
