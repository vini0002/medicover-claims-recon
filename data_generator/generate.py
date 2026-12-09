"""Generate the MediCover UK synthetic claims data set.

Builds MediCover's own records (members, policies, providers, pre-authorisations,
payments ledger), then twelve monthly bordereaux from each of three hospital
groups. Around 6-7% of bordereau rows are broken on purpose, and every one is
logged in data/injected_errors.csv so the dbt tests can be proved against it.

Each broken row carries exactly one defect, so each one maps to one check.

Usage:
    python data_generator/generate.py                # defaults from config.py
    python data_generator/generate.py --seed 7 --members 500
"""

from __future__ import annotations

import argparse
import csv
import random
import shutil
from collections import defaultdict
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from pathlib import Path
from typing import Callable, Iterable

from faker import Faker

import config as cfg
from bordereau_writers import ManifestEntry, bordereau_path, pounds, write_bordereau
from reference_data import DIAGNOSES, INVALID_PROCEDURE_CODES, PROCEDURES

PROJECT_ROOT = Path(__file__).resolve().parent.parent

ERROR_CHECKS = {
    "duplicate_exact": "Row is an exact copy of another row in the same file",
    "duplicate_new_ref": "Same member + provider + procedure + treatment date + amount under a different claim reference",
    "missing_member_id": "member_id is not null",
    "invalid_procedure_code": "procedure_code exists in ref_procedure_codes",
    "amount_exceeds_preauth": "claimed amount <= pre-auth approved amount",
    "outside_policy_dates": "treatment_date falls inside one of the member's policy periods",
    "no_matching_preauth": "auth reference matches an approved pre-authorisation",
    "already_paid": "no ledger payment for the claim dated before the file was received",
}


# Domain records ----------------------------------------------------------------


@dataclass
class Member:
    member_id: str
    first_name: str
    last_name: str
    sex: str
    date_of_birth: date
    postcode: str
    join_date: date | None = None


@dataclass
class Policy:
    policy_id: str
    member_id: str
    plan_level: str
    annual_limit_gbp: int
    excess_gbp: int
    start_date: date
    end_date: date
    status: str = ""


@dataclass
class PreAuth:
    member_id: str
    policy_id: str
    provider_id: str
    procedure_code: str
    diagnosis_code: str
    approved_pence: int | None
    requested_date: date
    approved_date: date
    status: str = "Approved"
    auth_id: str = ""

    @property
    def valid_until(self) -> date | None:
        if self.status != "Approved":
            return None
        return self.approved_date + timedelta(days=cfg.AUTH_VALIDITY_DAYS)


@dataclass
class Claim:
    provider_id: str
    member_id: str | None
    true_member_id: str  # kept even when the hospital leaves member_id blank
    patient_surname: str
    patient_dob: date
    preauth: PreAuth | None
    procedure_code: str
    diagnosis_code: str
    treatment_date: date
    amount_pence: int
    period: str  # bordereau month, YYYY-MM
    claim_id: str = ""
    auth_ref: str | None = None
    error_type: str | None = None
    error_detail: str = ""
    related_claim_id: str = ""

    @property
    def auth_id(self) -> str | None:
        """The pre-auth reference as the hospital wrote it on the claim."""
        return self.auth_ref


@dataclass
class Payment:
    claim_reference: str
    provider_id: str
    member_id: str
    auth_id: str
    amount_pence: int
    payment_date: date
    payment_type: str
    bordereau_period: str
    payment_id: str = ""


@dataclass
class DataSet:
    members: list[Member] = field(default_factory=list)
    policies: list[Policy] = field(default_factory=list)
    preauths: list[PreAuth] = field(default_factory=list)
    claims: list[Claim] = field(default_factory=list)
    payments: list[Payment] = field(default_factory=list)
    received: dict[tuple[str, str], date] = field(default_factory=dict)


# Helpers ----------------------------------------------------------------------


def add_years(d: date, years: int) -> date:
    try:
        return d.replace(year=d.year + years)
    except ValueError:  # 29 February
        return d.replace(year=d.year + years, day=28)


def random_date(rng: random.Random, lo: date, hi: date) -> date:
    return lo + timedelta(days=rng.randint(0, (hi - lo).days))


def month_key(d: date) -> str:
    return f"{d.year}-{d.month:02d}"


def next_month(period: str) -> str:
    year, month = map(int, period.split("-"))
    return f"{year + month // 12}-{month % 12 + 1:02d}"


