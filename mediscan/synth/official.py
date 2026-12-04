"""Official Indian formats, filled in by hand, for the OCR benchmark set and the synthetic insurance claims:

    claim_form          IRDAI standard health claim form: Part A (insured, sections A-G) and Part B (hospital,
                        sections A-F), one capital per box, as insurers and TPAs print it
    medical_certificate the medical certificate of the Indian Medical Council (Professional Conduct, Etiquette and
                        Ethics) Regulations 2002, Appendix 2 (required by regulation 1.3.3), on a doctor's letterhead
    vaccination_card    the MoHFW / MWCD Mother and Child Protection (MCP) card, 2018 edition: the identification
                        page, or the child immunisation page for the first or the second year

Wording, field order, options and check lists follow the printed originals:
  - claim form: the IRDAI standard form as printed by New India Assurance (Part A + Part B, with guidance notes),
    https://newindia.co.in/assets/docs/know-more/health/Claim_Form.pdf
  - certificate: Appendix 2 as reprinted by the Indian Journal of Medical Ethics,
    https://ijme.in/articles/the-indian-medical-council-professional-conduct-etiquette-and-ethics-regulations-2002/
  - MCP card: https://nhm.gov.in/New_Updates_2018/NHM_Components/Immunization/Guildelines_for_immunization/MCP_Card_English_version.pdf
Logos and emblems are not reproduced. Every page carries the SYNTHETIC SAMPLE footer; names and numbers are made up.

Values written into character boxes are recorded once per word ("SHARMA"), the way a reader reads them, not
letter by letter. Rotated side labels ("SECTION A") are listed in `.ignore`: scoring leaves them out.
"""
from __future__ import annotations

import datetime as dt
import random
import re

from PIL import Image, ImageDraw

from .canvas import BLACK, HAND_SCALE, font
from .extra_docs import (A4, A5, CITIES, CLINICS, DIAGNOSES, DOCTORS, FEMALE, HI, HOSPITALS, LAST, MALE,
                         Patient, Sheet, date_fmt, words)
from .render import scanned

GREY = (70, 70, 70)


class Form(Sheet):
    """A Sheet that saves like render.Page (claim folders) and writes one capital per box."""

    def __init__(self, size, rng: random.Random, bilingual: bool = False, margin: int = 70,
                 family: tuple[str, str] | None = ("lsans", "lsans_bold")):
        super().__init__(size, rng, bilingual, margin)
        if family:
            self.reg, self.bold = family
        self.ignore: list[str] = []
        self._sec = None

    def save(self, path, rng: random.Random, scan: bool = True) -> None:
        (scanned(self.img, rng) if scan else self.img).save(path)

    # ---- drawing that is recorded by hand ----------------------------------------------------------------
    def _quiet(self, x, y, s, f, fill, anchor="la") -> None:
        ImageDraw.ImageDraw.text(self.d, (x, y), s, fill=fill, font=f, anchor=anchor)  # not recorded

    def _record(self, text: str, box, hand: bool = True) -> None:
        self.d.spans.append({"text": text, "bbox": [round(v, 1) for v in box], "hand": hand})

    def comb(self, x: float, y: float, n: int, value="", bw: int = 22, bh: int = 26, right: bool = False) -> float:
        """n character boxes; the value in capitals, one per box (right-aligned for amounts). Returns the end x."""
        for i in range(n):
            self.d.rectangle([x + i * bw, y, x + (i + 1) * bw, y + bh], outline=GREY, width=1)
        s = str(value or "").upper()[:n]
        if s:
            start = n - len(s) if right else 0
            f = font(max(10, min(int(bh * 0.78 * HAND_SCALE[self.hand]), int(bh * 0.95))), self.hand)
            word, box = "", None
            for j, ch in enumerate(s + " "):
                if ch == " ":
                    if word:
                        self._record(word, box)
                    word, box = "", None
                    continue
                cx = x + (start + j + 0.5) * bw + self.rng.uniform(-1.5, 1.5)
                cy = y + bh * 0.55 + self.rng.uniform(-1.5, 1.5)
                self._quiet(cx, cy, ch, f, self.ink, "mm")
                b = self.d.textbbox((cx, cy), ch, font=f, anchor="mm")
                box = list(b) if box is None else [min(box[0], b[0]), min(box[1], b[1]), max(box[2], b[2]),
                                                   max(box[3], b[3])]
                word += ch
        return x + n * bw

    def combs(self, x: float, y: float, groups: list[tuple[int, str]], gap: int = 10, **kw) -> float:
        for n, v in groups:
            x = self.comb(x, y, n, v, **kw) + gap
        return x - gap

    def date_boxes(self, x: float, y: float, day: dt.date | None, **kw) -> float:
        """D D M M Y Y, as the form prints it."""
        p = [day.strftime("%d"), day.strftime("%m"), day.strftime("%y")] if day else ["", "", ""]
        return self.combs(x, y, [(2, p[0]), (2, p[1]), (2, p[2])], gap=8, **kw)

    def time_boxes(self, x: float, y: float, hhmm: str | None) -> float:
        hh, mm = hhmm.split(":") if hhmm else ("", "")
        x = self.comb(x, y, 2, hh) + 4
        x = self.put(x, y + 2, ":", 16) + 4
        return self.comb(x, y, 2, mm)

    def _tick(self, x: float, y: float, s: float) -> None:
        p = 3
        if self.tick == "x":
            self.d.line([x + p, y + p, x + s - p, y + s - p], fill=self.ink, width=3)
            self.d.line([x + p, y + s - p, x + s - p, y + p], fill=self.ink, width=3)
        elif self.tick == "tick":
            self.d.line([x + p, y + s * 0.55, x + s * 0.42, y + s - p, x + s + 3, y - 5], fill=self.ink, width=3)
        else:
            self.d.rectangle([x + 2, y + 2, x + s - 2, y + s - 2], fill=self.ink)

    def opts(self, x: float, y: float, options: list[str], chosen=None, size: int = 15, box: int = 18,
             gap: int = 16, after: bool = True, group: str | None = None) -> float:
        """'Label [ ]' per option (the box after its label, as on the claim form). Returns the end x.
        Every box is recorded (self.boxes) with its state, like Canvas.checkbox."""
        chosen = set(chosen) if isinstance(chosen, (list, set, tuple)) else {chosen}
        group = group or " / ".join(options)
        for o in options:
            if after:
                x = self.put(x, y + 2, o, size) + 6
                bx = x
                x += box + gap
            else:
                bx = x
                x = self.put(x + box + 6, y + 2, o, size) + gap
            self.d.rectangle([bx, y + 2, bx + box, y + 2 + box], outline=BLACK, width=2)
            if o in chosen:
                self._tick(bx, y + 2, box)
            self.boxes.append({"group": group, "option": o, "checked": o in chosen,
                               "bbox": [bx, y + 2, bx + box, y + 2 + box]})
        return x

    def blank(self, x: float, y: float, to: float, value: str = "", size: int = 18) -> None:
        self.d.line([x, y + size * 1.25, to, y + size * 1.25], fill=(110, 110, 110), width=1)
        if value:
            self.scrawl(x + 6, y - size * 0.25, value, size + 2, max_w=to - x - 10)

    def squiggle(self, x: float, y: float, w: float, h: float) -> None:
        rng, n = self.rng, self.rng.randint(14, 24)
        pts = [(x + w * i / (n - 1) + rng.uniform(-6, 6), y + h / 2 + rng.uniform(-h / 2, h / 2)) for i in range(n)]
        self.d.line(pts, fill=self.ink, width=rng.choice([2, 3]), joint="curve")
        self.d.line([(x + w * 0.1, y + h * 0.95), (x + w * 1.02, y + h * 0.8)], fill=self.ink, width=2)

    def thumb(self, cx: float, cy: float, r: float = 34) -> None:
        col = (95, 70, 135)
        for k in range(9):
            rr = r * (1 - k / 10)
            self.d.ellipse([cx - rr * 0.72, cy - rr, cx + rr * 0.72, cy + rr], outline=col, width=2)

    # ---- claim form sections: bold underlined heading, grey bar with a rotated "SECTION X" on the right --------
    def section(self, title: str, letter: str | None = None, size: int = 16) -> None:
        self.close_section()
        self.y += 6
        end = self.put(self.m, self.y, title, size, True)
        self.d.line([self.m, self.y + size + 4, end, self.y + size + 4], fill=BLACK, width=1)
        self._sec = (letter, self.y) if letter else None
        self.y += size + 16

    def close_section(self) -> None:
        if self._sec:
            letter, y0 = self._sec
            self.side_label(f"SECTION {letter}", y0, self.y)
            self._sec = None

    def side_label(self, s: str, y0: float, y1: float) -> None:
        x1 = self.w - self.m + 30
        self.d.rectangle([x1 - 7, y0, x1, y1 - 6], fill=(40, 40, 40))
        f = font(17, "lsans_bold")
        tmp = Image.new("RGBA", (int(f.getlength(s)) + 8, 24), (0, 0, 0, 0))
        ImageDraw.Draw(tmp).text((4, 2), s, font=f, fill=(30, 30, 30))
        rot = tmp.rotate(-90, expand=True)
        if rot.height < y1 - y0:
            self.img.paste(rot, (int(x1 - 9 - rot.width), int((y0 + y1) / 2 - rot.height / 2)), rot)
            self.ignore.append(s)


def _split_name(name: str) -> tuple[str, str, str]:
    """-> (surname, first, middle), the order of the claim form's name boxes."""
    parts = [p.strip(".") for p in name.replace("Dr. ", "").split()]
    if len(parts) == 1:
        return parts[0], "", ""
    return parts[-1], parts[0], " ".join(parts[1:-1])


