"""Reference data for synthetic Indian EMR documents. All people, clinics and IDs are fictional."""
from dataclasses import dataclass, field

MALE_FIRST = ["Aarav", "Rohan", "Gurpreet", "Harjit", "Rajesh", "Amit", "Vikram", "Sandeep", "Arjun", "Karan",
              "Manpreet", "Sunil", "Arvind", "Suresh", "Mohit", "Rahul", "Imran", "Joseph", "Naveen", "Deepak"]
FEMALE_FIRST = ["Priya", "Simran", "Neha", "Anjali", "Harleen", "Kavita", "Pooja", "Sunita", "Meera", "Jaspreet",
                "Ritu", "Divya", "Fatima", "Lakshmi", "Nisha", "Rekha", "Shalini", "Gurleen", "Asha", "Sneha"]
LAST = ["Sharma", "Gupta", "Verma", "Sandhu", "Gill", "Dhillon", "Grewal", "Mehta", "Iyer", "Reddy", "Nair",
        "Khan", "Patel", "Bansal", "Arora", "Malhotra", "Chopra", "Kapoor", "Saini", "Bhatia"]

CITIES = [("Patiala", "Punjab", "147001"), ("Ludhiana", "Punjab", "141001"), ("Amritsar", "Punjab", "143001"),
          ("Mohali", "Punjab", "160062"), ("Chandigarh", "Chandigarh", "160017"), ("Ambala", "Haryana", "133001"),
          ("New Delhi", "Delhi", "110017"), ("Jaipur", "Rajasthan", "302001")]
STREETS = ["House No. {n}, Sector {s}", "#{n}, Model Town", "{n}, Urban Estate Phase {p}", "{n}-B, Tripuri Town",
           "Flat {n}, Green Avenue", "{n}, Gurdev Nagar", "{n}, Civil Lines", "{n}, Shastri Nagar"]
OCCUPATIONS = ["Teacher", "Shopkeeper", "Software Engineer", "Farmer", "Homemaker", "Accountant", "Retired",
               "Bank Clerk", "Driver", "Student", "Nurse", "Electrician", "Civil Engineer", "Tailor"]
RELATIONS = ["Spouse", "Son", "Daughter", "Father", "Mother", "Brother", "Sister"]
INSURERS = ["Star Health", "HDFC ERGO", "ICICI Lombard", "Niva Bupa", "Care Health", "Ayushman Bharat PM-JAY"]
PHARMACIES = ["Apollo Pharmacy", "Jan Aushadhi Kendra", "MedPlus", "Guardian Chemists", "Sehat Medical Store",
              "Wellness Forever"]

CLINICS = [
    {"name": "Arogya Family Clinic", "address": "SCO 14, Leela Bhawan Market, Patiala - 147001", "phone": "0175-2210450"},
    {"name": "Healwell Multispeciality Clinic", "address": "22, Mall Road, Ludhiana - 141001", "phone": "0161-4006123"},
    {"name": "Shivalik Health Centre", "address": "Phase 3B2, Mohali - 160059", "phone": "0172-5091234"},
]
DOCTORS = [
    {"name": "Dr. Anil K. Sharma", "quals": "MBBS, MD (Medicine)", "reg": "PMC 23418"},
    {"name": "Dr. Navneet Kaur", "quals": "MBBS, DNB (Family Medicine)", "reg": "PMC 31877"},
    {"name": "Dr. Sameer Bhalla", "quals": "MBBS, MD, DM (Cardiology)", "reg": "PMC 19055"},
    {"name": "Dr. R. Venkatesh", "quals": "MBBS, MD (Pulmonary Medicine)", "reg": "DMC 45120"},
]
LABS = [
    {"name": "Lifeline Diagnostics & Pathology Lab", "address": "Opp. Bus Stand, Patiala - 147001",
     "phone": "0175-2300911", "pathologist": "Dr. Meenakshi Rao, MD (Pathology)"},
    {"name": "Precision Path Labs", "address": "Ferozepur Road, Ludhiana - 141001",
     "phone": "0161-2775500", "pathologist": "Dr. Harsh Vardhan, MD (Pathology)"},
]
HOSPITAL = {"name": "CityCare Multispeciality Hospital", "address": "Rajpura Road, Patiala - 147001",
            "phone": "0175-5012000"}