def take(pool: list[Claim], n: int, accept: Callable[[Claim], bool] = lambda c: True) -> list[Claim]:
    """Remove and return n claims from the pool that pass `accept`."""
    chosen = [c for c in pool if accept(c)][:n]
    if len(chosen) < n:
        raise ValueError(f"Not enough candidate claims: wanted {n}, found {len(chosen)}")
    ids = {id(c) for c in chosen}
    pool[:] = [c for c in pool if id(c) not in ids]
    return chosen


# Step 1: members and policies -------------------------------------------------


def build_members(n: int, rng: random.Random, fake: Faker) -> list[Member]:
    members = []
    for i in range(n):
        sex = rng.choice("FM")
        first = fake.first_name_female() if sex == "F" else fake.first_name_male()
        age_days = rng.randint(18 * 365, 85 * 365)
        members.append(
            Member(
                member_id=f"MC{100_001 + i}",
                first_name=first,
                last_name=fake.last_name(),
                sex=sex,
                date_of_birth=cfg.PERIOD_END - timedelta(days=age_days),
                postcode=fake.postcode(),
            )
        )
    return members


def build_policies(members: list[Member], rng: random.Random) -> list[Policy]:
    """Annual policies. Existing members renew during 2025 (some lapse, some
    change plan); new joiners take out their first policy during 2025."""
    plans, weights = zip(*cfg.PLAN_WEIGHTS.items())
    periods: list[tuple[Member, date, str]] = []

    for m in members:
        plan = rng.choices(plans, weights)[0]
        if rng.random() < cfg.NEW_JOINER_RATE:
            start = random_date(rng, cfg.PERIOD_START, date(2025, 10, 31))
            m.join_date = start
            periods.append((m, start, plan))
            continue

        start = random_date(rng, date(2024, 1, 1), date(2024, 12, 31))
        m.join_date = add_years(start, -rng.randint(0, 6))
        periods.append((m, start, plan))
        if rng.random() < cfg.LAPSE_RATE:
            continue
        if rng.random() < cfg.UPGRADE_RATE:
            plan = cfg.PLAN_UPGRADE.get(plan, plan)
        periods.append((m, add_years(start, 1), plan))

    policies = []
    periods.sort(key=lambda p: (p[1], p[0].member_id))
    for seq, (m, start, plan) in enumerate(periods, start=1):
        policies.append(
            Policy(
                policy_id=f"POL{seq:07d}",
                member_id=m.member_id,
                plan_level=plan,
                annual_limit_gbp=cfg.PLANS[plan],
                excess_gbp=rng.choice(cfg.EXCESS_OPTIONS_GBP),
                start_date=start,
                end_date=add_years(start, 1) - timedelta(days=1),
            )
        )

    by_member = group_policies(policies)
    for member_policies in by_member.values():
        last = member_policies[-1]
        for p in member_policies:
            if p.end_date >= cfg.PERIOD_END:
                p.status = "Active"
            elif p is last:
                p.status = "Lapsed"
            else:
                p.status = "Expired"
    return policies


def group_policies(policies: Iterable[Policy]) -> dict[str, list[Policy]]:
    by_member: dict[str, list[Policy]] = defaultdict(list)
    for p in policies:
        by_member[p.member_id].append(p)
    for ps in by_member.values():
        ps.sort(key=lambda p: p.start_date)
    return by_member


def policy_on(policies: list[Policy], d: date) -> Policy | None:
    return next((p for p in policies if p.start_date <= d <= p.end_date), None)


# Step 2: clean claims and their pre-auths -------------------------------------


def make_claim(
    rng: random.Random,
    member: Member,
    policy: Policy,
    treatment_date: date,
    approved_date: date,
) -> Claim:
    provider = rng.choices(cfg.PROVIDERS, [p.share_of_claims for p in cfg.PROVIDERS])[0]
    procedure = rng.choices(PROCEDURES, [p.weight for p in PROCEDURES])[0]
    diagnosis = rng.choice(procedure.diagnosis_codes)

    approved_gbp = round(rng.randint(procedure.min_cost_gbp, procedure.max_cost_gbp) / 5) * 5
    approved_pence = approved_gbp * 100
    claimed_pence = int(approved_pence * rng.uniform(*cfg.CLAIMED_SHARE_OF_APPROVED))

    preauth = PreAuth(
        member_id=member.member_id,
        policy_id=policy.policy_id,
        provider_id=provider.provider_id,
        procedure_code=procedure.code,
        diagnosis_code=diagnosis,
        approved_pence=approved_pence,
        requested_date=approved_date - timedelta(days=rng.randint(0, 3)),
        approved_date=approved_date,
    )

    billed_late = treatment_date.month < 12 and rng.random() < cfg.BILLING_LAG_RATE
    period = month_key(treatment_date)
    return Claim(
        provider_id=provider.provider_id,
        member_id=member.member_id,
        true_member_id=member.member_id,
        patient_surname=member.last_name,
        patient_dob=member.date_of_birth,
        preauth=preauth,
        procedure_code=procedure.code,
        diagnosis_code=diagnosis,
        treatment_date=treatment_date,
        amount_pence=claimed_pence,
        period=next_month(period) if billed_late else period,
    )


