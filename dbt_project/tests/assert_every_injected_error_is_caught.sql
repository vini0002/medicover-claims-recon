-- Step 4 proof, part 1: every error the generator planted is flagged by the
-- pipeline with the right error type. Returns each missed planted error.

select *
from {{ ref('audit_injected_error_reconciliation') }}
where missed_count > 0