@dataclass(frozen=True)
class Med:
    brand: str  # as written on a prescription
    generic: str  # active ingredients, " + " separated, lowercase
    strength: str
    form: str  # Tab. / Cap. / Inh. / Syp.
    classes: tuple[str, ...] = ()  # for allergy cross-checks


MEDS = {m.brand: m for m in [
    Med("Glycomet 500", "metformin", "500 mg", "Tab."),
    Med("Glycomet GP 1", "metformin + glimepiride", "500 mg / 1 mg", "Tab.", ("sulfonylurea",)),
    Med("Janumet 50/500", "sitagliptin + metformin", "50 mg / 500 mg", "Tab."),
    Med("Telma 40", "telmisartan", "40 mg", "Tab."),
    Med("Amlong 5", "amlodipine", "5 mg", "Tab."),
    Med("Metpure XL 25", "metoprolol", "25 mg", "Tab."),
    Med("Atorva 10", "atorvastatin", "10 mg", "Tab."),
    Med("Atorva 40", "atorvastatin", "40 mg", "Tab."),
    Med("Rosuvas 10", "rosuvastatin", "10 mg", "Tab."),
    Med("Thyronorm 50", "levothyroxine", "50 mcg", "Tab."),
    Med("Foracort 200", "formoterol + budesonide", "6 mcg / 200 mcg", "Inh."),
    Med("Montair LC", "montelukast + levocetirizine", "10 mg / 5 mg", "Tab."),
    Med("Ecosprin 75", "aspirin", "75 mg", "Tab.", ("nsaid", "salicylate")),
    Med("Clopilet 75", "clopidogrel", "75 mg", "Tab."),
    Med("Pan 40", "pantoprazole", "40 mg", "Tab."),
    Med("Omez 20", "omeprazole", "20 mg", "Cap."),
    Med("Warf 5", "warfarin", "5 mg", "Tab."),
    Med("Lasix 40", "furosemide", "40 mg", "Tab.", ("sulfonamide_nonantibiotic",)),
    Med("Aldactone 25", "spironolactone", "25 mg", "Tab."),
    Med("Zyloric 100", "allopurinol", "100 mg", "Tab."),
    Med("Dolo 650", "paracetamol", "650 mg", "Tab."),
    Med("Combiflam", "ibuprofen + paracetamol", "400 mg / 325 mg", "Tab.", ("nsaid",)),
    Med("Brufen 400", "ibuprofen", "400 mg", "Tab.", ("nsaid",)),
    Med("Augmentin 625 Duo", "amoxicillin + clavulanic acid", "500 mg / 125 mg", "Tab.", ("penicillin", "beta_lactam")),
    Med("Mox 500", "amoxicillin", "500 mg", "Cap.", ("penicillin", "beta_lactam")),
    Med("Azithral 500", "azithromycin", "500 mg", "Tab.", ("macrolide",)),
    Med("Claribid 500", "clarithromycin", "500 mg", "Tab.", ("macrolide",)),
    Med("Septran DS", "sulfamethoxazole + trimethoprim", "800 mg / 160 mg", "Tab.", ("sulfonamide",)),
    Med("Taxim-O 200", "cefixime", "200 mg", "Tab.", ("cephalosporin", "beta_lactam")),
    Med("Allegra 120", "fexofenadine", "120 mg", "Tab."),
    Med("Ondem 4", "ondansetron", "4 mg", "Tab."),
    Med("Sorbitrate 5", "isosorbide dinitrate", "5 mg", "Tab."),
    Med("Shelcal 500", "calcium carbonate + vitamin d3", "500 mg / 250 IU", "Tab."),
    Med("Moxicip Eye Drops", "moxifloxacin", "0.5%", "Drops"),
    Med("Pred Forte Eye Drops", "prednisolone acetate", "1%", "Drops"),
]}


