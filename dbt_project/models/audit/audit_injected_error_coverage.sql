-- One row per error type: how many were planted, caught, missed and wrongly
-- flagged. This is the headline proof table for the README and the report.

select
    error_type,
    sum(expected_count)                                     as injected_count,
    sum(least(expected_count, caught_count))                as caught_count,
    sum(missed_count)                                       as missed_count,
    sum(false_positive_count)                               as false_positive_count,
    round(
        100 * sum(least(expected_count, caught_count)) / nullif(sum(expected_count), 0),
        1
    )                                                       as coverage_pct

from {{ ref('audit_injected_error_reconciliation') }}
group by error_type