def _caps(s: str) -> str:
    return " ".join(str(s).upper().split())


# =============================================================================================================
# 1. IRDAI standard claim form
# =============================================================================================================
ROOM = {"General Ward": "3 or more beds per room", "Semi-Private Room": "Twin sharing",
        "Single Private AC": "Single occupancy", "Deluxe Room": "Single occupancy"}
CHECKLIST_A = ["Claim Form Duly signed", "Copy of the claim intimation, if any", "Hospital Main Bill",
               "Hospital Break-up Bill", "Hospital Bill Payment Receipt", "Hospital Discharge Summary", "Pharmacy Bill",
               "Operation Theatre Notes", "ECG", "Doctor's request for investigation",
               "Investigation Reports (Including CT / MRI / USG / HPE)", "Doctor's Prescriptions", "Others"]
CHECKLIST_B = ["Claim Form duly signed", "Original Pre-authorization request", "Copy of the Pre-authorization approval letter",
               "Copy of photo ID card of patient verified by hospital", "Hospital Discharge summary",
               "Operation Theatre notes", "Hospital main bill", "Hospital break-up bill", "Investigation reports",
               "CT/MR/USG/HPE investigation reports", "Doctor's reference slip for investigation", "ECG",
               "Pharmacy bills", "MLC report & Police FIR", "Original death summary from hospital where applicable",
               "Any other, please specify"]
BANKS = [("State Bank of India", "SBIN0"), ("Punjab National Bank", "PUNB0"), ("HDFC Bank", "HDFC0"),
         ("ICICI Bank", "ICIC0"), ("Canara Bank", "CNRB0"), ("Bank of Baroda", "BARB0")]
OCCUPATIONS = ["Service", "Self Employed", "Homemaker", "Student", "Retired"]
SURGICAL = {"nstemi", "appendicitis", "cataract"}
DECL_A_NOTE = "(IMPORTANT: PLEASE TURN OVER)"
DECL_B = ("We hereby declare that the information furnished in this Claim Form is true & correct to the best of our "
          "knowledge and belief. If we have made any false or untrue statement, suppression or concealment of any "
          "material fact, our right to claim under this claim shall be forfeited.")


def _title(f: Form, part: str, who: str, insurer: str, tpa: str, extra: str | None = None) -> None:
    rng = f.rng
    if rng.random() < 0.5:
        f.say(f"CLAIM FORM - PART {part}", 24, True, "center")
    else:
        f.say(f"CLAIM FORM FOR HEALTH INSURANCE POLICIES - PART {part}", 22, True, "center")
    f.say(f"TO BE FILLED IN BY THE {who}", 19, True, "center", gap=1.3)
    f.say("The issue of this Form is not to be taken as an admission of liability", 16, False, "center", gap=1.3)
    if extra:
        f.say(extra, 16, False, "center", gap=1.3)
    y = f.y
    f.put(f.m, y, f"{insurer}  /  TPA: {tpa}", 15)
    f.put(f.w - f.m, y, "(To be filled in block letters)", 15, anchor="ra")
    f.y += 30


