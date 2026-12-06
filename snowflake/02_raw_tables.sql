-- =====================================================================
-- 02_raw_tables.sql
-- File formats, stage and RAW tables.
--
-- Rule: RAW tables store every column as VARCHAR.
-- Hospital files are messy (bad dates, text in amount fields). If RAW used
-- strict types, the load would fail and the bad rows would never reach
-- the exceptions report. Casting happens later, in dbt staging models.
--
-- Column names and order match the generated files exactly
-- (see docs/data_dictionary.md), because COPY INTO loads CSVs by position.
-- =====================================================================

use role LOADER;
use warehouse LOADING_WH;

-- ---------- File formats and stage ----------
create or replace file format RAW.UTILS.CSV_FORMAT
  type = csv
  skip_header = 1
  field_optionally_enclosed_by = '"'
  empty_field_as_null = true
  null_if = ('', 'NULL', 'null');

-- Hospital B sends one JSON document per month (a header plus a "claims"
-- array), so each file loads as one VARIANT row. dbt flattens the array.
create or replace file format RAW.UTILS.JSON_FORMAT
  type = json
  strip_outer_array = false;

create stage if not exists RAW.UTILS.LANDING
  comment = 'Landing area. Subfolders: core/, hospital_a/, hospital_b/, hospital_c/';

-- ---------- Insurer's own systems ----------
create table if not exists RAW.MEDICOVER_CORE.MEMBERS (
  member_id      varchar,
  first_name     varchar,
  last_name      varchar,
  sex            varchar,
  date_of_birth  varchar,
  postcode       varchar,
  join_date      varchar,
  _file_name     varchar,
  _loaded_at     timestamp_ltz default current_timestamp()
);

create table if not exists RAW.MEDICOVER_CORE.POLICIES (
  policy_id         varchar,
  member_id         varchar,
  plan_level        varchar,
  annual_limit_gbp  varchar,
  excess_gbp        varchar,
  start_date        varchar,
  end_date          varchar,
  policy_status     varchar,
  _file_name        varchar,
  _loaded_at        timestamp_ltz default current_timestamp()
);

create table if not exists RAW.MEDICOVER_CORE.PROVIDERS (
  provider_id          varchar,
  provider_name        varchar,
  region               varchar,
  bordereau_format     varchar,
  date_format          varchar,
  amount_unit          varchar,
  contract_start_date  varchar,
  _file_name           varchar,
  _loaded_at           timestamp_ltz default current_timestamp()
);

create table if not exists RAW.MEDICOVER_CORE.PRE_AUTHORISATIONS (
  auth_id              varchar,
  member_id            varchar,
  policy_id            varchar,
  provider_id          varchar,
  procedure_code       varchar,
  diagnosis_code       varchar,
  approved_amount_gbp  varchar,
  requested_date       varchar,
  approved_date        varchar,
  valid_until          varchar,
  auth_status          varchar,
  _file_name           varchar,
  _loaded_at           timestamp_ltz default current_timestamp()
);

create table if not exists RAW.MEDICOVER_CORE.PAYMENTS_LEDGER (
  payment_id        varchar,
  claim_reference   varchar,
  provider_id       varchar,
  member_id         varchar,
  auth_id           varchar,
  amount_paid_gbp   varchar,
  payment_date      varchar,
  payment_type      varchar,
  bordereau_period  varchar,
  _file_name        varchar,
  _loaded_at        timestamp_ltz default current_timestamp()
);

create table if not exists RAW.MEDICOVER_CORE.REF_PROCEDURE_CODES (
  procedure_code        varchar,
  description           varchar,
  specialty             varchar,
  typical_min_cost_gbp  varchar,
  typical_max_cost_gbp  varchar,
  _file_name            varchar,
  _loaded_at            timestamp_ltz default current_timestamp()
);

create table if not exists RAW.MEDICOVER_CORE.REF_DIAGNOSIS_CODES (
  diagnosis_code  varchar,
  description     varchar,
  _file_name      varchar,
  _loaded_at      timestamp_ltz default current_timestamp()
);

-- ---------- Partner bordereaux ----------
-- File landing log: one row per bordereau received, with its received date.
create table if not exists RAW.PARTNER_BORDEREAUX.BORDEREAU_MANIFEST (
  file_path         varchar,
  provider_id       varchar,
  bordereau_period  varchar,
  received_date     varchar,
  file_format       varchar,
  row_count         varchar,
  _file_name        varchar,
  _loaded_at        timestamp_ltz default current_timestamp()
);

-- Hospital A: CSV, dd/mm/yyyy dates, amounts in pounds
create table if not exists RAW.PARTNER_BORDEREAUX.HOSPITAL_A_CLAIMS (
  claim_id         varchar,
  member_no        varchar,
  patient_surname  varchar,
  patient_dob      varchar,
  pre_auth_ref     varchar,
  procedure_code   varchar,
  diagnosis_code   varchar,
  treatment_date   varchar,
  claim_amount     varchar,
  _file_name       varchar,
  _loaded_at       timestamp_ltz default current_timestamp()
);

-- Hospital B: JSON, ISO dates, amounts in pence.
-- One VARIANT row per monthly file; dbt flattens raw_json:claims in staging.
create table if not exists RAW.PARTNER_BORDEREAUX.HOSPITAL_B_CLAIMS (
  raw_json    variant,
  _file_name  varchar,
  _loaded_at  timestamp_ltz default current_timestamp()
);

-- Hospital C: CSV, own column names, extra spaces, mixed-case codes.
-- No trimming here: RAW keeps the values exactly as sent.
create table if not exists RAW.PARTNER_BORDEREAUX.HOSPITAL_C_CLAIMS (
  claim_ref       varchar,
  member_id       varchar,
  surname         varchar,
  dob             varchar,
  auth_ref        varchar,
  proc_code       varchar,
  diag_code       varchar,
  treatment_date  varchar,
  amount_gbp      varchar,
  _file_name      varchar,
  _loaded_at      timestamp_ltz default current_timestamp()
);
