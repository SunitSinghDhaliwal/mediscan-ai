"""The two encounter-form templates of the team's EMR dataset, redrawn with complete ground truth.

`patient_encounter_form` - event first-aid form (MGM template): demographics, triage, vitals grid,
clinical impression / treatment / disposition checkboxes.  `encounter_form_child` - child services
encounter form: service checkboxes per area, diagnoses, procedures, immunizations, prescriptions.
Every value and every checkbox is labeled; values are never drawn over printed labels.
"""
from __future__ import annotations

import datetime as dt
import random

from .canvas import HAND, INKS, Canvas
from .catalog import FEMALE_FIRST, LAST, MALE_FIRST

W, H = 1275, 1650

EVENTS = ["State Fair", "City Marathon", "Rally Downtown", "Music Festival", "Gurpurab Mela", "Kabaddi Cup",
          "Book Fair", "Diwali Carnival", "Half Marathon", "Food Festival"]
COMPLAINTS = ["Minor burn", "Dizziness after heat exposure", "Allergic reaction", "Ankle sprain", "Laceration on hand",
              "Chest discomfort", "Headache", "Nausea and vomiting", "Fall from stage", "Asthma attack",
              "Dehydration", "Insect bite", "Nose bleed", "Fainting episode", "Knee abrasion"]
HISTORIES = ["Patient was standing in sun for 3 hours before onset.", "Slipped on wet floor near food stalls.",
             "Ate street food 2 hours ago, then vomiting twice.", "Known asthmatic, forgot inhaler at home.",
             "Burn from hot oil at stall, cooled with water.", "Felt light headed while queueing, no LOC.",
             "Twisted ankle while running at 10 km mark.", "Bee sting on left forearm with local swelling.",
             "Cut on palm from broken glass, bleeding controlled.", "Headache since morning, took no medicine."]
PAST = ["None reported", "Diabetes Type 2", "Hypertension", "Asthma", "Epilepsy", "Hypothyroidism", "Heart disease"]
MEDS = ["None", "Metformin", "Lisinopril", "Telmisartan", "Salbutamol inhaler", "Levothyroxine", "Atorvastatin",
        "Amlodipine"]
ALLERGIES = ["None known", "Penicillin", "Sulfa drugs", "Latex", "Peanuts", "Aspirin", "NSAIDs"]
PROVIDER_LEVELS = ["EMR", "PCP", "SFA", "OFA 3", "LPN", "RN", "NP", "MD", "Physio"]
LOCATIONS = ["Gate 3 First Aid", "Mobile Unit 2", "Stage Right Aid Station", "Main Medical Tent", "North Gate Booth",
             "Finish Line Tent"]
PHYSICIANS = ["Dr. Sharma", "Dr. Kaur", "Dr. Bhalla", "Dr. Gill", "Dr. Mehta", "Dr. Iyer", "Dr. Sandhu"]
FINDINGS = ["Alert, oriented, mild dehydration noted.", "Swelling over lateral malleolus, no deformity.",
            "Superficial burn 3 cm on right forearm.", "Wheeze bilateral, speaking full sentences.",
            "2 cm laceration, edges clean, no foreign body.", "Skin warm and flushed, pulse regular."]
INSTRUCTIONS = ["Continue meds as directed", "Rest, ice, follow up if worsens", "Keep wound clean and dry",
                "Drink plenty of fluids", "See family doctor in 2 days", "Return if symptoms recur"]
IV_MEDS = ["Ventolin neb", "ORS 200 ml", "Paracetamol 500 mg", "Cetirizine 10 mg", "NS 500 ml IV", "Ondansetron 4 mg"]

IMPRESSIONS = ["Abrasion", "Blister", "Chest Pain", "Concussion", "Contusion", "Dental", "Dislocation", "Dizziness",
               "Fracture", "Hyperthermia", "Hypothermia", "Intoxication", "Other"]
TREATMENTS_L = ["Antacid", "Counselling", "Ibuprofen", "Immobilization", "R.I.C.E", "Sling", "Other"]
TREATMENTS_R = ["Splint/Taping/Tensor", "Stretching", "Tylenol", "Vaseline", "Wound Management", "Other", "Other"]
ACUITY = ["Black", "Red", "Yellow", "Green", "White"]
FOLLOW_UP = ["Event Medical Team", "ER", "Family Physician/Clinic", "Other"]
DISPOSITION = ["Returned to Event/work", "Left Event (private vehicle)", "Left Event (taxi)",
               "Left Event (event staff)", "Ambulance Transport", "Air Evacuation", "AMA", "Other"]
