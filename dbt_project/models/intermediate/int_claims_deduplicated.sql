-- Flags the two kinds of duplicate a hospital can send.
--
-- 1. Exact duplicate: the same line twice in one file. The first stays,
--    every later copy is flagged.
-- 2. Resubmission: the same treatment billed again under a new claim
--    reference, in the same or a later file. Matched on member, provider,
--    procedure, treatment date and amount. The earliest-received reference
--    is the original; later references are flagged.
--
-- Rows are flagged, never removed: the exceptions mart needs to show them.

with claims as (

    select * from {{ ref('int_claims_unioned') }}

),

-- Resubmissions are looked for among first occurrences only, so an exact
-- copy is never also counted as a resubmission.
first_occurrences as (

    select
        claims.claim_line_id,
        dense_rank() over (
            partition by
                claims.provider_id,
                claims.member_id,
                claims.procedure_code,
                claims.treatment_date,
                claims.claim_amount_gbp
            order by claims.received_date, claims.claim_id
        ) as submission_rank,
        first_value(claims.claim_id) over (
            partition by
                claims.provider_id,
                claims.member_id,
                claims.procedure_code,
                claims.treatment_date,
                claims.claim_amount_gbp
            order by claims.received_date, claims.claim_id
        ) as first_claim_id

    from claims
    where claims.occurrence_in_file = 1
      and claims.member_id is not null

)

select
    claims.*,
    claims.occurrence_in_file > 1                              as is_exact_duplicate,
    coalesce(first_occurrences.submission_rank > 1, false)     as is_resubmission,
    case
        when claims.occurrence_in_file > 1 then claims.claim_id
        when first_occurrences.submission_rank > 1 then first_occurrences.first_claim_id
    end                                                        as duplicate_of_claim_id

from claims
left join first_occurrences
    on claims.claim_line_id = first_occurrences.claim_line_id
