# Data dictionary

MediCover UK is a fictional private health insurer. Every month, three partner
hospital groups send a claims file (a **bordereau**). Before finance pays,
each claim is reconciled against MediCover's own records: members, policies,
pre-authorisations and the payments ledger.

All data is synthetic, produced by `data_generator/generate.py` with a fixed
random seed. Names and postcodes come from Faker. Procedure and diagnosis codes
follow OPCS-4 and ICD-10 formats but are an illustrative seed list.

**Conventions**

- Raw files land in `data/raw/`, then load into Snowflake `RAW` tables where every column is `varchar` (see `snowflake/02_raw_tables.sql`). Typing happens in dbt staging.
- Dates in MediCover's own tables are ISO `yyyy-mm-dd`.
- Money in MediCover's own tables is GBP with two decimals (`decimal(12,2)` once typed).
- The reconciliation year is calendar 2025. The ledger extract is as at 2025-12-31,
  so the December bordereaux are the current, unpaid run.

## Entity relationships

```mermaid
erDiagram
    MEMBERS ||--|{ POLICIES : holds
    MEMBERS ||--o{ PRE_AUTHORISATIONS : "is approved for"
    POLICIES ||--o{ PRE_AUTHORISATIONS : covers
    PROVIDERS ||--o{ PRE_AUTHORISATIONS : "will treat under"
    PROVIDERS ||--o{ BORDEREAU_CLAIMS : sends
    PRE_AUTHORISATIONS ||--o{ BORDEREAU_CLAIMS : "is referenced by"
    REF_PROCEDURE_CODES ||--o{ PRE_AUTHORISATIONS : "procedure_code"
    REF_DIAGNOSIS_CODES ||--o{ PRE_AUTHORISATIONS : "diagnosis_code"
    BORDEREAU_CLAIMS ||--o| PAYMENTS_LEDGER : "is paid by"
    BORDEREAU_MANIFEST ||--|{ BORDEREAU_CLAIMS : "lists the file of"
```

## File inventory

| File | Grain | Rows | Source system (fictional) |
|---|---|---:|---|
| `members.csv` | one row per member | 2,000 | Membership system |
| `policies.csv` | one row per annual policy period | 3,624 | Policy admin system |
| `providers.csv` | one row per hospital group | 3 | Provider contracts |
| `pre_authorisations.csv` | one row per pre-auth request | 3,330 | Clinical authorisation system |
| `payments_ledger.csv` | one row per payment | 2,582 | Finance ledger |
| `ref_procedure_codes.csv` | one row per procedure code | 30 | Reference data (dbt seed later) |
| `ref_diagnosis_codes.csv` | one row per diagnosis code | 27 | Reference data (dbt seed later) |
| `bordereau_manifest.csv` | one row per bordereau file received | 36 | File landing log |
| `bordereaux/hospital_a/*.csv` | one row per claim line | 1,254 | Ashdown Vale Hospitals |
| `bordereaux/hospital_b/*.json` | one object per claim line | 1,076 | Meridian Bay Health |
| `bordereaux/hospital_c/*.csv` | one row per claim line | 745 | Thornfield Clinics Group |
| `../injected_errors.csv` | one row per deliberately broken claim line | 204 | Answer key (not a source) |

Row counts are for the default settings (seed 42, 2,000 members).
`injected_errors.csv` sits in `data/`, not `data/raw/`, so it can never be
loaded by mistake as a source table.

## MediCover's own records

### members

| Column | Type | Nullable | Description |
|---|---|---|---|
| `member_id` | varchar | no | Primary key, e.g. `MC100001` |
| `first_name` | varchar | no | Given name |
| `last_name` | varchar | no | Family name. Hospitals send this as the patient surname |
| `sex` | varchar(1) | no | `F` or `M` |
| `date_of_birth` | date | no | Members are aged 18 to 85 at 2025-12-31 |
| `postcode` | varchar | no | UK postcode |
| `join_date` | date | no | Date the member first joined MediCover |

### policies

One member has one or two rows: the policy period that was live at the start of
2025, plus its renewal if the member renewed. New joiners have one row starting
in 2025. Periods for a member are back to back with no gaps.