VITAL_ROWS = [("time", "Time"), ("temp", "Temp."), ("pulse", "Pulse"), ("bp", "B.P."), ("rr", "R.R."),
              ("sao2", "SaO2"), ("glucose", "Glucose"), ("gcs", "GCS")]

ADULT_GROUPS = {"gender": "one", "triage": "one", "impression": "many", "treatment": "many",
                "discharge_acuity": "one", "follow_up": "many", "disposition": "one", "prevented_visit": "one"}


def _phone(rng: random.Random) -> str:
    return f"+91 {rng.choice('6789')}{rng.randint(1000, 9999)} {rng.randint(10000, 99999)}"


def _name(rng: random.Random) -> tuple[str, str, str]:
    sex = rng.choice(["Male", "Female"])
    return rng.choice(MALE_FIRST if sex == "Male" else FEMALE_FIRST), rng.choice(LAST), sex


def _maybe(rng: random.Random, p: float, value: str) -> str:
    return value if rng.random() < p else ""


def _vitals(rng: random.Random, n_filled: int) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {k: [""] * 3 for k, _ in VITAL_ROWS}
    t = dt.datetime(2026, 1, 1, rng.randint(7, 20), rng.randint(0, 59))
    for i in range(n_filled):
        t += dt.timedelta(minutes=rng.randint(10, 50))
        vals = {"time": t.strftime("%H:%M"), "temp": f"{rng.uniform(36.2, 38.6):.1f}", "pulse": str(rng.randint(55, 128)),
                "bp": f"{rng.randint(95, 165)}/{rng.randint(58, 98)}", "rr": str(rng.randint(10, 26)),
                "sao2": str(rng.randint(88, 100)), "glucose": str(rng.randint(68, 240)), "gcs": str(rng.randint(12, 15))}
        for k, v in vals.items():
            if k == "time" or rng.random() < 0.85:
                out[k][i] = v
    return out