def claim_form_parts(case, diagnosis: str, icd: str, ipd: str, doctor: dict, procedure: str, admission: str,
                     hospital: dict, comorbid: list[tuple[str, str]], rng: random.Random) -> list[tuple[Form, dict]]:
    """Part A (filled by the insured) and Part B (filled by the hospital) of one claim."""
    p = case.person
    adm_time = f"{rng.randint(0, 23):02d}:{rng.choice([0, 10, 15, 20, 30, 40, 45, 50]):02d}"
    dis_time = f"{rng.randint(10, 19):02d}:{rng.choice([0, 15, 30, 45]):02d}"
    age = p.age(case.admitted)
    months = (case.admitted.month - p.dob.month) % 12
    detected = case.admitted - dt.timedelta(days=rng.randint(60, 400) if admission == "cataract" else rng.randint(0, 3))
    bank, ifsc0 = rng.choice(BANKS)
    ifsc = f"{ifsc0}{rng.randint(100000, 999999)}"
    sur, first, mid = _split_name(p.name)
    phone = re.sub(r"\D", "", p.phone)[-10:]
    pan = f"{''.join(rng.choice('ABCDEFGHJKLMNPRSTUVWXYZ') for _ in range(3))}P{sur[0].upper()}" \
          f"{rng.randint(1000, 9999)}{rng.choice('ABCDEFGHJKLMNPRSTUVWXYZ')}"
    account = str(rng.randint(10**10, 10**14))
    tpa_id = f"{rng.choice(['ST', 'HE', 'IL', 'NB', 'CH'])}{rng.randint(10**7, 10**8 - 1)}"
    occupation = rng.choice(OCCUPATIONS) if age < 60 else rng.choice(["Retired", "Homemaker", "Self Employed"])
    hosp_short = " ".join(hospital["name"].split()[:1]).upper()
    docs_a = ["Claim Form Duly signed", "Hospital Main Bill", "Hospital Break-up Bill", "Hospital Bill Payment Receipt",
              "Hospital Discharge Summary", "Investigation Reports (Including CT / MRI / USG / HPE)",
              "Doctor's Prescriptions"]
    if admission in SURGICAL:
        docs_a.append("Operation Theatre Notes")
    if admission in ("nstemi", "adhf"):
        docs_a.append("ECG")
    first_ins = getattr(case, "inception", None)

    # ---------------------------------------------- PART A ----------------------------------------------
    a = Form(A4, rng)
    a.y = 40
    _title(a, "A", "INSURED", case.plan.insurer, case.plan.tpa)
    m, R = a.m, a.w - a.m - 40  # the side labels sit in the last 40 px
    row = 36

    a.section("DETAILS OF PRIMARY INSURED:", "A")
    y = a.y
    a.comb(a.put(m, y + 3, "a) Policy No:", 16) + 12, y, 20, case.policy_no)
    a.comb(a.put(1010, y + 3, "b) Sl. No/ Certificate No:", 16) + 10, y, 9, "")
    a.y += row
    a.comb(a.put(m, a.y + 3, "c) Company/ TPA ID No:", 16) + 12, a.y, 12, tpa_id)
    a.y += row
    a.combs(a.put(m, a.y + 3, "d) Name :", 16) + 64, a.y, [(12, sur), (12, first), (10, mid)])
    a.y += row
    x = a.put(m, a.y + 3, "e) Address :", 16) + 50
    street = _caps(p.street)
    a.comb(x, a.y, 50, street[:50])
    a.y += row
    a.comb(x, a.y, 50, street[50:100].strip())
    a.y += row
    a.comb(a.put(x, a.y + 3, "City:", 16) + 10, a.y, 18, p.city)
    a.comb(a.put(940, a.y + 3, "State:", 16) + 10, a.y, 18, p.state)
    a.y += row
    xe = a.comb(a.put(x, a.y + 3, "Pin Code:", 16) + 10, a.y, 6, p.pin)
    xe = a.comb(a.put(xe + 30, a.y + 3, "Phone No:", 16) + 10, a.y, 10, phone)
    email = p.email if rng.random() < 0.7 else ""
    a.blank(a.put(xe + 30, a.y + 3, "Email ID :", 16) + 8, a.y, R, email, 16)
    a.y += row + 4

    a.section("DETAILS OF INSURANCE HISTORY:", "B")
    y = a.y
    xe = a.opts(a.put(m, y + 3, "a) Currently covered by any other Mediclaim / Health Insurance:", 15) + 10, y,
                ["Yes", "No"], "No")
    a.date_boxes(a.put(xe + 10, y + 3, "b) Date of commencement of first Insurance without break:", 15) + 10, y,
                 first_ins if first_ins and rng.random() < 0.85 else None)
    a.y += row
    xe = a.comb(a.put(m, a.y + 3, "c) If yes, company name:", 15) + 10, a.y, 20, "")
    a.comb(a.put(xe + 20, a.y + 3, "Policy No.", 15) + 10, a.y, 16, "")
    a.y += row
    xe = a.comb(a.put(m, a.y + 3, "Sum Insured (Rs.)", 15) + 10, a.y, 8, "")
    xe = a.opts(a.put(xe + 14, a.y + 3, "d) Have you been hospitalized in the last four years since inception of the "
                                        "contract?", 15) + 8, a.y, ["Yes", "No"], "No")
    a.combs(a.put(xe + 4, a.y + 3, "Date:", 15) + 8, a.y, [(2, ""), (2, "")], gap=8)
    a.y += row
    a.blank(a.put(m, a.y + 3, "Diagnosis:", 15) + 10, a.y, 760, "", 15)
    a.opts(a.put(780, a.y + 3, "e) Previously covered by any other Mediclaim / Health insurance :", 15) + 8, a.y,
           ["Yes", "No"], "No")
    a.y += row
    a.comb(a.put(m, a.y + 3, "f) If yes, Company Name", 15) + 10, a.y, 30, "")
    a.y += row + 4

    a.section("DETAILS OF INSURED PERSON HOSPITALIZED:", "C")
    a.combs(a.put(m, a.y + 3, "a) Name:", 16) + 74, a.y, [(12, sur), (12, first), (10, mid)])
    a.y += row
    xe = a.opts(a.put(m, a.y + 3, "b) Gender:", 15) + 30, a.y, ["Male", "Female"], p.sex)
    xe = a.comb(a.put(xe + 10, a.y + 3, "c) Age: years", 15) + 8, a.y, 2, str(age))
    xe = a.comb(a.put(xe + 8, a.y + 3, "months", 15) + 8, a.y, 2, f"{months:02d}")
    a.date_boxes(a.put(xe + 24, a.y + 3, "d) Date of Birth:", 15) + 10, a.y, p.dob)
    a.y += row
    xe = a.opts(a.put(m, a.y + 3, "e) Relationship to Primary insured:", 15) + 12, a.y,
                ["Self", "Spouse", "Child", "Father", "Mother", "Other"], "Self")
    a.blank(a.put(xe, a.y + 3, "(Please Specify)", 15) + 8, a.y, R, "", 15)
    a.y += row
    xe = a.opts(a.put(m, a.y + 3, "f) Occupation:", 15) + 12, a.y, OCCUPATIONS + ["Other"], occupation)
    a.blank(a.put(xe, a.y + 3, "(Please Specify)", 15) + 8, a.y, R, "", 15)
    a.y += row
    x = a.put(m, a.y + 3, "g) Address (if different from above):", 15) + 12
    a.comb(x, a.y, 46, "")
    a.y += row
    a.comb(x, a.y, 46, "")
    a.y += row
    a.comb(a.put(x, a.y + 3, "City:", 15) + 10, a.y, 16, "")
    a.comb(a.put(1060, a.y + 3, "State:", 15) + 10, a.y, 16, "")
    a.y += row
    xe = a.comb(a.put(x, a.y + 3, "Pin Code:", 15) + 10, a.y, 6, "")
    xe = a.comb(a.put(xe + 24, a.y + 3, "Phone No:", 15) + 10, a.y, 10, "")
    a.blank(a.put(xe + 24, a.y + 3, "E-mail ID:", 15) + 8, a.y, R, "", 15)
    a.y += row + 4

    a.section("DETAILS OF HOSPITALIZATION:", "D")
    a.comb(a.put(m, a.y + 3, "a) Name of Hospital where Admitted:", 15) + 12, a.y, 44, hospital["name"])
    a.y += row
    a.opts(a.put(m, a.y + 3, "b) Room Category occupied:", 15) + 30, a.y,
           ["Day care", "Single occupancy", "Twin sharing", "3 or more beds per room"],
           "Day care" if admission == "cataract" and rng.random() < 0.5 else ROOM.get(case.room))
    a.y += row
    xe = a.opts(a.put(m, a.y + 3, "c) Hospitalization due to:", 15) + 30, a.y, ["Injury", "Illness", "Maternity"],
                "Illness")
    a.date_boxes(a.put(xe + 10, a.y + 3, "d) Date of Injury / Date Disease first detected /Date of Delivery:", 15) + 10,
                 a.y, detected)
    a.y += row
    xe = a.date_boxes(a.put(m, a.y + 3, "e) Date of Admission:", 15) + 12, a.y, case.admitted)
    xe = a.time_boxes(a.put(xe + 24, a.y + 3, "f) Time:", 15) + 8, a.y, adm_time)
    xe = a.date_boxes(a.put(xe + 24, a.y + 3, "g) Date of Discharge:", 15) + 10, a.y, case.discharged)
    a.time_boxes(a.put(xe + 24, a.y + 3, "h) Time:", 15) + 8, a.y, dis_time)
    a.y += row
    xe = a.opts(a.put(m, a.y + 3, "i) If Injury give cause:", 15) + 12, a.y,
                ["Self inflicted", "Road Traffic Accident", "Substance Abuse / Alcohol Consumption"], None)
    a.opts(a.put(xe + 6, a.y + 3, "i. If Medico legal:", 15) + 8, a.y, ["Yes", "No"], None)
    a.y += row
    xe = a.opts(a.put(m, a.y + 3, "ii. Reported to police:", 15) + 8, a.y, ["Yes", "No"], None)
    xe = a.opts(a.put(xe + 14, a.y + 3, "iii. MLC Report & Police FIR attached:", 15) + 8, a.y, ["Yes", "No"], None)
    a.blank(a.put(xe + 14, a.y + 3, "j) System of Medicine:", 15) + 8, a.y, R, "Allopathy", 15)
    a.y += row + 4

    a.section("DETAILS OF CLAIM:", "E")
    a.put(m, a.y + 3, "a) Details of the treatment expenses claimed", 15)
    cx = 1130
    a.put(cx, a.y + 3, "Claim Documents Submitted- Check List:", 15, True)
    yc = a.y + 34
    for item in CHECKLIST_A:
        a.opts(cx, yc - 2, [item], item if item in docs_a else None, size=14, box=16, after=False)
        yc += 31
    a.y += row

    def money_row(left: tuple[str, str], right: tuple[str, str] | None) -> None:
        a.comb(a.put(m + 345, a.y + 3, "Rs.", 15) + 8, a.y, 7, left[1], right=True)
        a.put(m, a.y + 3, left[0], 15)
        if right:
            a.put(m + 560, a.y + 3, right[0], 15)
            a.comb(a.put(m + 830, a.y + 3, "Rs.", 15) + 8, a.y, 7, right[1], right=True)
        a.y += row - 2

    money_row(("i. Pre-hospitalization Expenses:", ""), ("ii. Hospitalization Expenses:", str(case.claimed)))
    money_row(("iii. Post-hospitalization Expenses:", ""), ("iv. Health-Check up Cost:", ""))
    money_row(("v. Ambulance Charges:", ""), ("vi. Others (code):", ""))
    a.put(m + 560, a.y + 3, "Total", 15, True)
    a.comb(a.put(m + 830, a.y + 3, "Rs.", 15) + 8, a.y, 7, str(case.claimed), right=True)
    a.y += row - 2
    a.put(a.comb(a.put(m, a.y + 3, "vii. Pre-hospitalization period:", 15) + 10, a.y, 3, "") + 8, a.y + 3, "days", 15)
    a.put(a.comb(a.put(m + 560, a.y + 3, "viii. Post-hospitalization period:", 15) + 10, a.y, 3, "") + 8, a.y + 3,
          "days", 15)
    a.y += row - 2
    xe = a.opts(a.put(m, a.y + 3, "b) Claim for Domiciliary Hospitalization:", 15) + 12, a.y, ["Yes", "No"], "No")
    a.put(xe, a.y + 3, "(If yes, provide details in annexure)", 14)
    a.y += row - 2
    a.put(m, a.y + 3, "c) Details of Lump sum / cash benefit claimed:", 15)
    a.y += row - 2
    money_row(("i. Hospital Daily Cash:", ""), ("ii. Surgical Cash:", ""))
    money_row(("iii. Critical Illness Benefit:", ""), ("iv. Convalescence:", ""))
    money_row(("v. Pre/Post hospitalization Lump sum benefit:", ""), ("vi. Others:", ""))
    a.put(m + 560, a.y + 3, "Total", 15, True)
    a.comb(a.put(m + 830, a.y + 3, "Rs.", 15) + 8, a.y, 7, "", right=True)
    a.y = max(a.y + row - 2, yc) + 4

    a.section("DETAILS OF BILLS ENCLOSED:", "F")
    cols = [("Sl. No", 70), ("Bill No", 190), ("Date", 190), ("Issued by", 260), ("Towards", 420), ("Amount (Rs)", 0)]
    xs, x = [], m
    for name_, w_ in cols:
        xs.append(x)
        x += w_
    xs.append(R)
    th = 30
    for i, (name_, _) in enumerate(cols):
        a.d.rectangle([xs[i], a.y, xs[i + 1], a.y + th], outline=BLACK, width=1, fill=(235, 235, 235))
        a.put(xs[i] + 6, a.y + 6, name_, 14, True)
    a.y += th
    towards = ["Hospital Main Bill", "Pre-hospitalization Bills:", "Post-hospitalization Bills:", "Pharmacy Bills"]
    bills = [{"bill_no": case.bill_no, "date": case.discharged.isoformat(), "issued_by": hosp_short,
              "towards": "Hospital Main Bill", "amount": case.billed}]
    for r in range(10):
        for i in range(len(cols)):
            a.d.rectangle([xs[i], a.y, xs[i + 1], a.y + th], outline=BLACK, width=1)
        a.put(xs[0] + 8, a.y + 6, f"{r + 1}.", 14)
        if r < len(towards):
            t = a.put(xs[4] + 6, a.y + 6, towards[r], 14)
            if r in (1, 2):
                a.put(t + 60, a.y + 6, "Nos", 14)
        b = bills[r] if r < len(bills) else None
        a.date_boxes(xs[2] + 14, a.y + 4, dt.date.fromisoformat(b["date"]) if b else None, bw=18, bh=22)
        a.comb(xs[5] + 8, a.y + 4, 8, str(b["amount"]) if b else "", bw=22, bh=22, right=True)
        if b:
            a.scrawl(xs[1] + 6, a.y - 1, b["bill_no"], 16, max_w=xs[2] - xs[1] - 10)
            a.scrawl(xs[3] + 6, a.y - 1, b["issued_by"], 16, max_w=xs[4] - xs[3] - 10)
        a.y += th
    a.y += 10

    a.section("DETAILS OF PRIMARY INSURED'S BANK ACCOUNT:", "G")
    xe = a.comb(a.put(m, a.y + 3, "a) PAN:", 15) + 40, a.y, 10, pan)
    a.comb(a.put(xe + 60, a.y + 3, "b) Account Number:", 15) + 10, a.y, 18, account)
    a.y += row
    a.comb(a.put(m, a.y + 3, "c) Bank Name and Branch:", 15) + 12, a.y, 44, f"{bank} {p.city}")
    a.y += row
    a.blank(a.put(m, a.y + 3, "d) Cheque/ DD Payable details:", 15) + 10, a.y, 900, p.name if rng.random() < 0.5 else "", 15)
    a.comb(a.put(940, a.y + 3, "e) IFSC Code:", 15) + 10, a.y, 11, ifsc)
    a.y += row
    a.close_section()
    a.put(R, a.y + 4, DECL_A_NOTE, 15, True, anchor="ra")
    a.footer()
    truth_a = {"doc_type": "claim_form", "part": "A", "policy_no": case.policy_no, "tpa_id": tpa_id,
               "insured_name": p.name, "patient_name": p.name, "relationship": "Self", "sex": p.sex, "age": age,
               "dob": p.dob.isoformat(), "occupation": occupation, "address": street, "city": p.city, "state": p.state,
               "pin": p.pin, "phone": phone, "email": email,
               "first_insurance": first_ins.isoformat() if first_ins else None, "hospital": hospital["name"],
               "room": case.room, "hospitalization_due_to": "Illness", "disease_detected": detected.isoformat(),
               "admission_date": case.admitted.isoformat(), "admission_time": adm_time,
               "discharge_date": case.discharged.isoformat(), "discharge_time": dis_time,
               "system_of_medicine": "Allopathy", "hospitalization_expenses": case.claimed,
               "claimed_amount": case.claimed, "documents": docs_a, "bills": bills, "billed_amount": case.billed,
               "pan": pan, "account_no": account, "bank": bank, "ifsc": ifsc}

    # ---------------------------------------------- PART B ----------------------------------------------
    b = Form(A4, rng)
    b.y = 40
    _title(b, "B", "HOSPITAL", case.plan.insurer, case.plan.tpa,
           "Please include the original preauthorization request form in lieu of PART A")
    m, R = b.m, b.w - b.m - 40
    row = 40
    network = rng.random() < 0.7
    hosp_id = f"{rng.choice(['HSP', 'H', 'NW'])}{rng.randint(10000, 99999)}" if network else ""
    dsur, dfirst, dmid = _split_name(doctor["name"])
    quals = re.sub(r"\s*\(.*?\)", "", doctor["quals"])  # "MBBS, MD (Medicine)" -> "MBBS, MD"
    reg = doctor["reg"].replace(" ", "/")
    dphone = f"{rng.choice('6789')}{rng.randint(100000000, 999999999)}"
    adm_type = "Planned" if admission == "cataract" else "Emergency"
    reason = rng.choice(["Reimbursement claim", "Patient opted for reimbursement", "Cashless not requested"])
    docs_b = ["Claim Form duly signed", "Copy of photo ID card of patient verified by hospital", "Hospital Discharge summary",
              "Hospital main bill", "Hospital break-up bill", "Investigation reports"]
    if admission in SURGICAL:
        docs_b.append("Operation Theatre notes")
    if admission in ("nstemi", "adhf"):
        docs_b.append("ECG")
    signed = case.discharged + dt.timedelta(days=rng.randint(0, 3))

    b.section("DETAILS OF HOSPITAL", "A")
    b.comb(b.put(m, b.y + 3, "a) Name of the hospital:", 16) + 40, b.y, 44, hospital["name"])
    b.y += row
    xe = b.comb(b.put(m, b.y + 3, "b) Hospital ID:", 16) + 104, b.y, 12, hosp_id)
    xe = b.opts(b.put(xe + 40, b.y + 3, "c) Type of Hospital:", 15) + 14, b.y, ["Network", "Non Network"],
                "Network" if network else "Non Network")
    b.put(xe, b.y + 3, "(If non network fill section E)", 14)
    b.y += row
    b.combs(b.put(m, b.y + 3, "d) Name of the treating doctor:", 16) + 14, b.y, [(12, dsur), (12, dfirst), (10, dmid)])
    b.y += row
    xe = b.comb(b.put(m, b.y + 3, "e) Qualification:", 16) + 10, b.y, 16, quals)
    xe = b.comb(b.put(xe + 24, b.y + 3, "f) Registration No. with State Code:", 15) + 10, b.y, 12, reg)
    b.comb(b.put(xe + 20, b.y + 3, "g) Phone No.", 15) + 8, b.y, 10, dphone)
    b.y += row + 4

    b.section("DETAILS OF THE PATIENT ADMITTED", "B")
    b.combs(b.put(m, b.y + 3, "a) Name of the Patient:", 16) + 72, b.y, [(12, sur), (12, first), (10, mid)])
    b.y += row
    xe = b.comb(b.put(m, b.y + 3, "b) IP Registration Number:", 15) + 10, b.y, 14, ipd)
    xe = b.opts(b.put(xe + 20, b.y + 3, "c) Gender:", 15) + 10, b.y, ["Male", "Female"], p.sex)
    xe = b.comb(b.put(xe + 6, b.y + 3, "d) Age: Years", 15) + 8, b.y, 2, str(age))
    xe = b.comb(b.put(xe + 8, b.y + 3, "Months", 15) + 8, b.y, 2, f"{months:02d}")
    b.date_boxes(b.put(xe + 18, b.y + 3, "e) Date of birth:", 15) + 8, b.y, p.dob)
    b.y += row
    xe = b.date_boxes(b.put(m, b.y + 3, "f) Date of Admission:", 15) + 12, b.y, case.admitted)
    xe = b.time_boxes(b.put(xe + 24, b.y + 3, "g) Time:", 15) + 8, b.y, adm_time)
    xe = b.date_boxes(b.put(xe + 24, b.y + 3, "h) Date of Discharge:", 15) + 10, b.y, case.discharged)
    b.time_boxes(b.put(xe + 24, b.y + 3, "i ) Time:", 15) + 8, b.y, dis_time)
    b.y += row
    xe = b.opts(b.put(m, b.y + 3, "j) Type of Admission:", 15) + 10, b.y, ["Emergency", "Planned", "Day Care", "Maternity"],
                adm_type)
    xe = b.date_boxes(b.put(xe + 6, b.y + 3, "k) If Maternity  i. Date of Delivery:", 15) + 8, b.y, None)
    b.comb(b.put(xe + 16, b.y + 3, "ii. Gravida Status:", 15) + 8, b.y, 3, "")
    b.y += row
    xe = b.opts(b.put(m, b.y + 3, "l) Status at time of discharge:", 15) + 10, b.y,
                ["Discharge to home", "Discharge to another hospital", "Deceased"], "Discharge to home")
    b.comb(b.put(xe + 6, b.y + 3, "m) Total claimed amount", 15) + 8, b.y, 8, str(case.claimed), right=True)
    b.y += row + 4

    b.section("DETAILS OF AILMENT DIAGNOSED (PRIMARY)", "C")
    lx, rx = m, m + 740
    for x0, head, code in ((lx, "a)", "ICD 10 Codes"), (rx, "b)", "ICD 10 PCS")):
        b.put(x0, b.y, head, 15)
        b.put(x0 + 240, b.y, code, 15)
        b.put(x0 + 440, b.y, "Description", 15)
    b.y += 32
    left = [("i. Primary Diagnosis:", icd, diagnosis)]
    left += [("ii. Additional Diagnosis:", "", "")] if not comorbid else \
        [("ii. Additional Diagnosis:", comorbid[0][1], comorbid[0][0])]
    rest = comorbid[1:3]
    left += [("iii. Co-morbidities:", rest[0][1], rest[0][0]) if len(rest) > 0 else ("iii. Co-morbidities:", "", ""),
             ("iv. Co-morbidities:", rest[1][1], rest[1][0]) if len(rest) > 1 else ("iv. Co-morbidities:", "", "")]
    proc = "" if procedure.strip().lower() in ("nil", "none", "") else procedure
    right_rows = [("i. Procedure 1:", proc), ("ii. Procedure 2:", ""), ("iii. Procedure 3:", ""),
                  ("iv. Details of Procedure:", "")]
    rh = 62
    for (ll, code, desc), (rl, rdesc) in zip(left, right_rows):
        y = b.y
        # label, code and the first written line of the description share a baseline (one OCR row)
        b.put(lx + 12, y + 8, ll, 15)
        b.comb(lx + 240, y + 3, 7, code.replace(".", "") if rng.random() < 0.3 else code, bw=24, bh=28)
        b.d.rectangle([lx + 420, y, lx + 720, y + rh - 8], outline=BLACK, width=1)
        if desc:
            b.y = y + 2
            b.scrawl_block(lx + 426, desc, 17, width=288, line_h=27)
        b.put(rx + 12, y + 8, rl, 15)
        if rl.startswith("iv."):
            b.d.rectangle([rx + 240, y, R, y + rh - 8], outline=BLACK, width=1)
        else:
            b.comb(rx + 240, y + 3, 7, "", bw=24, bh=28)
            b.d.rectangle([rx + 420, y, R, y + rh - 8], outline=BLACK, width=1)
            if rdesc:
                b.y = y + 2
                b.scrawl_block(rx + 426, rdesc, 17, width=R - rx - 432, line_h=27)
        b.y = y + rh
    b.y += 4
    xe = b.opts(b.put(m, b.y + 3, "d) Pre-authorization obtained:", 15) + 12, b.y, ["Yes", "No"], "No")
    b.comb(b.put(xe + 20, b.y + 3, "e) Pre-authorization Number:", 15) + 10, b.y, 16, "")
    b.y += row
    b.blank(b.put(m, b.y + 3, "f) If authorization by network hospital not obtained, give reason:", 15) + 10, b.y, R,
            reason, 15)
    b.y += row
    xe = b.opts(b.put(m, b.y + 3, "g) Hospitalization due to Injury:", 15) + 10, b.y, ["Yes", "No"], "No")
    b.opts(b.put(xe + 10, b.y + 3, "i. If Yes, give cause", 15) + 12, b.y,
           ["Self-inflicted", "Road Traffic Accident", "Substance abuse / alcohol consumption"], None)
    b.y += row
    xe = b.opts(b.put(m, b.y + 3, "ii. If Injury due to Substance abuse / alcohol consumption, Test Conducted to "
                                  "establish this:", 15) + 10, b.y, ["Yes", "No"], None)
    b.put(xe, b.y + 3, "(If Yes, attach reports)", 14)
    b.y += row
    xe = b.opts(b.put(m, b.y + 3, "iii. If Medico legal:", 15) + 10, b.y, ["Yes", "No"], None)
    xe = b.opts(b.put(xe + 20, b.y + 3, "iv. Reported to Police:", 15) + 10, b.y, ["Yes", "No"], None)
    xe = b.comb(b.put(xe + 20, b.y + 3, "v. FIR no.", 15) + 10, b.y, 10, "")
    b.y += row
    b.blank(b.put(m, b.y + 3, "vi. If not reported to police give reason:", 15) + 10, b.y, R, "", 15)
    b.y += row + 4

    b.section("CLAIM DOCUMENTS SUBMITTED - CHECK LIST", "D")
    half = (len(CHECKLIST_B) + 1) // 2
    y0 = b.y
    for i, item in enumerate(CHECKLIST_B):
        x = m + 20 if i < half else m + 760
        b.opts(x, y0 + (i % half) * 32, [item], item if item in docs_b else None, size=14, box=16, after=False)
    b.y = y0 + half * 32 + 6

    b.section("ADDITIONAL DETAILS IN CASE OF NON NETWORK HOSPITAL (ONLY FILL IN CASE OF NON-NETWORK HOSPITAL)", "E")
    nn = not network
    h_city = hospital["address"].split(",")[-1].split("-")[0].strip()
    h_pin = hospital["address"].split("-")[-1].strip()
    x = b.put(m, b.y + 3, "a) Address of the Hospital:", 15) + 12
    b.comb(x, b.y, 44, hospital["address"].split(",")[0] if nn else "")
    b.y += row
    b.comb(b.put(x, b.y + 3, "City:", 15) + 10, b.y, 16, h_city if nn else "")
    b.comb(b.put(1000, b.y + 3, "State:", 15) + 10, b.y, 16, "Punjab" if nn else "")
    b.y += row
    xe = b.comb(b.put(x, b.y + 3, "Pin Code:", 15) + 10, b.y, 6, h_pin if nn else "")
    xe = b.comb(b.put(xe + 16, b.y + 3, "b) Phone No.", 15) + 8, b.y, 12, hospital["phone"].replace("-", "") if nn else "")
    b.comb(b.put(xe + 16, b.y + 3, "c) Registration No. with State Code:", 15) + 8, b.y, 10,
           f"PB/{rng.randint(1000, 9999)}" if nn else "")
    b.y += row
    beds = str(rng.choice([50, 75, 100, 150, 200])) if nn else ""
    xe = b.comb(b.put(m, b.y + 3, "d) Hospital PAN:", 15) + 10, b.y, 10,
                f"AAB{rng.choice('CFT')}C{rng.randint(1000, 9999)}{rng.choice('ABCDEFGH')}" if nn else "")
    xe = b.comb(b.put(xe + 16, b.y + 3, "e) Number of Inpatient beds", 15) + 8, b.y, 4, beds)
    xe = b.opts(b.put(xe + 16, b.y + 3, "f) Facilities available in the hospital:  i. OT :", 15) + 8, b.y, ["Yes", "No"],
                "Yes" if nn else None)
    b.opts(b.put(xe, b.y + 3, "ii. ICU :", 15) + 8, b.y, ["Yes", "No"], "Yes" if nn else None)
    b.y += row
    b.blank(b.put(m, b.y + 3, "iii. Others :", 15) + 10, b.y, R, "", 15)
    b.y += row + 4

    b.section("DECLARATION BY THE HOSPITAL (PLEASE READ VERY CAREFULLY)", "F")
    b.say(DECL_B, 15, gap=1.45)
    b.y += 10
    b.date_boxes(b.put(m, b.y + 3, "Date:", 15) + 60, b.y, signed)
    b.y += row + 6
    b.blank(b.put(m, b.y + 3, "Place:", 15) + 54, b.y, m + 420, h_city, 15)
    b.put(m + 700, b.y + 3, "Signature and Seal of the Hospital Authority:", 15)
    b.squiggle(m + 1080, b.y - 20, 220, 44)
    b.y += row + 10
    b.close_section()
    b.footer()
    truth_b = {"doc_type": "claim_form", "part": "B", "hospital": hospital["name"], "hospital_id": hosp_id,
               "network": "Network" if network else "Non Network", "doctor": doctor["name"],
               "doctor_qualification": quals, "doctor_reg": reg, "doctor_phone": dphone,
               "patient_name": p.name, "ip_no": ipd, "sex": p.sex, "age": age, "dob": p.dob.isoformat(),
               "admission_date": case.admitted.isoformat(), "admission_time": adm_time,
               "discharge_date": case.discharged.isoformat(), "discharge_time": dis_time, "admission_type": adm_type,
               "discharge_status": "Discharge to home", "claimed_amount": case.claimed, "diagnosis": diagnosis,
               "icd10": icd, "additional_diagnoses": [{"description": dsc, "icd10": c} for dsc, c in comorbid[:3]],
               "procedure": proc, "preauth": "No", "preauth_reason": reason, "injury": "No", "documents": docs_b,
               "signed_on": signed.isoformat(), "place": h_city}
    return [(a, truth_a), (b, truth_b)]