@dataclass(frozen=True)
class Order:
    brand: str
    frequency: str  # Indian notation: morning-afternoon-night
    timing: str
    duration: str
    dose: str = "1 tab"

    @property
    def med(self) -> Med:
        return MEDS[self.brand]


@dataclass(frozen=True)
class Condition:
    key: str
    name: str
    icd10: str
    meds: tuple[Order, ...]
    intake_label: str | None = None  # matching checkbox on the intake form


CONDITIONS = {c.key: c for c in [
    Condition("t2dm", "Type 2 Diabetes Mellitus", "E11.9",
              (Order("Glycomet GP 1", "1-0-0", "before breakfast", "30 days"),), "Diabetes"),
    Condition("htn", "Essential Hypertension", "I10",
              (Order("Telma 40", "1-0-0", "after breakfast", "30 days"),), "Hypertension"),
    Condition("dyslip", "Dyslipidemia", "E78.5", (Order("Atorva 10", "0-0-1", "after dinner", "30 days"),)),
    Condition("hypothyroid", "Hypothyroidism", "E03.9",
              (Order("Thyronorm 50", "1-0-0", "empty stomach", "30 days"),), "Thyroid Disorder"),
    Condition("asthma", "Bronchial Asthma", "J45.909",
              (Order("Foracort 200", "1-0-1", "2 puffs, rinse mouth", "30 days", "2 puffs"),
               Order("Montair LC", "0-0-1", "after dinner", "30 days")), "Asthma"),
    Condition("cad", "Coronary Artery Disease", "I25.10",
              (Order("Ecosprin 75", "0-1-0", "after lunch", "continue"),
               Order("Clopilet 75", "0-1-0", "after lunch", "continue"),
               Order("Atorva 40", "0-0-1", "after dinner", "continue")), "Heart Disease"),
    Condition("gerd", "Gastro-oesophageal Reflux Disease", "K21.9",
              (Order("Omez 20", "1-0-0", "before breakfast", "30 days"),)),
    Condition("af", "Atrial Fibrillation", "I48.91",
              (Order("Warf 5", "0-0-1", "same time daily", "continue"),
               Order("Metpure XL 25", "1-0-0", "after breakfast", "continue")), "Heart Disease"),
    Condition("hf", "Heart Failure with reduced EF", "I50.20",
              (Order("Lasix 40", "1-0-0", "morning", "continue"),
               Order("Aldactone 25", "1-0-0", "after breakfast", "continue")), "Heart Disease"),
    Condition("gout", "Gout", "M10.9", (Order("Zyloric 100", "0-0-1", "after dinner", "30 days"),)),
]}


@dataclass(frozen=True)
class Episode:
    """An acute visit: complaint, diagnosis and the drugs prescribed for it."""
    key: str
    complaint: str
    diagnosis: str
    icd10: str
    meds: tuple[Order, ...]


EPISODES = {e.key: e for e in [
    Episode("pharyngitis", "Sore throat and fever for 3 days", "Acute Pharyngitis", "J02.9",
            (Order("Augmentin 625 Duo", "1-0-1", "after food", "5 days"), Order("Dolo 650", "SOS", "if fever > 100 F", "3 days"))),
    Episode("uti", "Burning micturition for 4 days", "Urinary Tract Infection", "N39.0",
            (Order("Septran DS", "1-0-1", "after food", "5 days"),)),
    Episode("uti_cef", "Burning micturition for 2 days", "Urinary Tract Infection", "N39.0",
            (Order("Taxim-O 200", "1-0-1", "after food", "7 days"),)),
    Episode("backpain", "Low back pain for 1 week", "Mechanical Low Back Pain", "M54.5",
            (Order("Brufen 400", "1-0-1", "after food", "5 days"), Order("Pan 40", "1-0-0", "before breakfast", "5 days"))),
    Episode("fever", "Fever with body ache for 2 days", "Viral Fever", "R50.9",
            (Order("Dolo 650", "1-1-1", "after food", "3 days"),)),
    Episode("bronchitis", "Productive cough for 1 week", "Acute Bronchitis", "J20.9",
            (Order("Claribid 500", "1-0-1", "after food", "7 days"),)),
    Episode("bronchitis_azi", "Cough with mild fever for 5 days", "Acute Bronchitis", "J20.9",
            (Order("Azithral 500", "1-0-0", "1 hour before food", "3 days"),)),
    Episode("allergic_rhinitis", "Sneezing and running nose", "Allergic Rhinitis", "J30.9",
            (Order("Allegra 120", "0-0-1", "after dinner", "10 days"),)),
    Episode("dyspepsia", "Burning epigastric pain after meals", "Dyspepsia", "K30",
            (Order("Omez 20", "1-0-0", "before breakfast", "14 days"),)),
    Episode("gout_flare", "Painful swollen right big toe", "Acute Gout Flare", "M10.9",
            (Order("Combiflam", "1-0-1", "after food", "5 days"),)),
]}