def adult(rng: random.Random, hand: str | None = None) -> tuple[Canvas, dict]:
    c = Canvas(W, H, hand=hand or rng.choice(list(HAND)), ink=rng.choice(INKS), tick=rng.choice(["x", "tick", "fill"]))
    first, last, sex = _name(rng)
    when = dt.datetime(rng.randint(2024, 2026), rng.randint(1, 12), rng.randint(1, 28), rng.randint(6, 22),
                       rng.randint(0, 59))
    dob = dt.date(rng.randint(1950, 2018), rng.randint(1, 12), rng.randint(1, 28))
    age = when.year - dob.year - ((when.month, when.day) < (dob.month, dob.day))

    c.text(W / 2, 32, "Patient Encounter Form", 30, "bold", anchor="ma")
    c.line(68, 80, W - 50, 84, 2)
    c.text(480, 92, "Event:", 17, "bold")
    c.line(548, 110, 905, 110)
    c.value("event", rng.choice(EVENTS), 556, 89, 17, max_w=340)

    # ---- left column: demographics -----------------------------------------------------------
    x = 66
    c.labeled("date_time", "DATE & TIME (24hr)", when.strftime("%d-%m-%Y %H:%M"), x, 136, 17, 16, "bold")
    rows = [("last", "Last Name:", last), ("first", "First Name:", first), ("phone", "Phone #:", _phone(rng))]
    for i, (k, lab, v) in enumerate(rows):
        c.labeled(k, lab, v, x, 166 + i * 28, 16, 17)
    c.labeled("age", "Age:", str(age), x, 250, 16, 17, max_w=130)
    bx = 268
    for opt in ["Female", "Male", "Transgender"]:
        bx = c.checkbox("gender", opt, opt == sex, bx, 251, 15, label_size=13) + 16
    c.labeled("dob", "DOB*:", _maybe(rng, 0.9, dob.strftime("%d/%m/%Y")), x, 280, 16, 17, max_w=180)
    c.labeled("phn", "PHN*:", _maybe(rng, 0.85, str(rng.randint(10**9, 10**10 - 1))), 326, 280, 16, 17, max_w=240)
    c.labeled("physician", "Family Physician*:", _maybe(rng, 0.85, rng.choice(PHYSICIANS)), x, 310, 16, 17)

    c.labeled("category", "PATIENT CATEGORY", rng.choice("AEPSU"), x, 350, 17, 17, "bold", max_w=100)
    c.text(x, 374, "(A=Athlete, E=Event Staff, P=Performer, S=Spectator, U=Unknown)", 11)
    c.labeled("participant_id", "PARTICIPANT ID", str(rng.randint(1000, 9999)), x, 394, 17, 17, "bold", max_w=150)
    c.text(x, 416, "(Race/Bib Number)", 11)
    c.text(x, 440, "TRIAGE ACUITY SCALE**", 17, "bold")
    triage = rng.choice(ACUITY)
    bx = x
    for opt in ACUITY:
        bx = c.checkbox("triage", opt, opt == triage, bx, 463, 15) + 26
    complaint = rng.choice(COMPLAINTS)
    c.labeled("complaint", "PRESENTING COMPLAINT", complaint, x, 504, 17, 17, "bold", max_w=290)
    c.text(x, 545, "HISTORY", 17, "bold")
    c.multiline("history", " ".join(rng.sample(HISTORIES, rng.choice([1, 2]))), x, 562, 590, 26, 4, 16)
    for i, (k, lab, pool) in enumerate([("past_history", "Past History", PAST), ("medications", "Medications", MEDS),
                                        ("allergies", "Allergies", ALLERGIES)]):
        c.labeled(k, lab, rng.choice(pool), x - 4, 680 + i * 30, 16, 17, gap=30)

    c.text(60, 784, "Level of Consciousness", 17, "bold")
    c.text(90, 806, "(AVPU)", 11)
    c.value("avpu", rng.choice("AVPU"), 150, 822, 17, max_w=60)

    # vitals grid
    gx0, gy0, gx1 = 256, 788, 674
    c.rect(gx0, gy0, gx1, 1036)
    c.text((gx0 + gx1) / 2, 796, "VITAL SIGNS", 17, "bold", anchor="ma")
    cols = [372, 484, 594]
    for j, cx in enumerate(cols):
        c.text(cx + 4, 822, f"#{j + 1}", 12)
    vitals = _vitals(rng, rng.choice([2, 3, 3]))
    for i, (k, lab) in enumerate(VITAL_ROWS):
        y = 842 + i * 24
        c.text(262, y + 2, lab, 12)
        c.line(260, y + 22, 668, y + 22)
        for j, cx in enumerate(cols):
            c.value(f"vitals.{k}.{j + 1}", vitals[k][j], cx, y - 2, 16, max_w=100)

    c.text(58, 1046, "PHYSICAL FINDINGS", 17, "bold")
    c.multiline("physical_findings", _maybe(rng, 0.85, rng.choice(FINDINGS)), 58, 1064, 600, 26, 3, 16)

    # ---- right column -------------------------------------------------------------------------
    rx = 668
    c.text(rx, 146, "CLINICAL IMPRESSION OF CARE PROVIDER", 17, "bold")
    imp = set(rng.sample(IMPRESSIONS[:-1], rng.choice([1, 1, 2])))
    other_imp = rng.random() < 0.2
    grid = [IMPRESSIONS[i::3] for i in range(3)]  # three columns
    for col, opts in enumerate(grid):
        for r, opt in enumerate(opts):
            if opt == "Other":
                continue
            c.checkbox("impression", opt, opt in imp, rx + col * 185, 170 + r * 24, 14, label_size=13)
    c.checkbox("impression", "Other", other_imp, rx, 266, 14, label_size=13)
    c.line(736, 286, W - 52, 286)
    c.value("impression_other", rng.choice(["Sunburn", "Panic attack", "Muscle cramp"]) if other_imp else "",
            745, 262, 16, max_w=420)

    c.text(rx - 2, 312, "MEDICATION or IV GIVEN", 17, "bold")
    c.rect(665, 336, 1220, 426)
    c.line(755, 336, 755, 426)
    c.line(955, 336, 955, 426)
    c.line(665, 366, 1220, 366)
    c.line(665, 396, 1220, 396)
    for xx, lab in ((675, "Time:"), (765, "Medication/IV"), (965, "Provider Name:")):
        c.text(xx, 342, lab, 13)
    attendant = f"{rng.choice(MALE_FIRST + FEMALE_FIRST)} {rng.choice(LAST)}"
    n_iv = rng.choice([0, 1, 1, 2])
    for r in range(2):
        y = 368 + r * 30
        on = r < n_iv
        c.value(f"iv.{r + 1}.time", f"{rng.randint(6, 22):02d}:{rng.randint(0, 59):02d}" if on else "", 670, y, 16, 80)
        c.value(f"iv.{r + 1}.medication", rng.choice(IV_MEDS) if on else "", 760, y, 16, 190)
        c.value(f"iv.{r + 1}.provider", attendant if on else "", 960, y, 16, 255)

    c.text(rx - 4, 444, "TREATMENT & SERVICES PROVIDED", 17, "bold")
    treat = set(rng.sample(range(14), rng.choice([1, 2, 2, 3])))
    for i, opt in enumerate(TREATMENTS_L):
        c.checkbox("treatment", f"{opt}" if opt != "Other" else "Other", i in treat, rx - 4, 467 + i * 22, 13)
    for i, opt in enumerate(TREATMENTS_R):
        c.checkbox("treatment", opt, (i + 7) in treat, 944, 469 + i * 22, 13)

    c.text(rx - 6, 636, "DISCHARGE ACUITY SCALE**", 17, "bold")
    dis_acu = rng.choice(ACUITY)
    bx = rx - 6
    for opt in ACUITY:
        bx = c.checkbox("discharge_acuity", opt, opt == dis_acu, bx, 657, 13) + 20

    c.text(rx - 6, 696, "FOLLOW-UP", 17, "bold")
    fu = rng.sample(FOLLOW_UP, rng.choice([1, 1, 2]))
    for i, opt in enumerate(FOLLOW_UP):
        c.checkbox("follow_up", opt, opt in fu, rx - 6, 717 + i * 22, 13)
    c.text(940, 698, "DISPOSITION", 17, "bold")
    disp = rng.choice(DISPOSITION[:-1])
    for i, opt in enumerate(DISPOSITION):
        c.checkbox("disposition", opt, opt == disp, 940, 719 + i * 22, 13)

    c.labeled("discharge_instructions", "DISCHARGE INSTRUCTIONS", rng.choice(INSTRUCTIONS), 660, 910, 16, 16,
              "bold", underline_to=W - 50)
    c.text(660, 950, "ADDITIONAL NOTES", 16, "bold")
    c.multiline("additional_notes", _maybe(rng, 0.4, rng.choice(FINDINGS)), 660, 966, W - 712, 24, 3, 15)
    c.text(658, 1056, "Did the care provided on site prevent a visit to another medical", 12)
    c.text(658, 1072, "facility (i.e. hospital, clinic, family doctor)?", 12)
    prev = rng.choice(["Yes", "No"])
    c.checkbox("prevented_visit", "Yes", prev == "Yes", 1000, 1070, 13)
    c.checkbox("prevented_visit", "No", prev == "No", 1078, 1070, 13)
    c.labeled("provider_level", "LEVEL OF TRAINING OF CARE PROVIDER***", rng.choice(PROVIDER_LEVELS), 656, 1100,
              16, 16, "bold", max_w=170)
    c.labeled("location", "LOCATION CARE WAS PROVIDED", rng.choice(LOCATIONS), 656, 1130, 16, 16, "bold", max_w=270)
    c.labeled("discharge_time", "DISCHARGE TIME",
              f"{(when + dt.timedelta(minutes=rng.randint(20, 180))):%H:%M}", 656, 1160, 16, 16, "bold", max_w=120)
    c.labeled("attendant", "Name of Attendant (please PRINT)", attendant, 656, 1194, 16, 16, "bold", max_w=240)
    c.labeled("signature", "Signature of Attendant", f"{attendant[0]}. {attendant.split()[-1]}", 656, 1228, 16, 18,
              "bold", max_w=290)

    c.rect(52, 1420, 666, 1588)
    for i, s in enumerate(["*DOB, PHN, Family Physician (Optional)", "**Triage/Discharge Acuity Scale Level",
                           "Black/Deceased - obvious non-survivable injury",
                           "Red/Emergent - critical, resuscitation, chest pain, collapse",
                           "Yellow/Urgent - overdose no ABC compromise, SOB",
                           "Green/Minor - assessment required, wound care, prescriptions",
                           "White/Dispensary - product requests, customer service"]):
        c.text(62, 1426 + i * 15, s, 11)
    c.text(62, 1546, "***Level of Training of Care Provider", 11)
    c.text(62, 1564, "PCP, SFA, OFA #, EMR, LPN, RN, NP, MD, Chiro, Physio, etc.", 11)
    c.text(502, 1428, "MGM Pt. ID:", 12)
    c.value("mgm_pt_id", str(rng.randint(10000, 99999)), 512, 1458, 16, max_w=140)
    c.text(502, 1512, "RA ID:", 12)
    c.value("ra_id", str(rng.randint(1000, 9999)), 512, 1540, 16, max_w=140)
    c.text(1172, 1628, "2011", 12)

    truth = c.truth(ADULT_GROUPS)
    return c, truth