| Column | Type | Nullable | Description |
|---|---|---|---|
| `policy_id` | varchar | no | Primary key, e.g. `POL0000001` |
| `member_id` | varchar | no | FK to `members` |
| `plan_level` | varchar | no | `Essential`, `Standard` or `Premier`. About 10% of renewals change level, which feeds the SCD2 snapshot in Step 5 |
| `annual_limit_gbp` | integer | no | 25,000 / 50,000 / 100,000 by plan level |
| `excess_gbp` | integer | no | 0, 100, 250 or 500 |
| `start_date` | date | no | First day of cover |
| `end_date` | date | no | Last day of cover (start + 1 year - 1 day) |
| `policy_status` | varchar | no | As at 2025-12-31: `Active`, `Expired` (renewed into a newer row) or `Lapsed` (not renewed) |

### providers

| Column | Type | Nullable | Description |
|---|---|---|---|
| `provider_id` | varchar | no | Primary key: `PRV001` (Hospital A), `PRV002` (B), `PRV003` (C) |
| `provider_name` | varchar | no | Hospital group name |
| `region` | varchar | no | NHS England style region |
| `bordereau_format` | varchar | no | `csv` or `json` |
| `date_format` | varchar | no | Date format used in their bordereau |
| `amount_unit` | varchar | no | `GBP` or `pence` |
| `contract_start_date` | date | no | Start of the provider contract |

### pre_authorisations

A pre-auth is MediCover's approval, before treatment, for one procedure at one
provider up to an approved amount. Hospitals quote the `auth_id` on each claim.

| Column | Type | Nullable | Description |
|---|---|---|---|
| `auth_id` | varchar | no | Primary key, e.g. `PA0001234`. Gaps in the sequence are voided requests |
| `member_id` | varchar | no | FK to `members` |
| `policy_id` | varchar | no | FK to `policies`: the policy expected to cover the treatment |
| `provider_id` | varchar | no | FK to `providers` |
| `procedure_code` | varchar | no | FK to `ref_procedure_codes` |
| `diagnosis_code` | varchar | no | FK to `ref_diagnosis_codes` |
| `approved_amount_gbp` | decimal(12,2) | yes | Ceiling for the claim. Null when declined |
| `requested_date` | date | no | Date the hospital asked |
| `approved_date` | date | no | Date MediCover decided |
| `valid_until` | date | yes | `approved_date` + 90 days. Null when declined |
| `auth_status` | varchar | no | `Approved` or `Declined`. Only approved pre-auths can be matched. About 8% of approved pre-auths are never claimed |

### payments_ledger

What MediCover has already paid. Clean claims from the January to November
bordereaux are paid 7 to 21 days after the file arrives. December is unpaid.

| Column | Type | Nullable | Description |
|---|---|---|---|
| `payment_id` | varchar | no | Primary key, e.g. `PAY00000001` |
| `claim_reference` | varchar | no | The hospital's claim reference (`claim_id` / `claim_ref`) |
| `provider_id` | varchar | no | FK to `providers`. Claim references are only unique within a provider |
| `member_id` | varchar | no | FK to `members` |
| `auth_id` | varchar | no | FK to `pre_authorisations` |
| `amount_paid_gbp` | decimal(12,2) | no | Amount paid |
| `payment_date` | date | no | Date the payment left MediCover |
| `payment_type` | varchar | no | `Bordereau settlement` (normal monthly cycle) or `Manual out-of-cycle` (paid ad hoc, outside the bordereau) |
| `bordereau_period` | varchar(7) | yes | `yyyy-mm` of the bordereau that was settled. Null for out-of-cycle payments |

### ref_procedure_codes

| Column | Type | Nullable | Description |
|---|---|---|---|
| `procedure_code` | varchar | no | Primary key, OPCS-4 style, e.g. `W37.1` (hip replacement) |
| `description` | varchar | no | Short description |
| `specialty` | varchar | no | Clinical specialty |
| `typical_min_cost_gbp` | integer | no | Lower end of the price band |
| `typical_max_cost_gbp` | integer | no | Upper end of the price band |

### ref_diagnosis_codes

| Column | Type | Nullable | Description |
|---|---|---|---|
| `diagnosis_code` | varchar | no | Primary key, ICD-10, e.g. `M16.1`. Some are 3 characters (`N40`, `R31`) |
| `description` | varchar | no | Short description |

### bordereau_manifest

The landing log: one row per file received. `received_date` is what decides
whether a ledger payment came *before* the file (the `already_paid` rule).