# =============================================================================================================
# 2. Medical certificate, Indian Medical Council Regulations 2002, Appendix 2
# =============================================================================================================
APPX2_TITLE = "FORM OF CERTIFICATE RECOMMENDED FOR LEAVE OR EXTENSION OR COMMUNICATION OF LEAVE AND FOR FITNESS"
APPX2_APPLICANT = "To be filled in by the applicant in the presence of the Government Medical Attendant, or Medical Practitioner."
APPX2_NOTE = ("Note:- The nature and probable duration of the illness should also be specified. This certificate must "
              "be accompanied by a brief resume of the case giving the nature of the illness, its symptoms, causes and "
              "duration.")
COUNCIL = {"PMC": "Punjab", "TNMC": "Tamil Nadu", "TCMC": "Kerala", "MMC": "Maharashtra", "UPMC": "Uttar Pradesh",
           "WBMC": "West Bengal", "KMC": "Karnataka", "DMC": "Delhi"}
MARKS = ["A mole on left cheek", "A black mole on the neck", "Scar on right forearm", "Scar on left knee",
         "Mole on chin", "Cut mark on right eyebrow", "Mole near left ear", "Scar on forehead", "Mole on right wrist",
         "Burn mark on left hand"]


def _prose(sh: Form, segs: list[tuple[str, str]], size: int, line_h: float | None = None) -> None:
    """Running text with blanks: (text, 'p' printed | 'h' handwritten on an underline | 'b' empty underline)."""
    x0, width = sh.m, sh.w - 2 * sh.m
    line_h = line_h or size * 2.1
    fp = font(size, sh.reg)
    cx = x0
    for text, kind in segs:
        if kind == "b":
            wl = size * 9
            if cx + wl > x0 + width and cx > x0:
                cx, sh.y = x0, sh.y + line_h
            sh.d.line([cx, sh.y + size * 1.2, cx + wl, sh.y + size * 1.2], fill=(90, 90, 90), width=1)
            cx += wl + fp.getlength(" ")
            continue
        fh = font(int(size * HAND_SCALE[sh.hand] * 1.06), sh.hand)
        f = fh if kind == "h" else fp
        for wd in text.split():
            wl, sp = f.getlength(wd), fp.getlength(" ")
            if cx + wl > x0 + width and cx > x0:
                cx, sh.y = x0, sh.y + line_h
            if kind == "h":
                sh.d.line([cx - 6, sh.y + size * 1.2, cx + wl * 1.08 + sp, sh.y + size * 1.2], fill=(90, 90, 90), width=1)
                sh.scrawl(cx, sh.y - size * 0.3, wd, size)
                cx += wl * 1.08 + sp
            elif wd.strip(",.;:"):
                sh.text(cx, sh.y, wd, size, sh.reg)
                cx += wl + sp
            else:  # a comma after a blank: on the paper, but not a word of the transcription
                sh._quiet(cx - sp * 0.6, sh.y, wd, fp, BLACK)
                cx += wl + sp * 0.4
    sh.y += line_h