ALLERGENS = {  # substance -> (allergy classes it covers, typical reaction)
    "Penicillin": (("penicillin",), "Skin rash"),
    "Sulfa drugs": (("sulfonamide",), "Hives"),
    "NSAIDs": (("nsaid",), "Bronchospasm"),
    "Aspirin": (("salicylate", "nsaid"), "Urticaria"),
    "Peanuts": ((), "Swelling of lips"),
    "Latex": ((), "Contact dermatitis"),
}


@dataclass(frozen=True)
class LabTest:
    panel: str
    name: str
    unit: str
    low: float | None
    high: float | None
    decimals: int = 1

    def ref_text(self) -> str:
        if self.low is None:
            return f"< {self.high:g}"
        if self.high is None:
            return f"> {self.low:g}"
        return f"{self.low:g} - {self.high:g}"


LAB_TESTS = {t.name: t for t in [
    LabTest("COMPLETE BLOOD COUNT", "Haemoglobin", "g/dL", 12.0, 16.5),
    LabTest("COMPLETE BLOOD COUNT", "Total Leucocyte Count", "cells/cumm", 4000, 11000, 0),
    LabTest("COMPLETE BLOOD COUNT", "Platelet Count", "lakhs/cumm", 1.5, 4.5, 2),
    LabTest("DIABETES PROFILE", "Fasting Blood Sugar", "mg/dL", 70, 100, 0),
    LabTest("DIABETES PROFILE", "Post Prandial Blood Sugar", "mg/dL", 70, 140, 0),
    LabTest("DIABETES PROFILE", "HbA1c", "%", 4.0, 5.6),
    LabTest("LIPID PROFILE", "Total Cholesterol", "mg/dL", None, 200, 0),
    LabTest("LIPID PROFILE", "Triglycerides", "mg/dL", None, 150, 0),
    LabTest("LIPID PROFILE", "HDL Cholesterol", "mg/dL", 40, None, 0),
    LabTest("LIPID PROFILE", "LDL Cholesterol", "mg/dL", None, 100, 0),
    LabTest("KIDNEY FUNCTION TEST", "Blood Urea", "mg/dL", 15, 40, 0),
    LabTest("KIDNEY FUNCTION TEST", "Serum Creatinine", "mg/dL", 0.6, 1.3, 2),
    LabTest("KIDNEY FUNCTION TEST", "Serum Uric Acid", "mg/dL", 3.5, 7.2),
    LabTest("ELECTROLYTES", "Serum Sodium", "mmol/L", 135, 145, 0),
    LabTest("ELECTROLYTES", "Serum Potassium", "mmol/L", 3.5, 5.1),
    LabTest("LIVER FUNCTION TEST", "SGOT (AST)", "U/L", 5, 40, 0),
    LabTest("LIVER FUNCTION TEST", "SGPT (ALT)", "U/L", 7, 56, 0),
    LabTest("LIVER FUNCTION TEST", "Total Bilirubin", "mg/dL", 0.3, 1.2),
    LabTest("THYROID PROFILE", "TSH", "uIU/mL", 0.4, 4.0, 2),
    LabTest("THYROID PROFILE", "Free T4", "ng/dL", 0.8, 1.8, 2),
]}

