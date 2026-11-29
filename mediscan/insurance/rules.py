"""Reference rules for Indian health-insurance claims (simplified from IRDAI norms and common retail
policy wordings). Shared by the synthetic data generator and the claim checker, so both agree."""
from __future__ import annotations

from dataclasses import dataclass, field

# IRDAI's list of non-payable items (Lists I-IV of the Guidelines on Standardization in Health Insurance), the subset
# that shows up on Indian hospital bills. Matched by keyword against bill line items.
NON_PAYABLE = {
    "admission kit": "Admission kit", "registration": "Registration charges", "gloves": "Gloves",
    "mask": "Mask", "diapers": "Diapers", "toiletries": "Toiletries", "attendant": "Attendant charges",
    "food for attendant": "Attendant food", "telephone": "Telephone charges", "cotton": "Cotton / gauze",
    "documentation": "Documentation charges", "medical records": "Medical records charges",
    "birth certificate": "Certificates", "thermometer": "Thermometer", "slippers": "Slippers",
    "vaporizer": "Vaporizer", "nebulizer kit": "Nebulizer kit", "service charge": "Service charges",
}

ROOM_CATEGORIES = {"General Ward": 1500, "Semi-Private Room": 3000, "Single Private AC": 5000, "Deluxe Room": 7500}

# conditions with a specific waiting period (months from first policy inception). IRDAI Master Circular on
# health insurance products (29 May 2024) caps PED and specific waiting periods at 36 months, moratorium at 60.
SPECIFIC_WAITING = {"H25": ("Cataract", 24), "K40": ("Hernia", 24), "M17": ("Knee replacement", 36),
                    "N20": ("Kidney stones", 24), "K80": ("Gall stones", 24)}
INITIAL_WAITING_DAYS = 30  # illnesses (not accidents) in the first 30 days are not covered
PED_WAITING_MONTHS = 36  # pre-existing diseases
PRE_HOSP_DAYS, POST_HOSP_DAYS = 30, 60

# Treatments a policy excludes outright (ICD-10 prefixes)
EXCLUDED_ICD = {"Z41": "Cosmetic surgery", "F10": "Alcohol related", "Z30": "Sterilisation", "O": "Maternity"}

# documents a reimbursement claim must carry (IRDAI standard claim form checklist)
REQUIRED_DOCS = {
    "reimbursement": ["claim_form", "discharge_summary", "hospital_bill", "payment_receipt", "policy_schedule"],
    "cashless": ["claim_form", "discharge_summary", "hospital_bill", "policy_schedule"],
}
SUPPORTING_DOCS = ["lab_report", "prescription"]
DOC_LABELS = {"claim_form": "Claim form", "discharge_summary": "Discharge summary", "hospital_bill": "Itemised hospital bill",
              "payment_receipt": "Payment receipt", "policy_schedule": "Policy schedule / e-card",
              "lab_report": "Investigation reports", "prescription": "Prescriptions"}


@dataclass
class Plan:
    insurer: str
    product: str
    sum_insured: int
    room_rent: str  # "1% of SI per day" | "Single Private AC" | "No limit"
    copay_pct: int
    tpa: str
    exclusions: list[str] = field(default_factory=list)

    def room_cap_per_day(self) -> int | None:
        if self.room_rent.startswith("1%"):
            return self.sum_insured // 100
        if self.room_rent in ROOM_CATEGORIES:
            return ROOM_CATEGORIES[self.room_rent]
        return None


PLANS = [
    Plan("Star Health", "Family Health Optima", 500000, "1% of SI per day", 0, "Star Health In-house TPA"),
    Plan("HDFC ERGO", "Optima Secure", 1000000, "Single Private AC", 0, "In-house claims"),
    Plan("ICICI Lombard", "Complete Health Insurance", 300000, "1% of SI per day", 10, "ICICI Lombard Health Care"),
    Plan("Niva Bupa", "ReAssure 2.0", 500000, "No limit", 0, "In-house claims"),
    Plan("Care Health", "Care Senior", 500000, "1% of SI per day", 20, "In-house claims"),
]
