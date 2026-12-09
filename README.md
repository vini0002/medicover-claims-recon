# MediCover UK: claims reconciliation (dbt + Snowflake)

MediCover UK is a fictional private health insurer. Every month, three partner
hospital groups send a claims file (a *bordereau*), each in its own format.
Before finance pays anything, every claim is checked against MediCover's own
records (members, policies, pre-authorisations and the payments ledger), and
anything that fails goes into an exceptions report.

The pipeline runs on **dbt Core and Snowflake**, using synthetic data with
known, logged errors, so the tests can be shown to catch every one of them.

## Status

| Step | What | Status |
|---|---|---|
| 1 | Design and fake data: generator with injected errors, data dictionary | Done |
| 2 | Snowflake setup, sources and staging for the three hospital formats and core tables | Done |
| 3 | Intermediate: union, de-duplicate, match to pre-auths and payments | Done (built on Snowflake) |
| 4 | Tests: prove every row in `injected_errors.csv` is caught | Written; first build on Snowflake pending |
| 5 | Marts: claims fact, member and provider dims, SCD2 policy snapshot, incremental monthly load, exceptions mart | |
| 6 | CI/CD, dbt docs, exposure to Power BI, final README | |

## Architecture

```
Python generator -> data/raw/*.csv, data/raw/bordereaux/**/*.csv|json
      |
      v  PUT + COPY INTO
Snowflake RAW (all VARCHAR, plus file name and load time)
      |
      v  dbt
ANALYTICS.STAGING        cleaned, typed, renamed (views)
ANALYTICS.INTERMEDIATE   unioned claims, de-duplicated, matched
ANALYTICS.MARTS          fct_claims, dims, mart_reconciliation_exceptions
      |
      v
Power BI / Fabric (REPORTER role)
```

## Repository layout

```
medicover-claims-recon/
  data_generator/        Python generator and its self-check
    config.py            every tunable number (seed, volumes, error rates)
    reference_data.py    30 OPCS-4 style procedures, ICD-10 diagnoses
    bordereau_writers.py the three hospital file formats
    generate.py          builds the data set and the answer key
    verify.py            re-detects every injected error from the raw files
  data/
    raw/                 generated source files (what Snowflake loads)
    injected_errors.csv  answer key: every deliberately broken claim line
  snowflake/             warehouses, roles, RAW tables, load script
  dbt_project/           sources, staging models, tests, schema macro
  docs/
    data_dictionary.md   every table and column, plus an ER diagram
  .github/workflows/     CI: generator check now, dbt build once Snowflake CI is set up
```

## The data

- 2,000 members, 3,624 policy periods, 3,330 pre-authorisations, 2,582 ledger payments
- 36 bordereaux (3 hospitals x 12 months of 2025) holding 3,075 claim lines
- 204 lines (6.63%) broken on purpose, in eight known ways

| Hospital | Format | Quirks |
|---|---|---|
| A: Ashdown Vale Hospitals (`PRV001`) | CSV | `dd/mm/yyyy` dates, amounts in pounds |
| B: Meridian Bay Health (`PRV002`) | JSON, one document per month | ISO dates, amounts in pence, claims nested in a `claims` array |
| C: Thornfield Clinics Group (`PRV003`) | CSV, every field quoted | `claim_ref` instead of `claim_id`, stray spaces, mixed-case codes |

| Injected error | Lines |
|---|---:|
| Exact duplicate in the same file | 30 |
| Same claim resent under a new reference | 24 |
| Missing member ID | 24 |
| Invalid procedure code | 27 |
| Claimed amount above the approved pre-auth | 36 |
| Treatment after the policy lapsed | 21 |
| No matching pre-auth | 24 |
| Already paid (out of cycle) before being billed | 18 |

Each broken line has exactly one defect, so every row in
`data/injected_errors.csv` maps to one check. See
[docs/data_dictionary.md](docs/data_dictionary.md) for every column and the
rules behind each error.

## Setup

### 1. Generate the data

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r data_generator/requirements.txt