PANELS_FOR = {  # which panels each condition is monitored with
    "t2dm": ["DIABETES PROFILE", "KIDNEY FUNCTION TEST"],
    "htn": ["KIDNEY FUNCTION TEST", "ELECTROLYTES"],
    "dyslip": ["LIPID PROFILE", "LIVER FUNCTION TEST"],
    "hypothyroid": ["THYROID PROFILE"],
    "cad": ["LIPID PROFILE"],
    "hf": ["KIDNEY FUNCTION TEST", "ELECTROLYTES"],
    "gout": ["KIDNEY FUNCTION TEST"],
    "af": ["COMPLETE BLOOD COUNT"],
}

# Value drift for monitored conditions: (start, end) across successive reports, i.e. a treatment effect
ABNORMAL = {
    "t2dm": {"Fasting Blood Sugar": (168, 122), "Post Prandial Blood Sugar": (246, 168), "HbA1c": (8.9, 7.1)},
    "dyslip": {"Total Cholesterol": (246, 182), "LDL Cholesterol": (168, 98), "Triglycerides": (212, 148)},
    "hypothyroid": {"TSH": (8.6, 2.9)},
    "hf": {"Serum Potassium": (5.0, 5.8), "Serum Creatinine": (1.3, 1.6)},  # rising K on ARB + spironolactone
    "gout": {"Serum Uric Acid": (9.1, 6.4)},
}


@dataclass
class Scenario:
    """A hand-picked patient story that guarantees each alert type appears in the data."""
    conditions: list[str]
    allergies: list[str] = field(default_factory=list)
    episodes: list[str] = field(default_factory=list)
    admission: str | None = None
    expected_alerts: list[str] = field(default_factory=list)


SCENARIOS = [
    Scenario(["t2dm", "htn"], ["Penicillin"], ["pharyngitis"], None,
             ["allergy: Penicillin vs Augmentin 625 Duo (amoxicillin)"]),
    Scenario(["cad", "gerd"], [], ["dyspepsia"], "nstemi",
             ["interaction: clopidogrel + omeprazole"]),
    Scenario(["af", "cad"], [], ["fever"], None, ["interaction: warfarin + aspirin"]),
    Scenario(["htn", "hf"], [], ["allergic_rhinitis"], "adhf",
             ["interaction: telmisartan + spironolactone", "lab: Serum Potassium high"]),
    Scenario(["dyslip"], [], ["bronchitis"], None, ["interaction: atorvastatin + clarithromycin"]),
    Scenario(["hypothyroid"], ["Sulfa drugs"], ["uti"], None, ["allergy: Sulfa drugs vs Septran DS"]),
    Scenario(["gout"], ["NSAIDs"], ["gout_flare"], None, ["allergy: NSAIDs vs Combiflam (ibuprofen)"]),
    Scenario(["asthma"], ["Peanuts"], ["bronchitis_azi"], "pneumonia", []),
    Scenario(["t2dm", "dyslip"], [], ["uti_cef"], None, []),
    Scenario([], ["Latex"], ["fever"], "dengue", []),
]