def medical_certificate(rng: random.Random, bilingual: bool = False) -> tuple[Form, dict]:
    sh = Form(rng.choice([A4, A5]), rng, bilingual, margin=rng.randint(70, 100), family=None)
    s = sh.s
    fs, small = int(23 * max(s, 0.85)), int(18 * max(s, 0.85))
    doc = rng.choice(DOCTORS)
    org = rng.choice(CLINICS + HOSPITALS)
    sh.letterhead(org, [f"{doc[0]}, {doc[1]}  |  Reg. No. {doc[2]}"], 40)
    p = Patient(rng)
    when = dt.date(2025, 1, 1) + dt.timedelta(days=rng.randint(0, 690))
    kind = rng.choices(["leave", "leave_and_fitness", "fitness"], [5, 3, 2])[0]
    cert_no = f"MC/{when.year}/{rng.randint(10, 999)}"
    sh.both("No.: " + cert_no, "Date: " + date_fmt(when, rng), int(21 * max(s, 0.85)))
    sh.y += 6
    if rng.random() < 0.5:
        sh.say("MEDICAL CERTIFICATE", int(32 * max(s, 0.8)), True, "center")
        sh.say("(" + APPX2_TITLE.capitalize() + ")", small, False, "center")
    else:
        sh.say(APPX2_TITLE, int(23 * max(s, 0.8)), True, "center")
    if bilingual:
        sh.say(HI["certificate"], int(24 * max(s, 0.8)), False, "center", style="deva")
    sh.y += 18

    y = sh.y
    end = sh.put(sh.m, y, "Signature of patient or thumb impression", fs)
    sh.d.line([end + 12, y + fs * 1.2, sh.w - sh.m, y + fs * 1.2], fill=(90, 90, 90), width=1)
    signs = rng.choices(["name", "scribble", "thumb"], [5, 3, 2])[0]
    if signs == "name":
        sh.scrawl(end + 30, y - fs * 0.35, p.name, fs + 4, max_w=sh.w - sh.m - end - 40)
    elif signs == "scribble":
        sh.squiggle(end + 30, y - 12, min(220, sh.w - sh.m - end - 50), fs + 14)
    else:
        sh.thumb(end + 90, y + fs * 0.4, 30)
    sh.y += fs * 2.1
    sh.say(APPX2_APPLICANT, small, color=(60, 60, 60))
    sh.y += 8
    sh.fill(sh.m, sh.y, "Address:", p.address, fs)  # regulation 1.3.3: the patient's address must be recorded
    sh.y += fs * 2.3
    sh.put(sh.m, sh.y, "Identification marks:", fs, True)
    sh.y += fs * 1.9
    marks = rng.sample(MARKS, 2 if rng.random() < 0.75 else 1)
    for i in range(2):
        sh.fill(sh.m + 20, sh.y, f"{i + 1}.", marks[i] if i < len(marks) else "", fs, to=sh.w * 0.72)
        sh.y += fs * 2.0
    sh.y += 10

    dr = doc[0].replace("Dr. ", "")
    who = f"{rng.choice(['Shri', 'Mr.']) if p.sex == 'Male' else rng.choice(['Smt.', 'Ms.', 'Kumari'])} {p.name}"
    illness = rng.choice(DIAGNOSES)
    days = rng.choice([2, 3, 5, 7, 10, 14, 15, 21, 30])
    absence = rng.choice([f"{days} days", f"{days} ({words(days).lower()}) days", f"{words(days).lower()} days"])
    start = when - dt.timedelta(days=rng.randint(0, 2) if kind == "leave" else days + rng.randint(0, 2))
    start_s = date_fmt(start, rng)
    leave_filled = kind != "fitness"
    H = "h" if leave_filled else "b"
    _prose(sh, [("I, Dr.", "p"), (dr if leave_filled else "", H), (", after careful examination of the case certify "
                                                                    "hereby that", "p"), (who if leave_filled else "", H),
                ("whose signature is given above is suffering from", "p"), (illness if leave_filled else "", H),
                ("and I consider that a period of absence from duty of", "p"), (absence if leave_filled else "", H),
                ("with effect from", "p"), (start_s if leave_filled else "", H),
                ("is absolutely necessary for the restoration of his health.", "p")], fs)
    sh.y += 10
    F = "h" if kind != "leave" else "b"
    _prose(sh, [("I, Dr.", "p"), (dr if F == "h" else "", F), (", after careful examination of the case certify hereby "
                                                               "that", "p"), (who if F == "h" else "", F),
                ("on restoration of health is now fit to join service.", "p")], fs)
    sh.y += 20

    state = COUNCIL.get(doc[2].split()[0], "Punjab")
    city = org["address"].split(",")[-1].split("-")[0].strip()
    block_h = fs * 9 + small * 6
    # usually right under the text; on some pads the signature block is printed at the foot of the page
    y0 = sh.y + rng.randint(20, 80) if rng.random() < 0.7 else max(sh.y, sh.h - block_h - 60)
    cx = sh.w * 0.5
    sh.squiggle(cx + 30, y0, min(260, sh.w - sh.m - cx - 60), 44)
    y = y0 + 60
    sh.put(cx, y, "Signature of Medical attendant.", fs)
    sh.fill(sh.m, y, "Place", city, fs, to=cx - 40)
    y += fs * 2.0
    sh.fill(cx, y, "Registration No.", doc[2], fs)
    sh.fill(sh.m, y, "Date", date_fmt(when, rng), fs, to=cx - 40)
    y += fs * 2.0
    sh.put(cx, y, "(Medical Council of India/State", small)
    y += small * 1.6
    end = sh.put(cx, y, "Medical Council of", small) + 8
    sh.d.line([end, y + small * 1.2, end + small * 8, y + small * 1.2], fill=(90, 90, 90), width=1)
    sh.scrawl(end + 6, y - small * 0.3, state, small + 2, max_w=small * 8 - 8)
    sh.put(end + small * 8 + 6, y, "State)", small)
    sh.y = y + small * 2.4
    sh.say(APPX2_NOTE, max(13, small - 3), color=(70, 70, 70), gap=1.35)
    sh.footer()
    truth = {"doc_type": "medical_certificate", "kind": kind, "format": "IMC Regulations 2002, Appendix 2",
             "certificate_no": cert_no, "date": when.isoformat(), "doctor": doc[0], "registration_no": doc[2],
             "council_state": state, "place": city, "patient_name": p.name, "address": p.address,
             "identification_marks": marks, "patient_signs_with": signs}
    if leave_filled:
        truth.update(illness=illness, absence=absence, absence_days=days, leave_from=start.isoformat())
    truth["fit_to_join"] = kind != "leave"
    return sh, truth