def build_clean_claims(ds: DataSet, n: int, rng: random.Random) -> list[Claim]:
    by_member = group_policies(ds.policies)
    eligible: list[tuple[Member, date, date]] = []
    for m in ds.members:
        ps = by_member[m.member_id]
        lo = max(ps[0].start_date, cfg.PERIOD_START)
        hi = min(ps[-1].end_date, cfg.PERIOD_END)
        if (hi - lo).days >= 14:
            eligible.append((m, lo, hi))

    # Older members claim more often.
    weights = [1 + (cfg.PERIOD_END - m.date_of_birth).days / 365 / 40 for m, _, _ in eligible]

    claims = []
    for member, lo, hi in rng.choices(eligible, weights, k=n):
        ps = by_member[member.member_id]
        treatment = random_date(rng, lo, hi)
        approved = max(treatment - timedelta(days=rng.randint(3, 30)), ps[0].start_date)
        claims.append(make_claim(rng, member, policy_on(ps, treatment), treatment, approved))
    return claims


def build_outside_policy_claims(ds: DataSet, n: int, rng: random.Random) -> list[Claim]:
    """Treatment after a policy lapsed. The pre-auth was approved while cover
    was live and is still valid, so the policy dates are the only defect."""
    members = {m.member_id: m for m in ds.members}
    lapsed = [
        p
        for p in ds.policies
        if p.status == "Lapsed" and date(2024, 12, 1) <= p.end_date <= date(2025, 11, 30)
    ]
    claims = []
    for policy in rng.sample(lapsed, n):
        treatment = min(policy.end_date + timedelta(days=rng.randint(5, 45)), cfg.PERIOD_END)
        treatment = max(treatment, cfg.PERIOD_START)
        approved = policy.end_date - timedelta(days=rng.randint(3, 20))
        claim = make_claim(rng, members[policy.member_id], policy, treatment, approved)
        claim.error_type = "outside_policy_dates"
        claim.error_detail = (
            f"Treatment on {treatment} but policy {policy.policy_id} lapsed on {policy.end_date}"
        )
        claims.append(claim)
    return claims


def build_spare_preauths(ds: DataSet, rng: random.Random) -> list[PreAuth]:
    """Pre-auths with no claim: approved but unused, or declined."""
    by_member = group_policies(ds.policies)
    n_claimed = len(ds.claims)
    spares = []
    for status, rate in (("Approved", cfg.UNUSED_AUTH_RATE), ("Declined", cfg.DECLINED_AUTH_RATE)):
        for _ in range(round(n_claimed * rate)):
            member = rng.choice(ds.members)
            ps = by_member[member.member_id]
            lo = max(ps[0].start_date, cfg.PERIOD_START)
            hi = min(ps[-1].end_date, cfg.PERIOD_END)
            if hi < lo:
                continue
            approved = random_date(rng, lo, hi)
            claim = make_claim(rng, member, policy_on(ps, approved), approved, approved)
            pa = claim.preauth
            pa.status = status
            if status == "Declined":
                pa.approved_pence = None
            spares.append(pa)
    return spares


def assign_ids(ds: DataSet) -> dict[str, "ClaimCounter"]:
    ds.preauths.sort(key=lambda a: (a.approved_date, a.member_id, a.procedure_code))
    for seq, pa in enumerate(ds.preauths, start=1):
        pa.auth_id = f"PA{seq:07d}"

    counters = {p.provider_id: ClaimCounter(p) for p in cfg.PROVIDERS}
    ds.claims.sort(key=lambda c: (c.period, c.treatment_date, c.true_member_id))
    for c in ds.claims:
        c.claim_id = counters[c.provider_id].next()
        c.auth_ref = c.preauth.auth_id if c.preauth else None
    return counters


class ClaimCounter:
    def __init__(self, provider: cfg.Provider) -> None:
        self.provider = provider
        self.seq = 0

    def next(self) -> str:
        self.seq += 1
        return self.provider.claim_reference(self.seq)