ADMISSIONS = {
    "nstemi": {
        "diagnosis": "Non-ST Elevation Myocardial Infarction (NSTEMI)", "icd10": "I21.4", "days": 5,
        "complaint": "retrosternal chest pain radiating to the left arm with sweating for 2 hours",
        "course": "ECG showed ST depression in leads V4-V6 and Troponin I was elevated. Patient was managed with "
                  "dual antiplatelets, high-intensity statin, low molecular weight heparin and beta blocker. Coronary "
                  "angiography showed 80% stenosis of LAD and PTCA with a drug-eluting stent was done. Post procedure "
                  "course was uneventful.",
        "procedures": "Coronary angiography; PTCA with drug-eluting stent to LAD",
        "meds": [Order("Ecosprin 75", "0-1-0", "after lunch", "continue"),
                 Order("Clopilet 75", "0-1-0", "after lunch", "1 year"),
                 Order("Atorva 40", "0-0-1", "after dinner", "continue"),
                 Order("Metpure XL 25", "1-0-0", "after breakfast", "continue"),
                 Order("Sorbitrate 5", "SOS", "sublingual for chest pain", "as needed")],
    },
    "adhf": {
        "diagnosis": "Acute Decompensated Heart Failure", "icd10": "I50.21", "days": 6,
        "complaint": "breathlessness on minimal exertion, orthopnoea and bilateral pedal oedema for 1 week",
        "course": "Chest X-ray showed pulmonary congestion; 2D echo showed LVEF 30%. Treated with IV diuretics, "
                  "fluid and salt restriction. Breathlessness improved and oedema settled. Serum potassium on "
                  "discharge 5.4 mmol/L - to be monitored.",
        "procedures": "2D Echocardiography",
        "meds": [Order("Lasix 40", "1-0-0", "morning", "continue"),
                 Order("Aldactone 25", "1-0-0", "after breakfast", "continue"),
                 Order("Telma 40", "1-0-0", "after breakfast", "continue"),
                 Order("Metpure XL 25", "1-0-0", "after breakfast", "continue")],
    },
    "pneumonia": {
        "diagnosis": "Community Acquired Pneumonia (Right Lower Lobe)", "icd10": "J18.9", "days": 4,
        "complaint": "high grade fever, cough with yellow sputum and breathlessness for 5 days",
        "course": "Chest X-ray showed right lower zone consolidation. TLC was raised. Treated with IV antibiotics, "
                  "nebulisation and oxygen support for 2 days. Fever subsided by day 3 and patient was shifted to oral "
                  "antibiotics.",
        "procedures": "Nil",
        "meds": [Order("Taxim-O 200", "1-0-1", "after food", "5 days"),
                 Order("Azithral 500", "1-0-0", "1 hour before food", "3 days"),
                 Order("Foracort 200", "1-0-1", "2 puffs", "continue", "2 puffs"),
                 Order("Dolo 650", "SOS", "if fever", "5 days")],
    },
    "dengue": {
        "diagnosis": "Dengue Fever with Thrombocytopenia", "icd10": "A90", "days": 4,
        "complaint": "high grade fever with chills, body ache and retro-orbital pain for 4 days",
        "course": "NS1 antigen was positive. Platelet count fell to 0.62 lakhs/cumm on day 2 and recovered with "
                  "IV fluids and supportive care. No bleeding manifestations. Platelets on discharge 1.35 lakhs/cumm.",
        "procedures": "Nil",
        "meds": [Order("Dolo 650", "1-1-1", "after food", "5 days"),
                 Order("Ondem 4", "SOS", "for vomiting", "3 days")],
    },
    "appendicitis": {
        "diagnosis": "Acute Appendicitis", "icd10": "K35.80", "days": 3,
        "complaint": "pain in right lower abdomen with vomiting and low grade fever for 1 day",
        "course": "USG abdomen showed inflamed appendix of 9 mm with periappendiceal fluid. Laparoscopic "
                  "appendicectomy was done under general anaesthesia. Post operative period was uneventful. "
                  "Patient tolerated oral diet on day 1 and was ambulatory.",
        "procedures": "Laparoscopic appendicectomy",
        "meds": [Order("Taxim-O 200", "1-0-1", "after food", "5 days"),
                 Order("Pan 40", "1-0-0", "before breakfast", "5 days"),
                 Order("Dolo 650", "SOS", "for pain", "5 days")],
    },
    "cataract": {
        "diagnosis": "Senile Cataract Right Eye", "icd10": "H25.9", "days": 1,
        "complaint": "gradual painless diminution of vision in the right eye for 8 months",
        "course": "Visual acuity right eye 6/36. Phacoemulsification with foldable intraocular lens implantation "
                  "was done under local anaesthesia. Post operative vision 6/9. No complications.",
        "procedures": "Phacoemulsification with IOL implantation (right eye)",
        "meds": [Order("Moxicip Eye Drops", "1-1-1", "right eye", "14 days", "1 drop"),
                 Order("Pred Forte Eye Drops", "1-1-1", "right eye", "21 days", "1 drop")],
    },
}