# =============================================================================================================
# 3. Mother and Child Protection (MCP) card, MoHFW / MWCD, 2018
# =============================================================================================================
MCP_PURPLE = (118, 32, 118)
MCP_GREEN_BG = (228, 241, 220)
VAX_COLOR = {"OPV": (250, 212, 60), "Penta": (203, 170, 218), "Rota": (246, 178, 206), "PCV": (250, 206, 152),
             "IPV": (88, 160, 214), "BCG": (108, 104, 172), "Hep B": (196, 222, 122), "MR": (245, 138, 64),
             "JE": (164, 218, 242), "Vitamin": (214, 166, 136), "DPT": (118, 196, 146), "TT": (240, 128, 128)}
# (column heading, days after birth, five row slots as printed)
YEAR1 = [("BIRTH", 0, ["OPV-0", "Hep B", "BCG", None, None]),
         ("1½ MONTHS", 42, ["OPV-1", "Penta-1", "Rota-1", "PCV-1", "IPV-1"]),
         ("2½ MONTHS", 70, ["OPV-2", "Penta-2", "Rota-2", None, None]),
         ("3½ MONTHS", 98, ["OPV-3", "Penta-3", "Rota-3", "PCV-2", "IPV-2"]),
         ("9 MONTHS", 270, ["MR-1", "JE-1", "Vitamin A-1", "PCV booster", None])]
YEAR2 = [("16-24 MONTHS", 490, ["DPT Booster-1", "Vitamin A-2", "MR-2", "JE-2", "OPV Booster"]),
         ("5-6 YEARS", 1825, ["DPT Booster-2", None, None, None, None]),
         ("10 YEARS", 3650, ["TT", None, None, None, None]),
         ("16 YEARS", 5840, ["TT", None, None, None, None])]
VIT_A = [("Vit-A-3", "2 years", 730), ("Vit-A-4", "2.5 years", 912), ("Vit-A-5", "3 years", 1095),
         ("Vit-A-6", "3.5 years", 1277), ("Vit-A-7", "4 years", 1460), ("Vit-A-8", "4.5 years", 1642),
         ("Vit-A 9", "5 years", 1825)]
NEONATAL = ["Keep the child warm.", "Start breastfeeding within 1 hr after birth", "Feed the baby only mother's milk",
            "Do not bathe the child for the first 48 hours", "Keep the cord dry", "Keep the child away from sick people",
            "Special care if child < 2.5 kg at birth."]
DANGER = ["Is sucking weakly or refuses to breast feed", "Is unable to cry or has difficulty in breathing",
          "Has yellow palms and soles", "Has fever or is cold to touch", "Has blood in stools or convulsions,",
          "Is lethargic or unconscious"]
KEY_MESSAGES = ["1) What vaccine was given and what disease it prevents",
                "2) When and where to come for the next visit",
                "3) What minor adverse events could occur and how to deal with them.",
                "4) To keep the immunization card safe and bring it along for the next visit"]
MISSED_HEAD = ["NAME & DOSE OF VACCINE MISSED", "DATE OF VACCINE DOSE MISSED", "REASON WHY VACCINE DOSE MISSED",
               "NEXT SESSION DATE FOR MISSED DOSE", "SIGN OF ANM"]
VILLAGES = ["Kheri", "Bhagwanpura", "Dhablan", "Sanaur", "Ghanaur", "Bahadurgarh", "Rampur", "Nabha Road"]
DATE_GIVEN = "DATE GIVEN (mm/dd/yyyy):"


def _vax_color(v: str):
    return next((c for k, c in VAX_COLOR.items() if v.startswith(k)), (220, 220, 220))


def _card_date(day: dt.date, order: str) -> str:
    return day.strftime("%m/%d/%Y") if order == "mdy" else day.strftime("%d/%m/%y")


def _family(rng: random.Random, today: dt.date) -> dict:
    p = Patient(rng, child=True, on=today)
    last = p.last
    village = rng.choice(VILLAGES)
    city, state, pin = rng.choice(CITIES)
    return {"p": p, "mother": f"{rng.choice(FEMALE)} {last}", "father": f"{rng.choice(MALE)} {last}",
            "village": village, "city": city, "pin": pin,
            "rch": str(rng.randint(10**11, 10**12 - 1)), "child_rch": str(rng.randint(10**11, 10**12 - 1)),
            "asha": f"{rng.choice(FEMALE)} {rng.choice(LAST)}", "anm": f"{rng.choice(FEMALE)} {rng.choice(LAST)}"}


