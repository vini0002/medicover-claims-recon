-- =====================================================================
-- 03_load.sql
-- Step 1: upload files to the stage.
--   PUT does not run in Snowsight worksheets. Either:
--   a) run these lines with the Snowflake CLI (snow sql) or SnowSQL, or
--   b) in Snowsight: Data > Databases > RAW > UTILS > Stages > LANDING
--      > "+ Files", and pick the right subfolder.
-- Use full paths on your laptop. Paths match the generator's output.
-- =====================================================================

-- PUT file:///full/path/medicover-claims-recon/data/raw/*.csv                          @RAW.UTILS.LANDING/core/       auto_compress = true;
-- PUT file:///full/path/medicover-claims-recon/data/raw/bordereaux/hospital_a/*.csv   @RAW.UTILS.LANDING/hospital_a/ auto_compress = true;
-- PUT file:///full/path/medicover-claims-recon/data/raw/bordereaux/hospital_b/*.json  @RAW.UTILS.LANDING/hospital_b/ auto_compress = true;
-- PUT file:///full/path/medicover-claims-recon/data/raw/bordereaux/hospital_c/*.csv   @RAW.UTILS.LANDING/hospital_c/ auto_compress = true;
--
-- data/raw/*.csv also uploads bordereau_manifest.csv into core/. That is fine:
-- every COPY below picks its own file with a pattern.

-- list @RAW.UTILS.LANDING;

-- =====================================================================
-- Step 2: COPY INTO the RAW tables.
-- Snowflake remembers which files it has already loaded (for 64 days),
-- so running this again only picks up new monthly files. No duplicates.
-- metadata$filename records which file each row came from.
-- CSV columns load by position, so the lists follow the file headers.
-- =====================================================================

use role LOADER;
use warehouse LOADING_WH;

-- ---------- Core ----------
copy into RAW.MEDICOVER_CORE.MEMBERS
  (member_id, first_name, last_name, sex, date_of_birth, postcode, join_date, _file_name)
from (select $1, $2, $3, $4, $5, $6, $7, metadata$filename
      from @RAW.UTILS.LANDING/core/)
file_format = (format_name = 'RAW.UTILS.CSV_FORMAT')
pattern = '.*/members[.]csv.*';

copy into RAW.MEDICOVER_CORE.POLICIES
  (policy_id, member_id, plan_level, annual_limit_gbp, excess_gbp, start_date, end_date, policy_status, _file_name)
from (select $1, $2, $3, $4, $5, $6, $7, $8, metadata$filename
      from @RAW.UTILS.LANDING/core/)
file_format = (format_name = 'RAW.UTILS.CSV_FORMAT')
pattern = '.*/policies[.]csv.*';

copy into RAW.MEDICOVER_CORE.PROVIDERS
  (provider_id, provider_name, region, bordereau_format, date_format, amount_unit, contract_start_date, _file_name)
from (select $1, $2, $3, $4, $5, $6, $7, metadata$filename
      from @RAW.UTILS.LANDING/core/)
file_format = (format_name = 'RAW.UTILS.CSV_FORMAT')
pattern = '.*/providers[.]csv.*';

copy into RAW.MEDICOVER_CORE.PRE_AUTHORISATIONS
  (auth_id, member_id, policy_id, provider_id, procedure_code, diagnosis_code, approved_amount_gbp, requested_date, approved_date, valid_until, auth_status, _file_name)
from (select $1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, metadata$filename
      from @RAW.UTILS.LANDING/core/)
file_format = (format_name = 'RAW.UTILS.CSV_FORMAT')
pattern = '.*/pre_authorisations[.]csv.*';

copy into RAW.MEDICOVER_CORE.PAYMENTS_LEDGER
  (payment_id, claim_reference, provider_id, member_id, auth_id, amount_paid_gbp, payment_date, payment_type, bordereau_period, _file_name)
from (select $1, $2, $3, $4, $5, $6, $7, $8, $9, metadata$filename
      from @RAW.UTILS.LANDING/core/)
file_format = (format_name = 'RAW.UTILS.CSV_FORMAT')
pattern = '.*/payments_ledger[.]csv.*';

copy into RAW.MEDICOVER_CORE.REF_PROCEDURE_CODES
  (procedure_code, description, specialty, typical_min_cost_gbp, typical_max_cost_gbp, _file_name)
from (select $1, $2, $3, $4, $5, metadata$filename
      from @RAW.UTILS.LANDING/core/)
file_format = (format_name = 'RAW.UTILS.CSV_FORMAT')
pattern = '.*/ref_procedure_codes[.]csv.*';

copy into RAW.MEDICOVER_CORE.REF_DIAGNOSIS_CODES
  (diagnosis_code, description, _file_name)
from (select $1, $2, metadata$filename
      from @RAW.UTILS.LANDING/core/)
file_format = (format_name = 'RAW.UTILS.CSV_FORMAT')
pattern = '.*/ref_diagnosis_codes[.]csv.*';

-- ---------- Bordereaux ----------
copy into RAW.PARTNER_BORDEREAUX.BORDEREAU_MANIFEST
  (file_path, provider_id, bordereau_period, received_date, file_format, row_count, _file_name)
from (select $1, $2, $3, $4, $5, $6, metadata$filename
      from @RAW.UTILS.LANDING/core/)
file_format = (format_name = 'RAW.UTILS.CSV_FORMAT')
pattern = '.*/bordereau_manifest[.]csv.*';

copy into RAW.PARTNER_BORDEREAUX.HOSPITAL_A_CLAIMS
  (claim_id, member_no, patient_surname, patient_dob, pre_auth_ref, procedure_code, diagnosis_code, treatment_date, claim_amount, _file_name)
from (select $1, $2, $3, $4, $5, $6, $7, $8, $9, metadata$filename
      from @RAW.UTILS.LANDING/hospital_a/)
file_format = (format_name = 'RAW.UTILS.CSV_FORMAT');

copy into RAW.PARTNER_BORDEREAUX.HOSPITAL_B_CLAIMS
  (raw_json, _file_name)
from (select $1, metadata$filename
      from @RAW.UTILS.LANDING/hospital_b/)
file_format = (format_name = 'RAW.UTILS.JSON_FORMAT');

copy into RAW.PARTNER_BORDEREAUX.HOSPITAL_C_CLAIMS
  (claim_ref, member_id, surname, dob, auth_ref, proc_code, diag_code, treatment_date, amount_gbp, _file_name)
from (select $1, $2, $3, $4, $5, $6, $7, $8, $9, metadata$filename
      from @RAW.UTILS.LANDING/hospital_c/)
file_format = (format_name = 'RAW.UTILS.CSV_FORMAT');

-- Quick check. Expect 12 files per hospital; claim lines A 1,254, B 1,076, C 745
-- with the default seed.
select 'hospital_a' as src, count(*) as claim_lines from RAW.PARTNER_BORDEREAUX.HOSPITAL_A_CLAIMS
union all select 'hospital_b', sum(array_size(raw_json:claims)) from RAW.PARTNER_BORDEREAUX.HOSPITAL_B_CLAIMS
union all select 'hospital_c', count(*) from RAW.PARTNER_BORDEREAUX.HOSPITAL_C_CLAIMS;
