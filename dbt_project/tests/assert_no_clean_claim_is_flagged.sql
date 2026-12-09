-- Step 4 proof, part 2: the pipeline flags nothing the generator did not
-- plant, so clean claims are not held back from payment. Returns each false
-- positive.

select *
from {{ ref('audit_injected_error_reconciliation') }}
where false_positive_count > 0