def _date_slot(sh: Form, x0: float, y0: float, x1: float, y1: float, day: dt.date | None, order: str) -> None:
    """White cell with two printed slashes; the date written between them, recorded as it reads (dd/mm/yy)."""
    sh.d.rectangle([x0, y0, x1, y1], fill=(255, 255, 255), outline=(190, 190, 190), width=2)
    w = x1 - x0
    for k in (1, 2):
        sx = x0 + w * k / 3
        sh.d.line([sx + 6, y0 + (y1 - y0) * 0.28, sx - 6, y1 - (y1 - y0) * 0.22], fill=(110, 110, 110), width=2)
    if not day:
        return
    parts = _card_date(day, order).split("/")
    size = int(min((y1 - y0) * 0.5, w / 5.2) * HAND_SCALE[sh.hand])
    f = font(size, sh.hand)
    box = None
    for k, part in enumerate(parts):
        cx = x0 + w * (k + 0.5) / 3 + sh.rng.uniform(-3, 3)
        cy = (y0 + y1) / 2 + sh.rng.uniform(-3, 3)
        sh._quiet(cx, cy, part, f, sh.ink, "mm")
        b = sh.d.textbbox((cx, cy), part, font=f, anchor="mm")
        box = list(b) if box is None else [min(box[0], b[0]), min(box[1], b[1]), max(box[2], b[2]), max(box[3], b[3])]
    sh._record("/".join(parts), box)


def _bullets(sh: Form, x: float, items: list[str], size: int, width: float, color=BLACK) -> None:
    for it in items:
        sh.d.ellipse([x, sh.y + size * 0.4, x + 7, sh.y + size * 0.4 + 7], fill=color)
        sh.say(it, size, x=x + 18, width=width - 18, gap=1.3, color=color)


def mcp_identification(rng: random.Random, bilingual: bool, fam: dict) -> tuple[Form, dict]:
    sh = Form((900, 2560), rng, bilingual, margin=48)
    sh.d.rectangle([0, 0, sh.w, sh.h], fill=MCP_GREEN_BG)
    p = fam["p"]
    # header: a placeholder state-logo roundel, the two ministries and the title
    sh.d.ellipse([40, 30, 130, 120], outline=(90, 90, 90), width=2)
    sh.text(85, 62, "State", 14, "lsans", anchor="ma")
    sh.text(85, 80, "logo", 14, "lsans", anchor="ma")
    sh.y = 150
    sh.say("MINISTRY OF HEALTH AND FAMILY WELFARE", 22, False, "center", gap=1.3)
    sh.say("MINISTRY OF WOMEN AND CHILD DEVELOPMENT", 22, False, "center", gap=1.3)
    sh.y += 8
    sh.say("MOTHER AND CHILD", 52, True, "center", gap=1.15)
    sh.say("PROTECTION CARD", 52, True, "center", gap=1.15)
    if bilingual:
        sh.say("मातृ एवं शिशु सुरक्षा कार्ड", 30, False, "center", style="deva")
    sh.y += 10
    px0, px1 = 210, 690
    sh.d.rectangle([px0, sh.y, px1, sh.y + 300], fill=(255, 255, 255), outline=(120, 180, 110), width=3)
    if rng.random() < 0.45:  # a photo pasted over the caption
        sh.d.rectangle([px0 + 90, sh.y + 20, px1 - 90, sh.y + 280], fill=(170, 160, 150))
        sh.d.ellipse([px0 + 180, sh.y + 60, px1 - 180, sh.y + 190], fill=(120, 100, 90))
    else:
        sh.text((px0 + px1) / 2, sh.y + 250, "paste photo of child here", 22, "lsans", (60, 140, 60), "ma")
    sh.y += 320
    sh.d.rectangle([px0, sh.y, px1, sh.y + 80], fill=(176, 214, 150))
    sh.text(px0 + 20, sh.y + 14, "Is the pregnancy", 20, "lsans_bold")
    sh.text(px0 + 20, sh.y + 42, "high risk?", 20, "lsans_bold")
    high = rng.random() < 0.15
    sh.d.rectangle([px1 - 80, sh.y + 12, px1 - 24, sh.y + 68], fill=(255, 255, 255), outline=BLACK, width=2)
    if high:
        sh._tick(px1 - 74, sh.y + 18, 44)
    sh.y += 110

    lmp = p.dob - dt.timedelta(days=rng.randint(266, 290))
    edd = lmp + dt.timedelta(days=280)
    order = rng.choice(["dmy", "dmy", "mdy"])
    births = rng.choice([(1, 0), (2, 1), (2, 1), (3, 2)])
    fac = rng.choice(["CHC", "PHC", "District Hospital"])
    hosp = f"{fac} {fam['village'] if fac != 'District Hospital' else fam['city']}"
    weight = f"{rng.uniform(2.3, 3.7):.1f} kg"
    child_name = p.name if rng.random() < 0.7 else f"B/O {fam['mother'].split()[0]}"
    reg_no = f"{rng.randint(1, 999)}/{p.dob.year}"
    aww = str(rng.randint(10, 250))
    sz, rh = 22, 50
    W, M = sh.w, sh.m

    def head(t):
        sh.put(M, sh.y, t, 22, True)
        sh.y += 40

    def row(*cells):
        """cells: (label, value, x_from, x_to)"""
        for lab, val, a, b in cells:
            sh.fill(a, sh.y, lab, val, sz, to=b)
        sh.y += rh

    def full(lab, val):
        row((lab, val, M, W - M))

    def pair(l1, v1, l2, v2, split=0.58):
        row((l1, v1, M, W * split - 14), (l2, v2, W * split, W - M))

    def date_s(day):
        return _card_date(day, order)

    head("FAMILY IDENTIFICATION")
    pair("Mother's name", fam["mother"], "Age", str(rng.randint(19, 36)), 0.66)
    full("Father's name", fam["father"])
    full("Address", f"Vill. {fam['village']}, {fam['city']}")
    mob_m, mob_f = f"9{rng.randint(100000000, 999999999)}", f"{rng.choice('6789')}{rng.randint(100000000, 999999999)}"
    pair("Mobile Number Mother", mob_m, "Father", mob_f, 0.6)
    full("MCTS/RCH ID", fam["rch"])
    bank = rng.choice(["SBI", "PNB", "Bank of Baroda", "Canara Bank", "Gramin Bank"])
    full("Bank & Branch Name", f"{bank}, {fam['village']}")
    acc, ifsc = str(rng.randint(10**10, 10**12)), f"{rng.choice(['SBIN0', 'PUNB0', 'BARB0', 'CNRB0'])}{rng.randint(100000, 999999)}"
    full("Account No. & IFSC Code", f"{acc} {ifsc}")
    head("PREGNANCY RECORD")
    full("Date of last menstrual period", date_s(lmp))
    full("Expected date of delivery", date_s(edd))
    full("No. of pregnancies / previous live births", f"{births[0]} / {births[1]}")
    full("Last delivery conducted at", rng.choice(["Home", f"PHC {fam['village']}", "District Hospital"]) if births[1] else "")
    full("Current delivery", rng.choice(["Institutional", "Normal, institutional", "LSCS"]) + f" - {hosp}")
    head("BIRTH RECORD")
    full("Child's Name", child_name)
    pair("Date of Birth", date_s(p.dob), "Birth Weight", weight, 0.55)
    y = sh.y
    x = sh.opts(M, y - 2, ["Male", "Female"], p.sex, size=sz, box=20, after=False)
    sh.fill(x + 10, y, "Birth Registration No.", reg_no, sz)
    sh.y += rh
    full("MCTS/RCH ID (Child)", fam["child_rch"])
    head("INSTITUTIONAL IDENTIFICATION")
    pair("AWW No.", aww, "Block/Village/Ward", fam["village"], 0.48)
    pair("ASHA", fam["asha"], "ANM", fam["anm"], 0.48)
    full("SHC / Clinic", f"SHC {fam['village']}")
    pair("PHC / Town", f"PHC {fam['village']}", "Hospital / FRU", hosp if fac != "PHC" else f"CH {fam['city']}", 0.48)
    anm_mob = f"9{rng.randint(100000000, 999999999)}"
    full("ANM Contact No.", anm_mob)
    full("Hospital Contact No.", f"0{rng.randint(100, 999)}-{rng.randint(2000000, 2999999)}")
    awc = str(rng.randint(100, 999))
    pair("AWC Reg No.", awc, "Date", date_s(p.dob + dt.timedelta(days=rng.randint(1, 20))), 0.48)
    sub = str(rng.randint(100, 999))
    pair("Sub-center Reg. No.", sub, "Date", date_s(p.dob + dt.timedelta(days=rng.randint(1, 20))), 0.48)
    full("Referred to", "")
    y0 = sh.y
    sh.y += 14
    aad_c = f"XXXX XXXX {rng.randint(1000, 9999)}" if rng.random() < 0.4 else ""
    aad_m = f"XXXX XXXX {rng.randint(1000, 9999)}" if rng.random() < 0.7 else ""
    row(("Child's Aadhaar No.", aad_c, M + 16, W - M - 16))
    row(("Mother's Aadhaar No.", aad_m, M + 16, W - M - 16))
    sh.d.rectangle([M, y0, W - M, sh.y], outline=BLACK, width=2)
    sh.y += 16
    sh.fill(M, sh.y, "Ambulance Toll Free Number:-", "108" if rng.random() < 0.7 else "", sz, hand=True)
    sh.footer()
    truth = {"doc_type": "vaccination_card", "layout": "mcp_identification", "format": "MCP card 2018",
             "mother": fam["mother"], "father": fam["father"], "mother_mobile": mob_m, "father_mobile": mob_f,
             "rch_id": fam["rch"], "bank": bank, "account_no": acc, "ifsc": ifsc, "lmp": lmp.isoformat(),
             "edd": edd.isoformat(), "child_name": child_name, "dob": p.dob.isoformat(), "birth_weight": weight,
             "sex": p.sex, "birth_registration_no": reg_no, "child_rch_id": fam["child_rch"], "aww_no": aww,
             "asha": fam["asha"], "anm": fam["anm"], "anm_contact": anm_mob, "awc_reg_no": awc, "subcentre_reg_no": sub,
             "high_risk_pregnancy": high, "date_order": order}
    return sh, truth