# ---- child encounter form -----------------------------------------------------------------------------
CHILD_AREAS = {
    "medical": ["7 day Medical Screening", "30 day Comprehensive Exam", "Emergency Room Visit", "Sick Visit",
                "Well Child Visit", "Immunization", "Follow-up (Describe below)", "Surgery"],
    "dental": ["Oral Exam/Cleaning", "Follow-Up", "Orthodontia (Braces)", "Surgery"],
    "behavioral": ["Psych Evaluation", "Follow-Up", "Medication", "Crisis Evaluation"],
    "vision": ["Evaluation", "Follow-Up"],
    "hearing": ["Evaluation", "Follow-Up"],
}
CHILD_DX = ["ADHD", "Asthma", "Otitis media", "Iron deficiency anaemia", "Dental caries", "Myopia", "Eczema",
            "Speech delay", "Allergic rhinitis", "Viral fever"]
CHILD_PROC = ["Strep test - negative", "CBC done - Hb 10.2", "Hearing screen - pass", "Vision test 6/9 both eyes",
              "Dental X-ray", "Nebulisation given", "Ear wax removal"]
CHILD_IMM = ["Varicella", "MMR booster", "DPT booster", "Hepatitis B", "Typhoid conjugate", "Influenza", "HPV dose 1"]
CHILD_RX = ["Amoxicillin 250mg TID x10d", "Paracetamol syrup 5ml SOS", "Salbutamol inhaler 2 puffs SOS",
            "Iron syrup 5ml OD x30d", "Cetirizine 5mg OD x5d", "Methylphenidate 5mg OD"]
