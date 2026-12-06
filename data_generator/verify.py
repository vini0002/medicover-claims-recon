"""Check the generated data against its own answer key.

Reads data/raw the way a consumer would (no access to generator internals),
standardises the three bordereau formats, runs one plain rule per error type,
and compares what it finds with data/injected_errors.csv.

It passes only when every injected error is found, no clean row is flagged,
and the error rate is inside the 5-8% target. This is a sanity check on the
generator; the real proof comes from the dbt tests in Step 4.

Usage:
    python data_generator/verify.py
"""

from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
RAW = DATA_DIR / "raw"
TARGET_RATE = (0.05, 0.08)


@dataclass(frozen=True)
class Row:
    source_file: str
    provider_id: str
    received_date: date
    signature: str  # the raw row, for exact-duplicate detection
    claim_ref: str
    member_id: str | None
    auth_ref: str | None
    procedure_code: str
    treatment_date: date
    amount_pence: int


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def clean(value: str | None) -> str | None:
    value = (value or "").strip()
    return value or None


def to_pence(amount: str) -> int:
    return int(Decimal(amount.strip()) * 100)


def load_bordereaux() -> list[Row]:
    rows = []
    for entry in read_csv(RAW / "bordereau_manifest.csv"):
        path = RAW / entry["file_path"]
        common = dict(
            source_file=entry["file_path"],
            provider_id=entry["provider_id"],
            received_date=date.fromisoformat(entry["received_date"]),
        )
        if path.parent.name == "hospital_a":
            for r in read_csv(path):
                rows.append(Row(
                    **common,
                    signature=repr(sorted(r.items())),
                    claim_ref=r["ClaimID"],
                    member_id=clean(r["MemberNo"]),
                    auth_ref=clean(r["PreAuthRef"]),
                    procedure_code=r["ProcedureCode"],
                    treatment_date=datetime.strptime(r["TreatmentDate"], "%d/%m/%Y").date(),
                    amount_pence=to_pence(r["ClaimAmount"]),
                ))
        elif path.parent.name == "hospital_b":
            for r in json.loads(path.read_text(encoding="utf-8"))["claims"]:
                rows.append(Row(
                    **common,
                    signature=json.dumps(r, sort_keys=True),
                    claim_ref=r["claimId"],
                    member_id=clean(r["patient"]["memberId"]),
                    auth_ref=clean(r["authorisationRef"]),
                    procedure_code=r["procedure"]["opcsCode"],
                    treatment_date=date.fromisoformat(r["treatmentDate"]),
                    amount_pence=r["amountPence"],
                ))
        else:
            for r in read_csv(path):
                rows.append(Row(
                    **common,
                    signature=repr(sorted(r.items())),
                    claim_ref=r["claim_ref"].strip(),
                    member_id=clean(r["member_id"]),
                    auth_ref=clean(r["auth_ref"]),
                    procedure_code=r["proc_code"].strip().upper(),
                    treatment_date=date.fromisoformat(r["treatment_date"]),
                    amount_pence=to_pence(r["amount_gbp"]),
                ))
    return rows


def detect(rows: list[Row]) -> Counter[tuple[str, str, str]]:
    procedures = {r["procedure_code"] for r in read_csv(RAW / "ref_procedure_codes.csv")}
    auths = {
        r["auth_id"]: to_pence(r["approved_amount_gbp"])
        for r in read_csv(RAW / "pre_authorisations.csv")
        if r["auth_status"] == "Approved"
    }
    policies: dict[str, list[tuple[date, date]]] = defaultdict(list)
    for p in read_csv(RAW / "policies.csv"):
        policies[p["member_id"]].append(
            (date.fromisoformat(p["start_date"]), date.fromisoformat(p["end_date"]))
        )
    paid: dict[tuple[str, str], list[date]] = defaultdict(list)
    for p in read_csv(RAW / "payments_ledger.csv"):
        paid[(p["provider_id"], p["claim_reference"])].append(date.fromisoformat(p["payment_date"]))

    found: Counter[tuple[str, str, str]] = Counter()

    def flag(error_type: str, row: Row) -> None:
        found[(error_type, row.source_file, row.claim_ref)] += 1

    seen_signatures: set[tuple[str, str]] = set()
    first_seen: dict[tuple, str] = {}
    ordered = sorted(rows, key=lambda r: (r.received_date, r.claim_ref))
    for row in ordered:
        key = (row.source_file, row.signature)
        if key in seen_signatures:
            flag("duplicate_exact", row)
            continue
        seen_signatures.add(key)

        business_key = (row.provider_id, row.member_id, row.procedure_code, row.treatment_date, row.amount_pence)
        if row.member_id and first_seen.setdefault(business_key, row.claim_ref) != row.claim_ref:
            flag("duplicate_new_ref", row)

        if row.member_id is None:
            flag("missing_member_id", row)
        elif not any(start <= row.treatment_date <= end for start, end in policies[row.member_id]):
            flag("outside_policy_dates", row)

        if row.procedure_code not in procedures:
            flag("invalid_procedure_code", row)

        if row.auth_ref not in auths:
            flag("no_matching_preauth", row)
        elif row.amount_pence > auths[row.auth_ref]:
            flag("amount_exceeds_preauth", row)

        if any(d < row.received_date for d in paid[(row.provider_id, row.claim_ref)]):
            flag("already_paid", row)
    return found


def main() -> None:
    rows = load_bordereaux()
    found = detect(rows)
    expected = Counter(
        (e["error_type"], e["source_file"], e["claim_reference"])
        for e in read_csv(DATA_DIR / "injected_errors.csv")
    )

    missed = expected - found
    unexpected = found - expected
    rate = sum(expected.values()) / len(rows)

    print(f"{'error_type':<26}{'injected':>9}{'detected':>9}")
    for error_type in sorted({k[0] for k in expected | found}):
        n_exp = sum(v for k, v in expected.items() if k[0] == error_type)
        n_found = sum(v for k, v in found.items() if k[0] == error_type)
        print(f"{error_type:<26}{n_exp:>9}{n_found:>9}")
    print(f"\nrows {len(rows):,}, injected errors {sum(expected.values())}, rate {rate:.2%}")
    print(f"missed {sum(missed.values())}, false positives {sum(unexpected.values())}")

    problems = []
    if missed:
        problems.append(f"missed: {sorted(missed)[:5]}")
    if unexpected:
        problems.append(f"unexpected: {sorted(unexpected)[:5]}")
    if not TARGET_RATE[0] <= rate <= TARGET_RATE[1]:
        problems.append(f"error rate {rate:.2%} outside target")
    if problems:
        raise SystemExit("FAIL\n" + "\n".join(problems))
    print("PASS: injected_errors.csv matches the data exactly")


if __name__ == "__main__":
    main()
