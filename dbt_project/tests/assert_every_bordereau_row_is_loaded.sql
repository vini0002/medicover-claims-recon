-- Reconciles row counts: every file in the bordereau manifest must arrive in
-- int_claims_unioned with exactly the number of rows the manifest says.
-- Any row returned is a file that was lost, partly loaded or loaded twice.

with expected as (

    select provider_id, bordereau_period, row_count
    from {{ ref('stg_partner_bordereaux__bordereau_manifest') }}

),

actual as (

    select provider_id, bordereau_period, count(*) as row_count
    from {{ ref('int_claims_unioned') }}
    group by provider_id, bordereau_period

)

select
    coalesce(expected.provider_id, actual.provider_id)            as provider_id,
    coalesce(expected.bordereau_period, actual.bordereau_period)  as bordereau_period,
    expected.row_count                                            as expected_rows,
    actual.row_count                                              as loaded_rows

from expected
full outer join actual
    on  expected.provider_id = actual.provider_id
    and expected.bordereau_period = actual.bordereau_period
where expected.row_count is distinct from actual.row_count