| Column | Type | Nullable | Description |
|---|---|---|---|
| `file_path` | varchar | no | Path relative to `data/raw/` |
| `provider_id` | varchar | no | FK to `providers` |
| `bordereau_period` | varchar(7) | no | `yyyy-mm` the file covers |
| `received_date` | date | no | 3rd to 7th of the following month |
| `file_format` | varchar | no | `csv` or `json` |
| `row_count` | integer | no | Claim lines in the file, duplicates included |

## The three bordereaux

Each hospital sends one file a month. A claim is billed in the month of
treatment, or the month after (about 25% of claims), so `treatment_date` can
fall before the bordereau period.

### Hospital A: Ashdown Vale Hospitals (`PRV001`)

`bordereaux/hospital_a/AVH_bordereau_yyyy-mm.csv`. CSV, PascalCase headers,
dates as `dd/mm/yyyy`, amounts in pounds. Clean apart from the injected errors.

| Column | Raw type | Example | Notes |
|---|---|---|---|
| `ClaimID` | text | `AVH-25-000123` | Hospital claim reference |
| `MemberNo` | text | `MC100427` | Empty string when missing |
| `PatientSurname` | text | `Wells` | |
| `PatientDOB` | text | `16/02/1993` | `dd/mm/yyyy` |
| `PreAuthRef` | text | `PA0000310` | Empty string when missing |
| `ProcedureCode` | text | `T20.1` | |
| `DiagnosisCode` | text | `K40.9` | |
| `TreatmentDate` | text | `03/02/2025` | `dd/mm/yyyy` |
| `ClaimAmount` | text | `3795.83` | Pounds |

### Hospital B: Meridian Bay Health (`PRV002`)

`bordereaux/hospital_b/MBH_bordereau_yyyy-mm.json`. One JSON document per
month with a header and a nested `claims` array. ISO dates, amounts in
**integer pence**.

```json
{
  "provider": {"code": "PRV002", "name": "Meridian Bay Health"},
  "bordereauPeriod": "2025-05",
  "generatedAt": "2025-06-03T06:30:00Z",
  "currency": "GBP",
  "amountUnit": "pence",
  "claimCount": 92,
  "claims": [
    {
      "claimId": "MBH00000308",
      "patient": {"memberId": "MC100082", "surname": "Stokes", "dateOfBirth": "1980-06-04"},
      "authorisationRef": "PA0000820",
      "procedure": {"opcsCode": "Q07.4"},
      "diagnosis": {"icd10Code": "D25.9"},
      "treatmentDate": "2025-04-02",
      "amountPence": 722705
    }
  ]
}
```

| JSON path | Raw type | Notes |
|---|---|---|
| `claims[].claimId` | string | Hospital claim reference |
| `claims[].patient.memberId` | string / null | `null` when missing |
| `claims[].patient.surname` | string | |
| `claims[].patient.dateOfBirth` | string | ISO date |
| `claims[].authorisationRef` | string / null | `null` when missing |
| `claims[].procedure.opcsCode` | string | |
| `claims[].diagnosis.icd10Code` | string | |
| `claims[].treatmentDate` | string | ISO date |
| `claims[].amountPence` | integer | Divide by 100 for GBP |

### Hospital C: Thornfield Clinics Group (`PRV003`)

`bordereaux/hospital_c/TCG_bordereau_yyyy-mm.csv`. CSV with every field quoted,
snake_case headers, `claim_ref` instead of `claim_id`, stray leading and
trailing spaces, and codes in mixed case (`w37.1`, `M16.1 `, `k40.9`).

| Column | Raw type | Example | Notes |
|---|---|---|---|
| `claim_ref` | text | `"  TCG/2025/00125   "` | Trim |
| `member_id` | text | `"  MC101419  "` | Whitespace only (`"   "`) when missing |
| `surname` | text | `" O'BRIEN "` | Upper case, trim |
| `dob` | text | `"1971-09-04"` | ISO date |
| `auth_ref` | text | `"  PA0000309  "` | Trim; empty when missing |
| `proc_code` | text | `" w87.1  "` | Trim and upper-case |
| `diag_code` | text | `"k63.5"` | Trim and upper-case |
| `treatment_date` | text | `"2025-02-06"` | ISO date |
| `amount_gbp` | text | `" 992.04  "` | Trim, pounds |

### Target: standardised claim line (Step 2 staging output)

All three `stg_partner_bordereaux__hospital_*_claims` models end with these
columns in this order, so Step 3 can union them. Hospital A's Snowflake RAW
table snake-cases its headers (`ClaimID` becomes `claim_id`, `MemberNo`
becomes `member_no`, and so on); B and C keep the names shown above.

