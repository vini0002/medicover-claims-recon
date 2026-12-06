# MediCover UK: claims reconciliation with dbt

MediCover UK is a fictional private health insurer. Each month, three partner
hospital groups send a claims file (a *bordereau*), each in its own format.
Before finance pays anything, every claim is checked against MediCover's own
records (members, policies, pre-authorisations and the payments ledger), and
anything that fails goes into an exceptions report.

This project builds that reconciliation with **dbt Core**, using synthetic data
with known, logged errors, so the tests can be shown to catch every one of them.

## Warehouses

The same dbt project runs on two targets, chosen with `--target`:

| Target | Use | Notes |
|---|---|---|
| `dev` (DuckDB) | Local development and CI | Free, no account needed, reads `data/raw` directly |
| `snowflake` | Cloud warehouse | Raw files loaded into a `RAW` schema; credentials from environment variables, never committed |

Models stick to SQL that works on both, and the few differences (JSON
flattening, date parsing) go through dbt macros with adapter dispatch.

## Status

| Step | What | Status |
|---|---|---|
| 1 | Design and fake data: generator with injected errors, data dictionary | Done |
| 2 | dbt setup and staging: load and standardise the three hospital formats | |
| 3 | Intermediate models: combine, de-duplicate, match to pre-auths and payments | |
| 4 | Tests and data quality: generic, singular and dbt-expectations tests, warn/error levels, stored failures | |
| 5 | Marts: claims fact, member and provider dims, SCD2 policy snapshot, incremental loads, exceptions mart | |
| 6 | CI/CD, docs and dashboard: GitHub Actions, dbt docs site, exposure, Power BI report | |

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
    raw/                 generated source files (what dbt will read)
    injected_errors.csv  answer key: every deliberately broken claim line
  dbt_project/           dbt project (Step 2 onwards)
  docs/
    data_dictionary.md   every table and column, plus an ER diagram
```

## The data

- 2,000 members, 3,624 policy periods, 3,330 pre-authorisations, 2,582 ledger payments
- 36 bordereaux (3 hospitals x 12 months of 2025) holding 3,075 claim lines
- 204 lines (6.63%) broken on purpose, in eight known ways

| Hospital | Format | Quirks |
|---|---|---|
| A: Ashdown Vale Hospitals | CSV | `dd/mm/yyyy` dates, amounts in pounds |
| B: Meridian Bay Health | nested JSON | ISO dates, amounts in pence |
| C: Thornfield Clinics Group | CSV | `claim_ref` instead of `claim_id`, stray spaces, mixed-case codes |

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

## Running the generator

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r data_generator/requirements.txt

python data_generator/generate.py   # writes data/raw and data/injected_errors.csv
python data_generator/verify.py     # proves the answer key matches the data
```

The seed is fixed (`SEED = 42` in `config.py`) and Faker is pinned, so two
runs produce byte-identical files. `generate.py --seed 7 --members 500` makes
a different data set; it stops with an error if the error rate leaves the
5-8% band.

`verify.py` reads only the raw files, standardises the three formats with
plain Python, applies one rule per error type and compares the result with the
answer key:

```
error_type                 injected detected
already_paid                     18       18
amount_exceeds_preauth           36       36
duplicate_exact                  30       30
duplicate_new_ref                24       24
invalid_procedure_code           27       27
missing_member_id                24       24
no_matching_preauth              24       24
outside_policy_dates             21       21

rows 3,075, injected errors 204, rate 6.63%
missed 0, false positives 0
PASS: injected_errors.csv matches the data exactly
```

In Step 4 the same proof is rebuilt in dbt: the tests' stored failures are
joined to `injected_errors.csv` to show every injected error is caught and
nothing clean is flagged.

## Design notes

- **Amounts are integer pence inside the generator**, so no float rounding can
  push a clean claim over its pre-auth by a penny.
- **The answer key lives outside `data/raw/`**, so it can't be loaded as a
  source by accident.
- **Format noise is not an error.** Hospital C's spaces and mixed case are
  fixed in staging and are deliberately absent from the answer key.
- **"Already paid" is decided by dates.** A ledger payment only counts if it
  was made before the bordereau's `received_date` (from
  `bordereau_manifest.csv`), so a normal settlement of the same claim made
  after the file arrived is not flagged.
- **Policies change plan level at renewal for about 10% of members**, which
  gives the SCD2 snapshot in Step 5 something real to track.