CHILD_GROUPS = {**{f"services_{a}": "many" for a in CHILD_AREAS}, "followup_needed": "one"}
FACILITIES = ["Stage Right Aid Station", "Arogya Family Clinic", "Shivalik Health Centre", "Civil Hospital Patiala",
              "Child Care Centre Mohali"]


def child(rng: random.Random, hand: str | None = None) -> tuple[Canvas, dict]:
    c = Canvas(W, H, hand=hand or rng.choice(list(HAND)), ink=rng.choice(INKS), tick=rng.choice(["x", "tick", "fill"]))
    first, last, _ = _name(rng)
    date = dt.date(rng.randint(2024, 2026), rng.randint(1, 12), rng.randint(1, 28))
    dob = dt.date(date.year - rng.randint(1, 16), rng.randint(1, 12), rng.randint(1, 28))
    L, R = 58, 1222
    c.rect(L, 50, R, 92, fill=(236, 236, 236))
    c.text(W / 2, 58, "ENCOUNTER FORM", 25, "bold", anchor="ma")
    c.rect(L, 92, R, 128)
    c.line(538, 92, 538, 128)
    c.line(838, 92, 838, 128)
    c.labeled("child_name", "Name of Child:", f"{first} {last}", 63, 100, 15, 17, max_w=320)
    c.labeled("dob", "DOB:", dob.strftime("%d/%m/%Y"), 543, 100, 15, 17, max_w=230)
    c.labeled("date", "Date:", date.strftime("%d/%m/%Y"), 843, 100, 15, 17, max_w=300)

    col_x = [L, 290, 523, 756, 989, R]
    c.rect(L, 132, R, 436)
    c.line(L, 164, R, 164)
    for i, area in enumerate(CHILD_AREAS):
        x0, x1 = col_x[i], col_x[i + 1]
        if i:
            c.line(x0, 132, x0, 436)
        c.d.rectangle([x0 + 1, 133, x1 - 1, 163], fill=(236, 236, 236))
        title = {"behavioral": "Behavioral Health"}.get(area, area.title())
        c.text((x0 + x1) / 2, 138, title, 15, "bold", anchor="ma")
        chosen = set(rng.sample(CHILD_AREAS[area], rng.choice([0, 1, 1, 2]) if area != "medical" else rng.choice([1, 2])))
        for r, opt in enumerate(CHILD_AREAS[area]):
            c.checkbox(f"services_{area}", opt, opt in chosen, x0 + 6, 170 + r * 34, 14, label_size=13)

    def block(key: str, title: str, y: int, items: list[str]) -> int:
        c.rect(L, y, R, y + 24, fill=(236, 236, 236))
        c.text(62, y + 4, title, 14, "bold")
        y += 24
        for r in range(3):
            c.line(L, y + (r + 1) * 24, R, y + (r + 1) * 24)
        c.line(444, y, 444, y + 72)
        c.line(832, y, 832, y + 72)
        cells = [(60, 0), (448, 0), (836, 0), (60, 1), (448, 1), (836, 1), (60, 2), (448, 2), (836, 2)]
        for i, (x, r) in enumerate(cells):
            c.value(f"{key}.{i + 1}", items[i] if i < len(items) else "", x, y + r * 24 + 2, 16, max_w=375)
        c.fields[key] = {"value": "; ".join(items), "bbox": None}
        return y + 72

    y = 438
    y = block("diagnoses", "Diagnoses/Conditions (medical, mental health, developmental, learning and substance use) :",
              y, rng.sample(CHILD_DX, rng.choice([1, 1, 2])))
    y = block("procedures", "Procedures done and results, if available:", y + 2,
              rng.sample(CHILD_PROC, rng.choice([0, 1, 1, 2])))
    y = block("immunizations", "Immunizations given:", y + 2, rng.sample(CHILD_IMM, rng.choice([0, 1, 1])))
    y = block("allergies", "Allergies:", y + 2, [rng.choice(["None known", "Penicillin", "Peanuts", "Dust mites", "Egg"])])
    y = block("prescriptions", "Prescription(s) given:", y + 2, rng.sample(CHILD_RX, rng.choice([0, 1, 1, 2])))

    y += 6
    c.rect(L, y, R, y + 26, fill=(236, 236, 236))
    c.text(62, y + 5, "Is follow-up or referral to another provider needed?", 14, "bold")
    need = rng.choice(["Yes", "No"])
    c.checkbox("followup_needed", "Yes", need == "Yes", 615, y + 5, 14)
    c.checkbox("followup_needed", "No", need == "No", 705, y + 5, 14)
    c.text(795, y + 6, "(If yes, describe below.)", 13)
    y += 26
    c.multiline("followup_detail", rng.choice(["Refer to ENT for hearing review", "Dental review in 2 weeks",
                                               "Paediatrician review in 1 month"]) if need == "Yes" else "",
                60, y, R - 62, 24, 2, 16)
    y += 50
    c.rect(L, y, R, y + 24, fill=(236, 236, 236))
    c.text(62, y + 4, "Other important medical and social information (if applicable):", 14, "bold")
    y += 24
    c.multiline("other_info", _maybe(rng, 0.5, rng.choice(["Lives with grandparents, mother abroad.",
                                                            "Attends government school, class 3.",
                                                            "Parent reports poor sleep for 2 weeks."])),
                60, y, R - 62, 24, 2, 16)
    y += 52
    provider = f"{rng.choice(['Dr. ', ''])}{rng.choice(MALE_FIRST + FEMALE_FIRST)} {rng.choice(LAST)}"
    c.rect(L, y, R, y + 34)
    c.line(664, y, 664, y + 34)
    c.labeled("provider_signature", "Provider Signature:", provider, 60, y + 8, 15, 17, max_w=380)
    c.labeled("provider_name", "Provider Name (Print.):", provider, 669, y + 8, 15, 17, max_w=340)
    y += 34
    c.rect(L, y, R, y + 34)
    c.line(664, y, 664, y + 34)
    c.labeled("facility", "Facility:", rng.choice(FACILITIES), 60, y + 8, 15, 17, gap=20, max_w=440)
    c.labeled("telephone", "Telephone Number:", _phone(rng), 669, y + 8, 15, 17, max_w=350)
    y += 34
    c.rect(L, y, R, y + 24)
    c.text(62, y + 5, "AGENCY USE ONLY: Date entered in FamilyNet", 12)
    c.text(474, y + 5, "(File copy of Encounter Form in Medical section of paper case record.)", 12)
    c.text(1192, y + 44, "Rev.January, 2010", 12, anchor="ra")

    truth = c.truth(CHILD_GROUPS)
    return c, truth