| Column | Type | Hospital A (RAW column) | Hospital B (`raw_json:claims` element) | Hospital C (RAW column) |
|---|---|---|---|---|
| `claim_id` | varchar | `trim(claim_id)` | `claimId` | `trim(claim_ref)` |
| `provider_id` | varchar | constant `PRV001` | file header `provider.code` | constant `PRV003` |
| `member_id` | varchar | `nullif(trim(member_no), '')` | `patient.memberId` | `nullif(trim(member_id), '')` |
| `auth_id` | varchar | `nullif(trim(pre_auth_ref), '')` | `authorisationRef` | `nullif(trim(auth_ref), '')` |
| `patient_surname` | varchar | `upper(trim(patient_surname))` | `upper(patient.surname)` | `upper(trim(surname))` |
| `patient_dob` | date | parse `DD/MM/YYYY` | cast ISO | cast ISO |
| `procedure_code` | varchar | `upper(trim(procedure_code))` | `procedure.opcsCode` | `upper(trim(proc_code))` |
| `diagnosis_code` | varchar | `upper(trim(diagnosis_code))` | `diagnosis.icd10Code` | `upper(trim(diag_code))` |
| `treatment_date` | date | parse `DD/MM/YYYY` | cast ISO | cast ISO |
| `claim_amount_gbp` | number(12,2) | `try_to_number(claim_amount)` | `amountPence / 100` | `try_to_number(trim(amount_gbp))` |
| `treatment_date_raw` | varchar | as sent | as sent | as sent |
| `claim_amount_raw` | varchar | as sent | as sent (pence) | as sent |
| `bordereau_period` | varchar(7) | from file name | file header `bordereauPeriod` | from file name |
| `source_file` | varchar | `_file_name` | `_file_name` | `_file_name` |
| `loaded_at` | timestamp | `_loaded_at` | `_loaded_at` | `_loaded_at` |

## Injected errors (the answer key)

`data/injected_errors.csv` lists every claim line broken on purpose: 204 of
3,075 lines (6.63%). Each broken line has exactly **one** defect, so each one
should be caught by one check. `data_generator/verify.py` re-detects all 204
from the raw files with no false positives.

| `error_type` | Count | How it was made | Check that should catch it |
|---|---:|---|---|
| `duplicate_exact` | 30 | A clean line copied into the same file, byte for byte | Exact row duplicate within a file |
| `duplicate_new_ref` | 24 | A clean line resent under a new claim reference, in the same or next month's file | Same member, provider, procedure, treatment date and amount under two references |
| `missing_member_id` | 24 | `member_id` blanked. Surname and DOB are still there, so the member can be recovered | `not_null` on `member_id` |
| `invalid_procedure_code` | 27 | Code swapped for one not in the reference list (e.g. `W99.9`, `H2O.1` with a letter O) | `relationships` to `ref_procedure_codes` |
| `amount_exceeds_preauth` | 36 | Claimed amount set 8% to 50% above the approved amount | Claimed amount <= approved amount |
| `outside_policy_dates` | 21 | Treatment after the member's policy lapsed (pre-auth was approved while cover was live) | Treatment date inside a policy period |
| `no_matching_preauth` | 24 | Pre-auth removed; the claim quotes a blank or non-existent reference | `relationships` to approved `pre_authorisations` |
| `already_paid` | 18 | Paid manually out of cycle, then billed again in the bordereau | No ledger payment dated before the file's `received_date` |

For duplicates, the *copy* is the error and the original is a clean line that
is paid as normal. `related_claim_reference` points from the copy to the original.

| Column | Description |
|---|---|
| `error_id` | `ERR0001`... |
| `error_type` | One of the eight types above |
| `provider_id` | Hospital that sent the line |
| `source_file` | Bordereau file, relative to `data/raw/` |
| `bordereau_period` | `yyyy-mm` |
| `claim_reference` | Claim reference as sent (trimmed) |
| `related_claim_reference` | For duplicates, the original line's reference |
| `auth_reference` | Pre-auth reference on the line, blank if none |
| `true_member_id` | The real member, even when the line left it blank |
| `error_detail` | Plain-English description of this instance |
| `expected_check` | The rule that should flag it |

**Format noise is not an error.** Hospital C's spaces and mixed-case codes,
Hospital B's pence, and Hospital A's `dd/mm/yyyy` dates are fixed in staging.
They are not in the answer key, and a good pipeline should not flag them.