def _vaccine_columns(sh: Form, cols, x0: float, col_w: float, gap: float, top: float, dob: dt.date,
                     today: dt.date, order: str, given: list[dict]) -> float:
    rng = sh.rng
    head_h, next_h, cap_h, row_h = 70, 92, 40, 92
    for i, (age, days, slots) in enumerate(cols):
        x = x0 + i * (col_w + gap)
        sh.d.rectangle([x, top, x + col_w, top + head_h], fill=MCP_PURPLE)
        sh.text(x + col_w / 2, top + 20, age, 28, "lsans_bold", (255, 255, 255), "ma")
        y = top + head_h
        due = dob + dt.timedelta(days=days)
        sh.d.rectangle([x, y, x + col_w, y + next_h], fill=(255, 255, 255), outline=MCP_PURPLE, width=3)
        lab = "Expected date of delivery" if age == "BIRTH" else "Next Vaccination Date:"
        sh.text(x + 12, y + 10, lab, 17, "lsans")
        if days and due <= today + dt.timedelta(days=75) and rng.random() < 0.85:
            sh.scrawl(x + 16, y + 40, _card_date(due, order), 24, max_w=col_w - 30)
        y += next_h
        sh.text(x + col_w - 10, y + 10, DATE_GIVEN, 14, "lsans_bold", anchor="ra")
        y += cap_h
        for v in slots:
            if v:
                sh.d.rectangle([x, y, x + col_w * 0.48, y + row_h - 8], fill=_vax_color(v))
                lines_ = [v] if len(v) < 10 or " " not in v else v.rsplit(" ", 1)
                for k, ln in enumerate(lines_):
                    sh.text(x + 10, y + 12 + k * 26, ln, 21, "lsans_bold")
                if v == "Hep B":
                    sh.text(x + 10, y + 40, "give within", 14, "lsans")
                    sh.text(x + 10, y + 58, "24h of birth", 14, "lsans")
                done = due <= today and rng.random() < 0.93
                gd = due + dt.timedelta(days=rng.choice([0, 0, 0, 1, 2, 7, 14, 28])) if done else None
                gd = gd if gd and gd <= today else (due if done else None)
                _date_slot(sh, x + col_w * 0.5, y, x + col_w, y + row_h - 8, gd, order)
                if gd:
                    given.append({"vaccine": v, "date": gd.isoformat()})
            else:
                sh.d.rectangle([x, y, x + col_w, y + row_h - 8], fill=(255, 255, 255), outline=(200, 200, 200), width=2)
            y += row_h
    return top + head_h + next_h + cap_h + 5 * row_h


def mcp_immunization(rng: random.Random, bilingual: bool, fam: dict, today: dt.date, year: int) -> tuple[Form, dict]:
    sh = Form((2560, 960), rng, bilingual, margin=30)
    p = fam["p"]
    order = rng.choice(["dmy", "dmy", "mdy"])
    given: list[dict] = []
    top = 30
    if year == 1:
        bottom = _vaccine_columns(sh, YEAR1, 30, 330, 14, top, p.dob, today, order, given)
        x0, w = 1770, 2560 - 1770 - 30
        sh.y = top
        sh.say("Neonatal Care", 40, True, color=MCP_PURPLE, x=x0, width=w)
        sh.say("Please remember:", 22, True, x=x0, width=w, gap=1.4)
        _bullets(sh, x0, NEONATAL, 19, w)
        sh.y += 10
        y0 = sh.y
        sh.d.rectangle([x0 - 10, y0 - 6, x0 + w, y0 + 290], fill=(214, 40, 56))
        sh.say("Danger signs:", 22, True, x=x0, width=w, color=(255, 255, 255), gap=1.4)
        sh.say("Contact your health worker if the baby:", 20, True, x=x0, width=w, color=(255, 255, 255), gap=1.4)
        _bullets(sh, x0, DANGER, 18, w, (255, 255, 255))
        sh.y = max(sh.y, y0 + 300)
        sh.say("Congratulations! Your child is vaccinated for the 1st year of life.", 20, True, x=x0, width=w,
               color=MCP_PURPLE)
    else:
        bottom = _vaccine_columns(sh, YEAR2, 30, 285, 12, top, p.dob, today, order, given)
        # SIA / OTHER
        x, w = 1232, 330
        sh.d.rectangle([x, top, x + w, top + 70], fill=MCP_PURPLE)
        sh.text(x + w / 2, top + 20, "SIA / OTHER", 28, "lsans_bold", (255, 255, 255), "ma")
        sh.y = top + 82
        rows = [["VACCINE NAME", DATE_GIVEN]]
        if rng.random() < 0.4 and today > p.dob + dt.timedelta(days=200):
            sia_day = p.dob + dt.timedelta(days=rng.randint(150, max(151, (today - p.dob).days)))
            rows.append(["OPV (Pulse Polio)", _card_date(sia_day, order)])
            given.append({"vaccine": "OPV (Pulse Polio)", "date": sia_day.isoformat()})
        rows += [["", ""]] * (7 - len(rows))
        sh.table(rows, [0.45, 0.55], 15, hand_cols={0, 1}, pad=6, x0=x, total=w, min_h=52)
        # VITAMIN A
        x, w = 1574, 420
        sh.d.rectangle([x, top, x + w, top + 70], fill=(214, 166, 136))
        sh.text(x + w / 2, top + 20, "VITAMIN A", 28, "lsans_bold", anchor="ma")
        sh.y = top + 82
        sh.text(x + 110, sh.y, "CHILD AGE", 15, "lsans_bold")
        sh.text(x + w - 8, sh.y, DATE_GIVEN, 13, "lsans_bold", anchor="ra")
        sh.y += 30
        for name_, age_s, days in VIT_A:
            sh.text(x + 6, sh.y + 18, name_, 17, "lsans_bold")
            sh.text(x + 100, sh.y + 18, age_s, 16, "lsans")
            due = p.dob + dt.timedelta(days=days)
            gd = due if due <= today and rng.random() < 0.85 else None
            _date_slot(sh, x + 200, sh.y, x + w, sh.y + 56, gd, order)
            if gd:
                given.append({"vaccine": name_, "date": gd.isoformat()})
            sh.y += 64
        # MISSED DOSE TRACKING
        x, w = 2008, 2560 - 2008 - 30
        sh.d.rectangle([x, top, x + w, top + 50], fill=(60, 110, 180))
        sh.text(x + w / 2, top + 13, "MISSED DOSE TRACKING", 22, "lsans_bold", (255, 255, 255), "ma")
        sh.y = top + 60
        missed = [["", "", "", "", ""]] * 4
        if rng.random() < 0.3 and given:
            v = rng.choice(given)
            miss_day = dt.date.fromisoformat(v["date"]) - dt.timedelta(days=rng.choice([7, 14, 28]))
            missed = [[v["vaccine"], _card_date(miss_day, order), rng.choice(["Child had fever", "Out of village",
                                                                             "Mother unwell", "Session cancelled"]),
                       _card_date(dt.date.fromisoformat(v["date"]), order), rng.choice(["AK", "SN", "RK", "MM"])]] + \
                missed[:3]
        sh.table([MISSED_HEAD] + missed, [0.24, 0.18, 0.24, 0.2, 0.14], 12, hand_cols={0, 1, 2, 3, 4}, pad=5,
                 x0=x, total=w, min_h=60, head_fill=(220, 230, 245))
        sh.y += 10
        sh.say("Congratulations! Your child is vaccinated for the 2nd year of life.", 20, True, x=x, width=w,
               color=MCP_PURPLE)
        # key messages along the bottom
        sh.y = bottom + 12
        sh.say("FOUR KEY MESSAGES ON IMMUNIZATION", 20, True, x=30, width=1180, gap=1.35)
        for k in range(0, 4, 2):
            sh.say("     ".join(KEY_MESSAGES[k:k + 2]), 16, x=30, width=1180, gap=1.35)
    sh.footer()
    truth = {"doc_type": "vaccination_card", "layout": f"mcp_immunization_year{year}", "format": "MCP card 2018",
             "dob": p.dob.isoformat(), "given": given, "date_order": order}
    return sh, truth


def vaccination_card(rng: random.Random, bilingual: bool = False) -> tuple[Form, dict]:
    """One photographed page of an MCP card: identification, or the immunisation record (year 1 or 2)."""
    today = dt.date(2025, 6, 1) + dt.timedelta(days=rng.randint(0, 500))
    fam = _family(rng, today)
    age_days = (today - fam["p"].dob).days
    pages = ["identification", "year1"] + (["year2", "year2"] if age_days > 420 else [])
    page = rng.choice(pages)
    if page == "identification":
        return mcp_identification(rng, bilingual, fam)
    return mcp_immunization(rng, bilingual, fam, today, 1 if page == "year1" else 2)


BUILDERS = {"medical_certificate": medical_certificate, "vaccination_card": vaccination_card}
