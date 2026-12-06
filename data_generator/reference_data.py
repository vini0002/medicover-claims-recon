"""Seed lists of procedure (OPCS-4 style) and diagnosis (ICD-10) codes.

The codes follow the real OPCS-4 and ICD-10 formats and are close to real
meanings, but descriptions are simplified and the price bands are invented.
This is illustrative reference data for a portfolio project, not a clinical
coding source.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Procedure:
    code: str
    description: str
    specialty: str
    min_cost_gbp: int
    max_cost_gbp: int
    diagnosis_codes: tuple[str, ...]
    weight: int  # relative frequency: cheap day cases are more common


PROCEDURES: tuple[Procedure, ...] = (
    # Orthopaedics
    Procedure("W37.1", "Primary total hip replacement using cement", "Orthopaedics", 11_000, 15_000, ("M16.1",), 4),
    Procedure("W38.1", "Primary total hip replacement not using cement", "Orthopaedics", 11_500, 15_500, ("M16.1",), 3),
    Procedure("W40.1", "Primary total knee replacement using cement", "Orthopaedics", 12_000, 16_000, ("M17.1",), 4),
    Procedure("W41.1", "Primary total knee replacement not using cement", "Orthopaedics", 12_500, 16_500, ("M17.1",), 2),
    Procedure("W82.1", "Arthroscopic meniscectomy", "Orthopaedics", 2_500, 4_000, ("M23.2",), 6),
    Procedure("W87.1", "Diagnostic arthroscopy of knee", "Orthopaedics", 2_000, 3_200, ("M23.2", "M17.1"), 5),
    Procedure("V25.2", "Primary posterior decompression of lumbar spine", "Spinal", 9_000, 14_000, ("M48.0",), 2),
    Procedure("A65.1", "Carpal tunnel release", "Hand surgery", 1_500, 2_500, ("G56.0",), 6),
    Procedure("T52.1", "Palmar fasciectomy", "Hand surgery", 3_000, 5_000, ("M72.0",), 2),
    # General surgery
    Procedure("T20.1", "Primary repair of inguinal hernia with mesh", "General surgery", 2_500, 4_000, ("K40.9",), 6),
    Procedure("T20.2", "Primary repair of inguinal hernia with sutures", "General surgery", 2_300, 3_600, ("K40.9",), 2),
    Procedure("J18.3", "Total cholecystectomy", "General surgery", 5_000, 8_000, ("K80.2",), 4),
    Procedure("H01.1", "Emergency excision of abnormal appendix", "General surgery", 4_000, 7_000, ("K35.8",), 2),
    Procedure("H51.1", "Haemorrhoidectomy", "General surgery", 2_000, 3_500, ("K64.9",), 3),
    Procedure("L85.1", "Ligation of long saphenous vein", "Vascular", 2_500, 4_000, ("I83.9",), 3),
    Procedure("S06.9", "Excision of lesion of skin", "Dermatology", 400, 1_000, ("D22.9",), 8),
    Procedure("B28.2", "Excision of lesion of breast", "Breast surgery", 2_000, 3_500, ("N63",), 3),
    # Endoscopy and diagnostics
    Procedure("H22.1", "Colonoscopy with biopsy", "Gastroenterology", 1_000, 2_000, ("K63.5", "K57.3"), 9),
    Procedure("G45.1", "Upper GI endoscopy with biopsy", "Gastroenterology", 800, 1_500, ("K21.9",), 9),
    Procedure("M45.9", "Diagnostic cystoscopy", "Urology", 800, 1_500, ("R31",), 5),
    Procedure("U21.1", "Magnetic resonance imaging", "Radiology", 400, 900, ("M54.5", "M23.2", "M48.0"), 12),
    # Urology and gynaecology
    Procedure("M65.3", "Endoscopic resection of prostate", "Urology", 5_000, 7_000, ("N40",), 2),
    Procedure("Q07.4", "Total abdominal hysterectomy", "Gynaecology", 7_000, 10_000, ("D25.9",), 2),
    # Ophthalmology and ENT
    Procedure("C71.2", "Phacoemulsification of lens (cataract)", "Ophthalmology", 2_000, 3_500, ("H25.9",), 8),
    Procedure("E03.6", "Septoplasty of nose", "ENT", 3_000, 4_500, ("J34.2",), 2),
    Procedure("F34.1", "Bilateral tonsillectomy", "ENT", 2_500, 4_000, ("J35.0",), 2),
    Procedure("D15.1", "Myringotomy with insertion of grommets", "ENT", 1_500, 2_500, ("H65.3",), 2),
    # Cardiology
    Procedure("K63.1", "Coronary angiography", "Cardiology", 2_000, 3_500, ("R07.4", "I20.0"), 3),
    Procedure("K75.1", "Coronary angioplasty with drug-eluting stents", "Cardiology", 8_000, 12_000, ("I20.0", "I25.1"), 2),
    Procedure("K40.1", "Coronary artery bypass graft (one vessel)", "Cardiology", 20_000, 30_000, ("I25.1",), 1),
)

DIAGNOSES: dict[str, str] = {
    "M16.1": "Primary coxarthrosis (hip osteoarthritis)",
    "M17.1": "Primary gonarthrosis (knee osteoarthritis)",
    "M23.2": "Derangement of meniscus",
    "M48.0": "Spinal stenosis",
    "M54.5": "Low back pain",
    "M72.0": "Palmar fascial fibromatosis (Dupuytren)",
    "G56.0": "Carpal tunnel syndrome",
    "K40.9": "Inguinal hernia without obstruction or gangrene",
    "K80.2": "Calculus of gallbladder without cholecystitis",
    "K35.8": "Acute appendicitis, other and unspecified",
    "K64.9": "Haemorrhoids, unspecified",
    "K63.5": "Polyp of colon",
    "K57.3": "Diverticular disease of large intestine",
    "K21.9": "Gastro-oesophageal reflux disease",
    "I83.9": "Varicose veins of lower extremities",
    "I20.0": "Unstable angina",
    "I25.1": "Atherosclerotic heart disease",
    "R07.4": "Chest pain, unspecified",
    "R31": "Unspecified haematuria",
    "N40": "Hyperplasia of prostate",
    "N63": "Unspecified lump in breast",
    "D22.9": "Melanocytic naevi, unspecified",
    "D25.9": "Leiomyoma of uterus, unspecified",
    "H25.9": "Senile cataract, unspecified",
    "H65.3": "Chronic mucoid otitis media",
    "J34.2": "Deviated nasal septum",
    "J35.0": "Chronic tonsillitis",
}

# Codes that are NOT in MediCover's reference list. A mix of plausible-looking
# but unknown codes and typical keying errors (letter O for zero, a misplaced
# dot). Each stays invalid after trimming and upper-casing, so the error
# survives standardisation in staging.
INVALID_PROCEDURE_CODES: tuple[str, ...] = (
    "W99.9",
    "X12.7",
    "Q55.0",
    "T99.1",
    "W3.71",
    "H2O.1",
    "C7l.2",
    "K75",
)

_PROCEDURE_CODES = {p.code for p in PROCEDURES}
assert len(PROCEDURES) == 30, "keep the seed list at 30 procedures"
assert all(d in DIAGNOSES for p in PROCEDURES for d in p.diagnosis_codes)
assert not _PROCEDURE_CODES.intersection(c.upper() for c in INVALID_PROCEDURE_CODES)