def assign_received_dates(ds: DataSet, rng: random.Random) -> None:
    for provider in cfg.PROVIDERS:
        for month in range(1, 13):
            period = f"2025-{month:02d}"
            y, m = map(int, next_month(period).split("-"))
            ds.received[(provider.provider_id, period)] = date(y, m, 3) + timedelta(days=rng.randint(0, 4))


# Step 3: deliberate errors -----------------------------------------------------


def inject_errors(ds: DataSet, counters: dict[str, ClaimCounter], rng: random.Random) -> None:
    n = {t: round(rate * len(ds.claims)) for t, rate in cfg.ERROR_RATES.items()}
    pool = [c for c in ds.claims if c.error_type is None]
    rng.shuffle(pool)
    valid_auths = {a.auth_id for a in ds.preauths}

    for c in take(pool, n["missing_member_id"]):
        c.member_id = None
        c.error_type = "missing_member_id"
        c.error_detail = f"member_id left blank; surname and DOB still identify {c.true_member_id}"

    for c in take(pool, n["invalid_procedure_code"]):
        bad = rng.choice(INVALID_PROCEDURE_CODES)
        c.error_type = "invalid_procedure_code"
        c.error_detail = f"Procedure code '{bad}' is not in the reference list (pre-auth says {c.procedure_code})"
        c.procedure_code = bad

    for c in take(pool, n["amount_exceeds_preauth"]):
        c.amount_pence = int(c.preauth.approved_pence * rng.uniform(*cfg.OVER_AUTH_SHARE))
        c.error_type = "amount_exceeds_preauth"
        c.error_detail = (
            f"Claimed £{pounds(c.amount_pence)} against £{pounds(c.preauth.approved_pence)} approved on {c.auth_ref}"
        )

    for c in take(pool, n["no_matching_preauth"]):
        # Drop the pre-auth entirely, so fuzzy matching on member + procedure finds nothing either.
        ds.preauths = [a for a in ds.preauths if a is not c.preauth]
        c.preauth = None
        if rng.random() < 0.5:
            c.auth_ref = None
            c.error_detail = "Auth reference left blank and no pre-authorisation exists"
        else:
            fake_ref = f"PA{rng.randint(9_000_000, 9_999_999)}"
            assert fake_ref not in valid_auths
            c.auth_ref = fake_ref
            c.error_detail = f"Auth reference {fake_ref} does not exist"
        c.error_type = "no_matching_preauth"

    # Paid out of cycle before the hospital billed it in a bordereau.
    for c in take(pool, n["already_paid"], lambda c: c.treatment_date <= date(2025, 12, 15)):
        received = ds.received[(c.provider_id, c.period)]
        latest = min(received - timedelta(days=1), cfg.LEDGER_EXTRACT_DATE)
        paid_on = random_date(rng, c.treatment_date + timedelta(days=1), latest)
        ds.payments.append(
            Payment(
                claim_reference=c.claim_id,
                provider_id=c.provider_id,
                member_id=c.true_member_id,
                auth_id=c.auth_ref,
                amount_pence=c.amount_pence,
                payment_date=paid_on,
                payment_type="Manual out-of-cycle",
                bordereau_period="",
            )
        )
        c.error_type = "already_paid"
        c.error_detail = f"Paid out of cycle on {paid_on}, before the {c.period} file arrived on {received}"

    # Duplicates are extra rows that copy a clean original. The original stays
    # clean (and is paid as normal); only the copy is the error.
    for original in take(pool, n["duplicate_exact"]):
        copy = replace(original, error_type="duplicate_exact", related_claim_id=original.claim_id)
        copy.error_detail = f"Exact copy of {original.claim_id} in the same file"
        ds.claims.append(copy)

    for original in take(pool, n["duplicate_new_ref"]):
        resend_later = original.period < "2025-12" and rng.random() < 0.6
        copy = replace(
            original,
            claim_id=counters[original.provider_id].next(),
            period=next_month(original.period) if resend_later else original.period,
            error_type="duplicate_new_ref",
            related_claim_id=original.claim_id,
        )
        copy.error_detail = f"Resubmission of {original.claim_id} ({original.period} file) under a new reference"
        ds.claims.append(copy)


# Step 4: payments ledger ------------------------------------------------------


