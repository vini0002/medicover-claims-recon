-- Compares what the pipeline flagged with what the generator planted.
--
-- Grain: one row per (error type, provider, bordereau month, claim reference).
-- expected_count comes from the answer key (seed), caught_count from
-- int_claim_exceptions. They are counts, not yes/no, because an exact
-- duplicate can repeat the same claim reference in one file.
--
-- A row where the two differ is a planted error that was missed, or a clean
-- claim that was flagged. The proof tests in tests/ fail on either.

with expected as (

    select
        error_type,
        provider_id,
        bordereau_period,
        claim_reference         as claim_id,
        count(*)                as expected_count

    from {{ ref('injected_errors') }}
    group by 1, 2, 3, 4

),

caught as (

    select
        error_type,
        provider_id,
        bordereau_period,
        claim_id,
        count(*)                as caught_count

    from {{ ref('int_claim_exceptions') }}
    group by 1, 2, 3, 4

)

select
    coalesce(expected.error_type, caught.error_type)               as error_type,
    coalesce(expected.provider_id, caught.provider_id)             as provider_id,
    coalesce(expected.bordereau_period, caught.bordereau_period)   as bordereau_period,
    coalesce(expected.claim_id, caught.claim_id)                   as claim_id,
    coalesce(expected.expected_count, 0)                           as expected_count,
    coalesce(caught.caught_count, 0)                               as caught_count,
    greatest(coalesce(expected.expected_count, 0) - coalesce(caught.caught_count, 0), 0)
                                                                   as missed_count,
    greatest(coalesce(caught.caught_count, 0) - coalesce(expected.expected_count, 0), 0)
                                                                   as false_positive_count

from expected
full outer join caught
    on  expected.error_type = caught.error_type
    and expected.provider_id = caught.provider_id
    and expected.bordereau_period = caught.bordereau_period
    and expected.claim_id = caught.claim_id
