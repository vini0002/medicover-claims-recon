"""Write one month of claims in each hospital's own bordereau format.

Hospital A (CSV)  - PascalCase headers, dd/mm/yyyy dates, amounts in pounds.
Hospital B (JSON) - nested camelCase objects, ISO dates, amounts in pence.
Hospital C (CSV)  - snake_case headers with `claim_ref`, every field quoted,
                    stray spaces and mixed-case codes.

The messiness in A-C is *format* noise, which staging must standardise. It is
not one of the deliberate errors logged in injected_errors.csv.
"""

from __future__ import annotations

import csv
import json
import random
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Protocol, Sequence

from config import Provider


class BordereauLine(Protocol):
    claim_id: str
    member_id: str | None
    patient_surname: str
    patient_dob: date
    auth_id: str | None
    procedure_code: str
    diagnosis_code: str
    treatment_date: date
    amount_pence: int


@dataclass(frozen=True)
class ManifestEntry:
    file_path: str
    provider_id: str
    bordereau_period: str
    received_date: date
    file_format: str
    row_count: int


def bordereau_path(provider: Provider, period: str) -> Path:
    """Path of a bordereau file, relative to data/raw."""
    suffix = "json" if provider.bordereau_format == "json" else "csv"
    folder = f"hospital_{provider.hospital.lower()}"
    return Path("bordereaux") / folder / f"{provider.file_prefix}_bordereau_{period}.{suffix}"


def pounds(pence: int) -> str:
    """Integer pence -> '1234.56' without any float rounding."""
    return f"{pence // 100}.{pence % 100:02d}"


def write_bordereau(
    raw_dir: Path,
    provider: Provider,
    period: str,
    received_date: date,
    lines: Sequence[BordereauLine],
    seed: int,
) -> ManifestEntry:
    rel_path = bordereau_path(provider, period)
    out = raw_dir / rel_path
    out.parent.mkdir(parents=True, exist_ok=True)

    if provider.hospital == "A":
        _write_hospital_a(out, lines)
    elif provider.hospital == "B":
        _write_hospital_b(out, provider, period, received_date, lines)
    else:
        _write_hospital_c(out, lines, seed)

    return ManifestEntry(
        file_path=rel_path.as_posix(),
        provider_id=provider.provider_id,
        bordereau_period=period,
        received_date=received_date,
        file_format=provider.bordereau_format,
        row_count=len(lines),
    )


# Hospital A ------------------------------------------------------------------

HOSPITAL_A_COLUMNS = (
    "ClaimID",
    "MemberNo",
    "PatientSurname",
    "PatientDOB",
    "PreAuthRef",
    "ProcedureCode",
    "DiagnosisCode",
    "TreatmentDate",
    "ClaimAmount",
)


def _write_hospital_a(out: Path, lines: Sequence[BordereauLine]) -> None:
    with out.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(HOSPITAL_A_COLUMNS)
        for c in lines:
            writer.writerow(
                (
                    c.claim_id,
                    c.member_id or "",
                    c.patient_surname,
                    c.patient_dob.strftime("%d/%m/%Y"),
                    c.auth_id or "",
                    c.procedure_code,
                    c.diagnosis_code,
                    c.treatment_date.strftime("%d/%m/%Y"),
                    pounds(c.amount_pence),
                )
            )


# Hospital B ------------------------------------------------------------------


def _write_hospital_b(
    out: Path,
    provider: Provider,
    period: str,
    received_date: date,
    lines: Sequence[BordereauLine],
) -> None:
    document = {
        "provider": {"code": provider.provider_id, "name": provider.name},
        "bordereauPeriod": period,
        "generatedAt": f"{received_date.isoformat()}T06:30:00Z",
        "currency": "GBP",
        "amountUnit": "pence",
        "claimCount": len(lines),
        "claims": [
            {
                "claimId": c.claim_id,
                "patient": {
                    "memberId": c.member_id,
                    "surname": c.patient_surname,
                    "dateOfBirth": c.patient_dob.isoformat(),
                },
                "authorisationRef": c.auth_id,
                "procedure": {"opcsCode": c.procedure_code},
                "diagnosis": {"icd10Code": c.diagnosis_code},
                "treatmentDate": c.treatment_date.isoformat(),
                "amountPence": c.amount_pence,
            }
            for c in lines
        ],
    }
    out.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")


# Hospital C ------------------------------------------------------------------

HOSPITAL_C_COLUMNS = (
    "claim_ref",
    "member_id",
    "surname",
    "dob",
    "auth_ref",
    "proc_code",
    "diag_code",
    "treatment_date",
    "amount_gbp",
)


def _write_hospital_c(out: Path, lines: Sequence[BordereauLine], seed: int) -> None:
    with out.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, quoting=csv.QUOTE_ALL)
        writer.writerow(HOSPITAL_C_COLUMNS)
        for c in lines:
            # Noise is seeded by the claim itself, so an exact duplicate row
            # comes out byte-for-byte identical to its original.
            noise = random.Random(f"{seed}|{c.claim_id}|{c.amount_pence}")
            writer.writerow(
                (
                    _pad(c.claim_id, noise),
                    _pad(c.member_id, noise) if c.member_id else "   ",
                    _pad(c.patient_surname.upper(), noise),
                    c.patient_dob.isoformat(),
                    _pad(c.auth_id or "", noise),
                    _pad(_mixed_case(c.procedure_code, noise), noise),
                    _pad(_mixed_case(c.diagnosis_code, noise), noise),
                    c.treatment_date.isoformat(),
                    _pad(pounds(c.amount_pence), noise),
                )
            )


def _pad(value: str, rng: random.Random) -> str:
    if not value or rng.random() > 0.35:
        return value
    return " " * rng.randint(0, 2) + value + " " * rng.randint(1, 3)


def _mixed_case(code: str, rng: random.Random) -> str:
    style = rng.choices(("upper", "lower", "mixed"), weights=(5, 3, 2))[0]
    if style == "upper":
        return code.upper()
    if style == "lower":
        return code.lower()
    return "".join(ch.lower() if rng.random() < 0.5 else ch.upper() for ch in code)