def build_ledger(ds: DataSet, rng: random.Random) -> None:
    """Pay every clean claim from Jan-Nov files. December is this month's run."""
    for c in ds.claims:
        if c.error_type is not None or c.period > cfg.LAST_PAID_PERIOD:
            continue
        received = ds.received[(c.provider_id, c.period)]
        ds.payments.append(
            Payment(
                claim_reference=c.claim_id,
                provider_id=c.provider_id,
                member_id=c.true_member_id,
                auth_id=c.auth_ref,
                amount_pence=c.amount_pence,
                payment_date=received + timedelta(days=rng.randint(7, 21)),
                payment_type="Bordereau settlement",
                bordereau_period=c.period,
            )
        )
    ds.payments.sort(key=lambda p: (p.payment_date, p.provider_id, p.claim_reference))
    for seq, p in enumerate(ds.payments, start=1):
        p.payment_id = f"PAY{seq:08d}"


# Output -----------------------------------------------------------------------


def write_csv(path: Path, header: Iterable[str], rows: Iterable[Iterable[object]]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        for row in rows:
            writer.writerow("" if v is None else v for v in row)
            count += 1
    return count


def write_reference_tables(ds: DataSet, raw: Path) -> None:
    write_csv(
        raw / "members.csv",
        ("member_id", "first_name", "last_name", "sex", "date_of_birth", "postcode", "join_date"),
        ((m.member_id, m.first_name, m.last_name, m.sex, m.date_of_birth, m.postcode, m.join_date) for m in ds.members),
    )
    write_csv(
        raw / "policies.csv",
        ("policy_id", "member_id", "plan_level", "annual_limit_gbp", "excess_gbp", "start_date", "end_date", "policy_status"),
        (
            (p.policy_id, p.member_id, p.plan_level, p.annual_limit_gbp, p.excess_gbp, p.start_date, p.end_date, p.status)
            for p in ds.policies
        ),
    )
    write_csv(
        raw / "providers.csv",
        ("provider_id", "provider_name", "region", "bordereau_format", "date_format", "amount_unit", "contract_start_date"),
        (
            (p.provider_id, p.name, p.region, p.bordereau_format, p.date_format, p.amount_unit, p.contract_start_date)
            for p in cfg.PROVIDERS
        ),
    )
    write_csv(
        raw / "pre_authorisations.csv",
        (
            "auth_id", "member_id", "policy_id", "provider_id", "procedure_code", "diagnosis_code",
            "approved_amount_gbp", "requested_date", "approved_date", "valid_until", "auth_status",
        ),
        (
            (
                a.auth_id, a.member_id, a.policy_id, a.provider_id, a.procedure_code, a.diagnosis_code,
                pounds(a.approved_pence) if a.approved_pence is not None else None,
                a.requested_date, a.approved_date, a.valid_until, a.status,
            )
            for a in ds.preauths
        ),
    )
    write_csv(
        raw / "payments_ledger.csv",
        (
            "payment_id", "claim_reference", "provider_id", "member_id", "auth_id",
            "amount_paid_gbp", "payment_date", "payment_type", "bordereau_period",
        ),
        (
            (
                p.payment_id, p.claim_reference, p.provider_id, p.member_id, p.auth_id,
                pounds(p.amount_pence), p.payment_date, p.payment_type, p.bordereau_period,
            )
            for p in ds.payments
        ),
    )
    write_csv(
        raw / "ref_procedure_codes.csv",
        ("procedure_code", "description", "specialty", "typical_min_cost_gbp", "typical_max_cost_gbp"),
        ((p.code, p.description, p.specialty, p.min_cost_gbp, p.max_cost_gbp) for p in PROCEDURES),
    )
    write_csv(
        raw / "ref_diagnosis_codes.csv",
        ("diagnosis_code", "description"),
        sorted(DIAGNOSES.items()),
    )


def write_bordereaux(ds: DataSet, raw: Path, seed: int, rng: random.Random) -> list[ManifestEntry]:
    files: dict[tuple[str, str], list[Claim]] = defaultdict(list)
    for c in ds.claims:
        if c.related_claim_id:
            continue
        files[(c.provider_id, c.period)].append(c)
    for lines in files.values():
        lines.sort(key=lambda c: (c.treatment_date, c.claim_id))
    # Drop duplicates in at random positions, as a hospital system would.
    for c in ds.claims:
        if c.related_claim_id:
            lines = files[(c.provider_id, c.period)]
            lines.insert(rng.randint(0, len(lines)), c)

    providers = {p.provider_id: p for p in cfg.PROVIDERS}
    manifest = [
        write_bordereau(raw, providers[pid], period, ds.received[(pid, period)], lines, seed)
        for (pid, period), lines in sorted(files.items())
    ]
    write_csv(
        raw / "bordereau_manifest.csv",
        ("file_path", "provider_id", "bordereau_period", "received_date", "file_format", "row_count"),
        ((m.file_path, m.provider_id, m.bordereau_period, m.received_date, m.file_format, m.row_count) for m in manifest),
    )
    return manifest


def write_injected_errors(ds: DataSet, path: Path) -> list[Claim]:
    providers = {p.provider_id: p for p in cfg.PROVIDERS}
    errors = sorted(
        (c for c in ds.claims if c.error_type),
        key=lambda c: (c.error_type, c.provider_id, c.period, c.claim_id),
    )
    write_csv(
        path,
        (
            "error_id", "error_type", "provider_id", "source_file", "bordereau_period", "claim_reference",
            "related_claim_reference", "auth_reference", "true_member_id", "error_detail", "expected_check",
        ),
        (
            (
                f"ERR{i:04d}", c.error_type, c.provider_id,
                bordereau_path(providers[c.provider_id], c.period).as_posix(), c.period, c.claim_id,
                c.related_claim_id, c.auth_ref, c.true_member_id, c.error_detail, ERROR_CHECKS[c.error_type],
            )
            for i, c in enumerate(errors, start=1)
        ),
    )
    return errors


# Main -------------------------------------------------------------------------


def generate(seed: int, n_members: int, data_dir: Path) -> None:
    rng = random.Random(seed)
    fake = Faker("en_GB")
    fake.seed_instance(seed)

    ds = DataSet()
    ds.members = build_members(n_members, rng, fake)
    ds.policies = build_policies(ds.members, rng)

    n_base = round(n_members * cfg.CLAIMS_PER_MEMBER)
    ds.claims = build_clean_claims(ds, n_base, rng)
    n_outside = round(cfg.ERROR_RATES["outside_policy_dates"] * n_base)
    ds.claims += build_outside_policy_claims(ds, n_outside, rng)
    ds.preauths = [c.preauth for c in ds.claims] + build_spare_preauths(ds, rng)

    counters = assign_ids(ds)
    assign_received_dates(ds, rng)
    inject_errors(ds, counters, rng)
    build_ledger(ds, rng)

    raw = data_dir / "raw"
    if raw.exists():
        shutil.rmtree(raw)  # always a full, clean rebuild
    raw.mkdir(parents=True)
    write_reference_tables(ds, raw)
    manifest = write_bordereaux(ds, raw, seed, rng)
    errors = write_injected_errors(ds, data_dir / "injected_errors.csv")
    # The same answer key as a dbt seed, so the Step 4 tests can join to it.
    # Only for the default data dir: a custom run must not overwrite the seed.
    if data_dir.resolve() == (PROJECT_ROOT / "data").resolve():
        seed_path = PROJECT_ROOT / "dbt_project" / "seeds" / "injected_errors.csv"
        seed_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(data_dir / "injected_errors.csv", seed_path)

    print_summary(ds, manifest, errors)


def print_summary(ds: DataSet, manifest: list[ManifestEntry], errors: list[Claim]) -> None:
    total_rows = sum(m.row_count for m in manifest)
    rate = len(errors) / total_rows
    print(f"members              {len(ds.members):>6,}")
    print(f"policies             {len(ds.policies):>6,}")
    print(f"pre_authorisations   {len(ds.preauths):>6,}")
    print(f"payments_ledger      {len(ds.payments):>6,}")
    print(f"bordereau files      {len(manifest):>6,}")
    print(f"bordereau rows       {total_rows:>6,}")
    print(f"injected errors      {len(errors):>6,}  ({rate:.2%} of rows)")
    by_type: dict[str, int] = defaultdict(int)
    for e in errors:
        by_type[e.error_type] += 1
    for error_type in cfg.ERROR_RATES:
        print(f"  {error_type:<24} {by_type[error_type]:>4}")

    lo, hi = cfg.TARGET_ERROR_RATE
    if not lo <= rate <= hi:
        raise SystemExit(f"Error rate {rate:.2%} is outside the {lo:.0%}-{hi:.0%} target")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seed", type=int, default=cfg.SEED)
    parser.add_argument("--members", type=int, default=cfg.N_MEMBERS)
    parser.add_argument("--data-dir", type=Path, default=PROJECT_ROOT / "data")
    args = parser.parse_args()
    generate(args.seed, args.members, args.data_dir)


if __name__ == "__main__":
    main()
