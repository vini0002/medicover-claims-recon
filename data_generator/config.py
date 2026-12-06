"""Settings for the synthetic MediCover UK data set.

Every number that shapes the output lives here, so the generator code stays
free of magic values and the data set can be retuned in one place.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

# Reproducibility: same seed -> byte-identical output.
SEED = 42

# Volumes
N_MEMBERS = 2_000
CLAIMS_PER_MEMBER = 1.5  # clean base claims per member across the year

# The reconciliation year. Bordereaux cover Jan-Dec; the December file is the
# "current" run, so it has not been paid yet.
PERIOD_START = date(2025, 1, 1)
PERIOD_END = date(2025, 12, 31)
LEDGER_EXTRACT_DATE = date(2025, 12, 31)
LAST_PAID_PERIOD = "2025-11"

# Policies
PLANS = {  # plan level -> annual limit (GBP)
    "Essential": 25_000,
    "Standard": 50_000,
    "Premier": 100_000,
}
PLAN_WEIGHTS = {"Essential": 0.45, "Standard": 0.40, "Premier": 0.15}
PLAN_UPGRADE = {"Essential": "Standard", "Standard": "Premier"}
EXCESS_OPTIONS_GBP = (0, 100, 250, 500)
NEW_JOINER_RATE = 0.12  # first policy starts during 2025
LAPSE_RATE = 0.08  # policy not renewed at its 2025 anniversary
UPGRADE_RATE = 0.10  # plan level changes at renewal (feeds the SCD2 snapshot later)

# Pre-authorisations
AUTH_VALIDITY_DAYS = 90
UNUSED_AUTH_RATE = 0.08  # approved but never claimed
DECLINED_AUTH_RATE = 0.03

# Claims
BILLING_LAG_RATE = 0.25  # share of claims billed in the month after treatment
CLAIMED_SHARE_OF_APPROVED = (0.85, 1.00)  # clean claims never exceed the pre-auth
OVER_AUTH_SHARE = (1.08, 1.50)  # how far an "amount_exceeds_preauth" claim overshoots

# Deliberate errors, as a share of clean base claims. Total is about 6.8%,
# which lands inside the 5-8% target once duplicates add extra rows.
ERROR_RATES = {
    "duplicate_exact": 0.010,
    "duplicate_new_ref": 0.008,
    "missing_member_id": 0.008,
    "invalid_procedure_code": 0.009,
    "amount_exceeds_preauth": 0.012,
    "outside_policy_dates": 0.007,
    "no_matching_preauth": 0.008,
    "already_paid": 0.006,
}
TARGET_ERROR_RATE = (0.05, 0.08)


@dataclass(frozen=True)
class Provider:
    provider_id: str
    hospital: str  # A, B or C: the bordereau format they send
    name: str
    region: str
    file_prefix: str
    bordereau_format: str
    date_format: str
    amount_unit: str
    contract_start_date: date
    share_of_claims: float

    def claim_reference(self, seq: int) -> str:
        """Each hospital numbers its claims in its own style."""
        if self.hospital == "A":
            return f"AVH-25-{seq:06d}"
        if self.hospital == "B":
            return f"MBH{seq:08d}"
        return f"TCG/2025/{seq:05d}"


PROVIDERS = (
    Provider(
        provider_id="PRV001",
        hospital="A",
        name="Ashdown Vale Hospitals",
        region="South East",
        file_prefix="AVH",
        bordereau_format="csv",
        date_format="dd/mm/yyyy",
        amount_unit="GBP",
        contract_start_date=date(2019, 4, 1),
        share_of_claims=0.40,
    ),
    Provider(
        provider_id="PRV002",
        hospital="B",
        name="Meridian Bay Health",
        region="North West",
        file_prefix="MBH",
        bordereau_format="json",
        date_format="yyyy-mm-dd (ISO 8601)",
        amount_unit="pence",
        contract_start_date=date(2021, 1, 1),
        share_of_claims=0.35,
    ),
    Provider(
        provider_id="PRV003",
        hospital="C",
        name="Thornfield Clinics Group",
        region="Yorkshire and the Humber",
        file_prefix="TCG",
        bordereau_format="csv",
        date_format="yyyy-mm-dd",
        amount_unit="GBP",
        contract_start_date=date(2022, 7, 1),
        share_of_claims=0.25,
    ),
)