python data_generator/generate.py   # writes data/raw and data/injected_errors.csv
python data_generator/verify.py     # proves the answer key matches the data
```

The seed is fixed (`SEED = 42` in `config.py`) and Faker is pinned, so every
run produces byte-identical files, and the committed `data/` folder matches
what you generate. `verify.py` reads only the raw files, applies one plain rule
per error type and compares the result with the answer key:

```
rows 3,075, injected errors 204, rate 6.63%
missed 0, false positives 0
PASS: injected_errors.csv matches the data exactly
```

### 2. Snowflake

1. Create a Snowflake trial account (pick AWS, region London `eu-west-2`).
2. Run `snowflake/01_setup.sql` in a Snowsight worksheet. Replace `<YOUR_USERNAME>` first. Leave the CI user part until Step 6.
3. Run `snowflake/02_raw_tables.sql`.
4. Upload and load: follow `snowflake/03_load.sql`. Its last query checks the row counts (A 1,254, B 1,076, C 745).

### 3. dbt

dbt signs in with a key pair. Browser sign-in needs SSO, which trial accounts
don't have, and password sign-in now needs MFA on every connection.

1. Make a key pair. On Windows, Git for Windows includes `openssl` in
   `C:\Program Files\Git\usr\bin\`.
   ```bash
   mkdir -p ~/.dbt
   openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out ~/.dbt/snowflake_dev_key.p8
   openssl pkey -in ~/.dbt/snowflake_dev_key.p8 -pubout -out ~/.dbt/snowflake_dev_key.pub
   ```
2. In Snowsight, attach the public key to your user. Paste the text between
   the `BEGIN` and `END` lines of the `.pub` file:
   ```sql
   use role ACCOUNTADMIN;
   alter user <YOUR_USERNAME> set rsa_public_key = 'MIIBIjANBgkq...';
   ```
3. Install dbt (Python 3.12 or 3.13) and connect:
   ```bash
   pip install dbt-snowflake
   cp dbt_project/profiles.yml.example ~/.dbt/profiles.yml
   export SNOWFLAKE_ACCOUNT=ORGNAME-ACCOUNTNAME SNOWFLAKE_USER=...
   export SNOWFLAKE_PRIVATE_KEY_PATH=~/.dbt/snowflake_dev_key.p8
   cd dbt_project
   dbt deps
   dbt debug
   dbt build --select stg_partner_bordereaux__hospital_a_claims
   ```
   To get the account identifier, run
   `select current_organization_name() || '-' || current_account_name();`.
   `SNOWFLAKE_USER` must be your **login name** (the `LOGIN_NAME` row of
   `desc user <name>`), which on trial accounts is often your email address.
   If it's wrong, Snowflake rejects the key with `JWT_TOKEN_INVALID_USER_IN_ISSUER`;
   `select system$get_login_failure_details('<error id>');` shows the reason
   for any failed sign-in.

The key files stay in `~/.dbt`, outside the repository. Never commit them.

Targets: `dev` (your own `DBT_<NAME>_*` schemas), `ci` (one schema per pull
request) and `prod` (clean `STAGING`, `INTERMEDIATE`, `MARTS` names). The
`generate_schema_name` macro handles the naming.

## Naming

| Layer | Prefix | Example |
|---|---|---|
| Staging | `stg_<source>__<table>` | `stg_partner_bordereaux__hospital_a_claims` |
| Intermediate | `int_<what>` | `int_claims_unioned`, `int_claims_matched` |
| Marts | `fct_` / `dim_` / `mart_` | `fct_claims`, `dim_member`, `mart_reconciliation_exceptions` |

## Step 2 checklist

Hospital A was the worked example; the rest follow the same pattern.

- [x] Snowflake setup, RAW tables and load script
- [x] `stg_partner_bordereaux__hospital_a_claims` with tests
- [x] `stg_partner_bordereaux__hospital_b_claims`: `lateral flatten(input => raw_json:claims)`, read fields like `value:claimId::varchar`, take `bordereauPeriod` and `provider.code` from the file header, parse ISO dates, divide pence by 100
- [x] `stg_partner_bordereaux__hospital_c_claims`: rename to the shared column names, trim spaces, upper-case codes
- [x] `stg_medicover_core__members`, `__policies`, `__providers`, `__pre_authorisations`, `__payments_ledger`, plus the two reference code tables and `bordereau_manifest`
- [x] Tests in a `.yml` file for each, using the severity rule in `_partner_bordereaux__models.yml`
- [x] `dbt build` runs clean (warnings are fine, errors are not)

All three hospital staging models must end with **the same columns in the same
order** (listed in the data dictionary). In Step 3, they get unioned.

## Step 3: intermediate models

| Model | What it does |
|---|---|
| `int_claims_unioned` | Stacks the three hospital staging models and adds each file's `received_date` from the manifest. `claim_line_id` is unique even for exact duplicate rows. |
| `int_claims_deduplicated` | Flags exact duplicates (same line twice in a file) and resubmissions (same member, provider, procedure, date and amount under a new reference). Flags, never deletes. |
| `int_claims_matched` | Joins members, the covering policy, approved pre-auths, the procedure code list and the payments ledger, and records one true/false flag per check plus `is_clean`. |

The singular test `tests/assert_every_bordereau_row_is_loaded.sql` reconciles
row counts per file against the manifest, so a lost or double-loaded file
fails the build.

Run against the generated data, the eight flags pick out exactly the 204
lines in `injected_errors.csv`, with no clean line flagged and no line
flagged twice.

## Step 4: proving the tests catch every planted error

The generator's answer key is also written to `dbt_project/seeds/injected_errors.csv`,
so dbt loads it as a seed and compares it with what the pipeline flagged.

| Piece | Type | What it does |
|---|---|---|
| `int_claim_exceptions` | model | One row per failed check per claim line, with the same error names as the answer key and a plain-English detail |
| `audit_injected_error_reconciliation` | model (table) | Planted vs flagged, per error type and claim reference |
| `audit_injected_error_coverage` | model (table) | One row per error type: injected, caught, missed, false positives, coverage % |
| `assert_every_injected_error_is_caught` | singular test, error | Fails on any planted error the pipeline missed |
| `assert_no_clean_claim_is_flagged` | singular test, error | Fails on any clean claim the pipeline flagged |
| `is_clean` on `int_claims_matched` | threshold test | Warns when any line fails a check; errors if more than 307 (10%) do, because then a feed is broken |
| `equal_rowcount`, `expect_column_pair_values_A_to_be_greater_than_B` | dbt_utils / dbt-expectations | No join fans out; nothing is billed before it was treated |

Every test stores its failing rows (`store_failures: true`), so a warning
can be opened as a table in Snowflake.

Expected coverage, checked offline against the generated data:

| Error type | Injected | Caught | Missed | False positives |
|---|---:|---:|---:|---:|
| already_paid | 18 | 18 | 0 | 0 |
| amount_exceeds_preauth | 36 | 36 | 0 | 0 |
| duplicate_exact | 30 | 30 | 0 | 0 |
| duplicate_new_ref | 24 | 24 | 0 | 0 |
| invalid_procedure_code | 27 | 27 | 0 | 0 |
| missing_member_id | 24 | 24 | 0 | 0 |
| no_matching_preauth | 24 | 24 | 0 | 0 |
| outside_policy_dates | 21 | 21 | 0 | 0 |
| **Total** | **204** | **204** | **0** | **0** |

## CI

`.github/workflows/dbt_ci.yml` has two jobs:

- **data-generator** runs on every push and pull request. It regenerates the
  data, runs `verify.py`, and fails if the committed `data/` folder no longer
  matches the generator.
- **dbt-build** runs `dbt build` against Snowflake in a per-PR schema. It stays
  skipped until the CI service user exists and the repository variable
  `SNOWFLAKE_CI_ENABLED` is set to `true` (Step 6).

## Design notes

- **RAW stores text only.** Bad dates or amounts would fail a typed load and
  never reach the exceptions report, so casting happens in staging with `try_`
  functions, and the raw value is kept alongside.
- **Severity has a rule.** `error` means the pipeline is broken; `warn` means a
  hospital sent bad data, which is expected and goes to the exceptions mart.
  Failed rows are stored either way.
- **Amounts are integer pence inside the generator**, so no float rounding can
  push a clean claim over its pre-auth by a penny.
- **The answer key lives outside `data/raw/`**, so it can't be loaded as a
  source by accident.
- **Format noise is not an error.** Hospital C's spaces and mixed case are
  fixed in staging and are deliberately absent from the answer key.
- **"Already paid" is decided by dates.** A ledger payment only counts if it
  was made before the bordereau's `received_date` (from
  `bordereau_manifest.csv`), so a normal settlement made after the file
  arrived is not flagged.
- **About 10% of policies change plan level at renewal**, which gives the SCD2
  snapshot in Step 5 something real to track.
