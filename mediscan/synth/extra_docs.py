"""More paper types people bring to a clinic, for the OCR benchmark set (mediscan.synth.ocrbench).

The original generators (docs.py, encounter.py, insurance.py) cover what the app parses. These cover the rest of
a typical Indian patient file, in several layouts each, so the app and the OCR engines meet every kind of page:

    rx_handwritten      doctor's pad, prescription written by hand
    opd_notes           OPD case sheet / progress notes in clinical shorthand, by hand
    radiology_report    X-ray, ultrasound, CT, MRI reports
    lab_report_alt      lab reports in other labs' layouts (single test, method column, interpretation)
    pharmacy_invoice    GST tax invoice / cash memo with batch, expiry, MRP
    referral_letter     typed referral letter
    consent_form        dense small-print consent with handwritten fill-ins
    vitals_chart        TPR / vital signs / blood sugar charts, handwritten numbers in a grid
    thermal_receipt     narrow till slips (OPD registration, lab or pharmacy receipt)
    insurance_ecard     health insurance / TPA card

The medical certificate and the vaccination card follow official formats and live in official.py.
Any of them can carry a Hindi line in the letterhead and bilingual labels (`bilingual=True`).
All names, IDs and organisations are fictional.
"""
from __future__ import annotations

import datetime as dt
import random

from .canvas import BLACK, HAND, HAND_SCALE, Canvas, font
from .catalog import CONDITIONS, LAB_TESTS, MEDS
from .textlog import Draw, is_deva

FOOTER = "SYNTHETIC SAMPLE DOCUMENT - generated for MediScan AI testing - not a real patient record"
A4, A5, A5L = (1654, 2339), (1165, 1654), (1654, 1165)  # 200 dpi

FAMILIES = [("regular", "bold"), ("serif", "serif_bold"), ("lsans", "lsans_bold"), ("lserif", "lserif_bold")]
ACCENTS = [BLACK, (20, 50, 130), (120, 20, 30), (10, 90, 60), (60, 30, 110), (0, 95, 115)]

# ---- people, places -----------------------------------------------------------------------------------
MALE = ["Aarav", "Rohan", "Gurpreet", "Rajesh", "Amit", "Vikram", "Arjun", "Imran", "Joseph", "Naveen", "Suresh",
        "Venkatesh", "Karthik", "Senthil", "Abhijit", "Soumya", "Anirban", "Prakash", "Mohammed", "Faisal", "Rakesh",
        "Hemant", "Tenzin", "Lalrin", "Manoj", "Dinesh", "Harish", "Yusuf", "Sanjay", "Jatin", "Balwinder", "Om"]
FEMALE = ["Priya", "Simran", "Neha", "Anjali", "Kavita", "Pooja", "Sunita", "Meera", "Fatima", "Lakshmi", "Nisha",
          "Rekha", "Divya", "Shalini", "Asha", "Sneha", "Revathi", "Kavya", "Deepika", "Sushmita", "Rituparna",
          "Ayesha", "Mary", "Pema", "Lalremruati", "Bhavna", "Hema", "Jyoti", "Manpreet", "Nazia", "Saraswati", "Uma"]
LAST = ["Sharma", "Gupta", "Verma", "Sandhu", "Gill", "Dhillon", "Mehta", "Iyer", "Reddy", "Nair", "Khan", "Patel",
        "Bansal", "Arora", "Kapoor", "Saini", "Banerjee", "Chatterjee", "Das", "Mukherjee", "Pillai", "Menon",
        "Krishnan", "Rao", "Naidu", "Kulkarni", "Deshpande", "Joshi", "Shaikh", "Ansari", "D'Souza", "Fernandes",
        "Bhutia", "Singh", "Yadav", "Mishra", "Tiwari", "Pandey", "Chauhan", "Thakur", "Hussain", "Bora"]
CITIES = [("Patiala", "Punjab", "147001"), ("Ludhiana", "Punjab", "141001"), ("Chandigarh", "Chandigarh", "160017"),
          ("New Delhi", "Delhi", "110017"), ("Jaipur", "Rajasthan", "302001"), ("Lucknow", "Uttar Pradesh", "226001"),
          ("Kolkata", "West Bengal", "700019"), ("Chennai", "Tamil Nadu", "600040"), ("Bengaluru", "Karnataka", "560041"),
          ("Pune", "Maharashtra", "411004"), ("Hyderabad", "Telangana", "500034"), ("Kochi", "Kerala", "682016"),
          ("Guwahati", "Assam", "781005"), ("Ahmedabad", "Gujarat", "380009"), ("Bhopal", "Madhya Pradesh", "462016")]
STREETS = ["House No. {n}, Sector {s}", "#{n}, {s}th Cross, {s2}th Main", "Flat {n}, Block {b}, Green Avenue",
           "{n}, Gandhi Nagar", "{n}/{s}, Shastri Nagar", "Plot {n}, MIG Colony", "{n}, Civil Lines",
           "Door No. {n}-{s}, Ram Nagar", "Qtr No. {n}, Type II, Railway Colony", "Vill. & P.O. Kheri, Teh. Rajpura"]

HOSPITALS = [
    {"name": "Navjeevan Nursing Home", "hi": "नवजीवन नर्सिंग होम", "address": "Near Gurudwara Sahib, Rajpura - 140401",
     "phone": "01762-224518"},
    {"name": "Shanti Devi Memorial Hospital", "hi": "शांति देवी मेमोरियल हॉस्पिटल", "address": "G.T. Road, Khanna - 141401",
     "phone": "01628-230117"},
    {"name": "CityCare Multispeciality Hospital", "hi": "सिटीकेयर मल्टीस्पेशलिटी हॉस्पिटल",
     "address": "Rajpura Road, Patiala - 147001", "phone": "0175-5012000"},
    {"name": "Lotus Women & Child Hospital", "hi": "लोटस महिला एवं शिशु अस्पताल", "address": "14, MG Road, Lucknow - 226001",
     "phone": "0522-4012233"},
    {"name": "Community Health Centre, Bhagwanpura", "hi": "सामुदायिक स्वास्थ्य केंद्र, भगवानपुरा",
     "address": "Block Office Road, Bhagwanpura", "phone": "01764-280102"},
    {"name": "Sri Venkateswara Heart & Multispeciality Centre", "hi": "श्री वेंकटेश्वर हार्ट एंड मल्टीस्पेशलिटी सेंटर",
     "address": "Road No. 3, Banjara Hills, Hyderabad - 500034", "phone": "040-23301188"},
]
CLINICS = [
    {"name": "Arogya Family Clinic", "hi": "आरोग्य फैमिली क्लिनिक", "address": "SCO 14, Leela Bhawan Market, Patiala - 147001",
     "phone": "0175-2210450"},
    {"name": "Healwell Multispeciality Clinic", "hi": "हीलवेल मल्टीस्पेशलिटी क्लिनिक", "address": "22, Mall Road, Ludhiana - 141001",
     "phone": "0161-4006123"},
    {"name": "Sanjeevani Children's Clinic", "hi": "संजीवनी चिल्ड्रन्स क्लिनिक", "address": "12, Sector 22-C, Chandigarh - 160022",
     "phone": "0172-2701846"},
    {"name": "Dr. Menon's Skin & Family Clinic", "hi": "डॉ. मेनन स्किन एंड फैमिली क्लिनिक",
     "address": "1st Floor, Pallavi Complex, Kochi - 682016", "phone": "0484-2390455"},
    {"name": "Shivalik Health Centre", "hi": "शिवालिक हेल्थ सेंटर", "address": "Phase 3B2, Mohali - 160059",
     "phone": "0172-5091234"},
]
IMAGING = [
    {"name": "ClearView Imaging & Diagnostics", "hi": "क्लियरव्यू इमेजिंग एंड डायग्नोस्टिक्स",
     "address": "Opp. Civil Hospital, Patiala - 147001", "phone": "0175-2214477"},
    {"name": "Sai Scan Centre", "hi": "साई स्कैन सेंटर", "address": "Station Road, Bhopal - 462016", "phone": "0755-2551290"},
    {"name": "Precision Path & Imaging", "hi": "प्रिसिजन पैथ एंड इमेजिंग", "address": "Ferozepur Road, Ludhiana - 141001",
     "phone": "0161-2775500"},
]
LABS = [
    {"name": "Lifeline Diagnostics & Pathology Lab", "hi": "लाइफलाइन डायग्नोस्टिक्स", "address": "Opp. Bus Stand, Patiala - 147001",
     "phone": "0175-2300911"},
    {"name": "Medicare Pathology Centre", "hi": "मेडिकेयर पैथोलॉजी सेंटर", "address": "Hazratganj, Lucknow - 226001",
     "phone": "0522-2614450"},
    {"name": "Apex Clinical Laboratory", "hi": "एपेक्स क्लिनिकल लैबोरेटरी", "address": "Anna Nagar West, Chennai - 600040",
     "phone": "044-26162020"},
    {"name": "Suraksha Diagnostic Centre", "hi": "सुरक्षा डायग्नोस्टिक सेंटर", "address": "Salt Lake Sector V, Kolkata - 700091",
     "phone": "033-40012345"},
]
PHARMACIES = [
    {"name": "Sehat Medical Store", "hi": "सेहत मेडिकल स्टोर", "address": "Shop 7, Main Bazaar, Patiala - 147001",
     "phone": "98140 22451"},
    {"name": "Shree Balaji Medicos", "hi": "श्री बालाजी मेडिकोज़", "address": "Near Clock Tower, Ludhiana - 141008",
     "phone": "98722 10458"},
    {"name": "New Life Pharmacy", "hi": "न्यू लाइफ फार्मेसी", "address": "4, Residency Road, Bengaluru - 560025",
     "phone": "080-22214455"},
    {"name": "Jan Seva Chemists", "hi": "जन सेवा केमिस्ट", "address": "Opp. District Hospital, Bhopal - 462001",
     "phone": "94250 77812"},
]
DOCTORS = [
    ("Dr. Anil K. Sharma", "MBBS, MD (Medicine)", "PMC 23418", "Consultant Physician"),
    ("Dr. Navneet Kaur", "MBBS, DNB (Family Medicine)", "PMC 31877", "Family Physician"),
    ("Dr. Sameer Bhalla", "MBBS, MD, DM (Cardiology)", "PMC 19055", "Consultant Cardiologist"),
    ("Dr. R. Venkatesh", "MBBS, MD (Pulmonary Medicine)", "TNMC 45120", "Chest Physician"),
    ("Dr. Shalini Menon", "MBBS, MD (Dermatology)", "TCMC 28811", "Dermatologist"),
    ("Dr. Arvind Kulkarni", "MBBS, MS (Ortho)", "MMC 2009/04/1123", "Orthopaedic Surgeon"),
    ("Dr. Fatima Shaikh", "MBBS, MD (Paediatrics)", "UPMC 51290", "Child Specialist"),
    ("Dr. Sushmita Banerjee", "MBBS, DGO, MS (Obs & Gynae)", "WBMC 63021", "Gynaecologist"),
    ("Dr. Harish Rao", "MBBS, MS (General Surgery)", "KMC 77045", "Consultant Surgeon"),
    ("Dr. Meenakshi Iyer", "MBBS, MD (Radio-diagnosis)", "TNMC 39902", "Consultant Radiologist"),
]
RADIOLOGISTS = [("Dr. Meenakshi Iyer", "MBBS, MD (Radio-diagnosis)"), ("Dr. Pankaj Tiwari", "MBBS, DMRD, DNB"),
                ("Dr. Anirban Das", "MBBS, MD (Radiology)")]
HI = {"name": "नाम", "patient": "रोगी का नाम", "date": "दिनांक", "age": "आयु", "sex": "लिंग", "address": "पता",
      "sign": "हस्ताक्षर", "mobile": "मोबाइल", "father": "पिता का नाम", "mother": "माता का नाम", "total": "कुल",
      "amount": "राशि", "thanks": "धन्यवाद", "certificate": "चिकित्सा प्रमाण पत्र", "consent": "सहमति पत्र",
      "vaccination": "टीकाकरण कार्ड", "receipt": "रसीद", "bill": "बिल", "report": "जांच रिपोर्ट", "opd": "बाह्य रोगी विभाग",
      "weight": "वज़न", "doctor": "चिकित्सक", "ward": "वार्ड"}

# acute / OPD medicines besides catalog.MEDS: (form, brand, generic)
ACUTE = [("Tab.", "Dolo 650", "paracetamol"), ("Tab.", "Crocin Advance", "paracetamol"), ("Cap.", "Becosules", "b-complex"),
         ("Tab.", "Zincovit", "multivitamin + zinc"), ("Syp.", "Calpol 250", "paracetamol"),
         ("Syp.", "Ascoril LS", "ambroxol + levosalbutamol + guaifenesin"), ("Tab.", "Cetzine 10", "cetirizine"),
         ("Tab.", "Sinarest", "paracetamol + phenylephrine + chlorpheniramine"), ("Sachet", "Electral", "ORS"),
         ("Cap.", "Pan D", "pantoprazole + domperidone"), ("Tab.", "Rantac 150", "ranitidine"),
         ("Tab.", "Norflox TZ", "norfloxacin + tinidazole"), ("Tab.", "Meftal Spas", "mefenamic acid + dicyclomine"),
         ("Oint.", "Betnovate N", "betamethasone + neomycin"), ("Cream", "Candid", "clotrimazole"),
         ("Tab.", "Levocet M", "levocetirizine + montelukast"), ("Inj.", "Monocef 1 g", "ceftriaxone"),
         ("Drops", "Otrivin", "xylometazoline"), ("Tab.", "Voveran SR 100", "diclofenac"),
         ("Tab.", "Ultracet", "tramadol + paracetamol"), ("Tab.", "Folvite 5", "folic acid"),
         ("Tab.", "Livogen", "ferrous fumarate + folic acid"), ("Cap.", "Evion 400", "vitamin e"),
         ("Syp.", "Cremaffin", "liquid paraffin + milk of magnesia"), ("Tab.", "Emeset 4", "ondansetron")]
FREQ = ["1-0-1", "1-1-1", "1-0-0", "0-0-1", "0-1-0", "OD", "BD", "TDS", "HS", "SOS", "1-1-0", "QID"]
DUR = ["x 3 days", "x 5 days", "x 5d", "x 7 days", "x 10d", "x 1 week", "x 2 weeks", "x 1 month", "x 15 days", "to continue"]
WHEN = ["after food", "before food", "A/F", "B/F", "empty stomach", "with milk", "at bedtime", "", "", ""]


def wrap(s: str, f, width: float) -> list[str]:
    out, cur = [], ""
    for w in s.split():
        t = f"{cur} {w}".strip()
        if f.getlength(t) <= width or not cur:
            cur = t
        else:
            out.append(cur)
            cur = w
    if cur:
        out.append(cur)
    return out


def d(x: dt.date) -> str:
    return x.strftime("%d/%m/%Y")


def date_fmt(x: dt.date, rng: random.Random) -> str:
    return x.strftime(rng.choice(["%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d/%m/%y", "%d %b %Y", "%d-%b-%Y"]))


class Patient:
    def __init__(self, rng: random.Random, child: bool = False, on: dt.date | None = None):
        self.sex = rng.choice(["Male", "Female"])
        self.first = rng.choice(MALE if self.sex == "Male" else FEMALE)
        self.last = rng.choice(LAST)
        on = on or dt.date(2026, 6, 1)
        years = rng.randint(0, 4) if child else rng.choice([rng.randint(18, 40), rng.randint(40, 85)])
        self.dob = on - dt.timedelta(days=365 * years + rng.randint(15, 350))
        self.age = years
        self.phone = f"{rng.choice('6789')}{rng.randint(100000000, 999999999)}"
        city, state, pin = rng.choice(CITIES)
        self.address = rng.choice(STREETS).format(n=rng.randint(1, 999), s=rng.randint(1, 40), s2=rng.randint(1, 20),
                                                  b=rng.choice("ABCDEFG")) + f", {city}"
        self.city, self.state, self.pin = city, state, pin
        self.uhid = f"{rng.choice(['UH', 'MR', 'CR', 'REG'])}{rng.randint(100000, 9999999)}"
        self.relative = f"{rng.choice(MALE)} {self.last}"

    @property
    def name(self) -> str:
        return f"{self.first} {self.last}"

    @property
    def title(self) -> str:
        return "Mr." if self.sex == "Male" else "Ms."

    def age_sex(self, rng: random.Random) -> str:
        return rng.choice([f"{self.age} Y / {self.sex[0]}", f"{self.age}/{self.sex[0]}", f"{self.age} yrs / {self.sex}",
                           f"{self.age}Y {self.sex}"])


# ---- the page --------------------------------------------------------------------------------------------
class Sheet(Canvas):
    """A Canvas with a flow cursor, a printed type family and helpers for handwriting."""

    def __init__(self, size: tuple[int, int], rng: random.Random, bilingual: bool = False, margin: int = 80):
        Canvas.__init__(self, size[0], size[1], rng.choice(list(HAND)), rng.choice(
            [(25, 35, 140), (20, 20, 90), (30, 30, 35), (15, 60, 150)]), rng.choice(["x", "tick", "fill"]))
        self.rng = rng
        self.reg, self.bold = rng.choice(FAMILIES)
        self.accent = rng.choice(ACCENTS)
        self.bi = bilingual
        self.m = margin
        self.y = margin * 0.7
        self.s = min(1.0, self.w / 1654)  # headings shrink on narrow paper

    def text(self, x, y, s, size=15, style="regular", fill=BLACK, anchor="la"):
        # Lohit Devanagari also has Latin glyphs, so bilingual strings are drawn in it whole
        return super().text(x, y, s, size, "deva" if is_deva(s) else style, fill, anchor)

    def st(self, bold: bool = False) -> str:
        return self.bold if bold else self.reg

    # printed
    def put(self, x, y, s, size=24, bold=False, color=BLACK, anchor="la", style=None) -> float:
        return self.text(x, y, s, size, style or self.st(bold), color, anchor)

    def say(self, s: str, size: int = 24, bold: bool = False, align: str = "left", color=BLACK, gap: float = 1.4,
            style: str | None = None, x: float | None = None, width: float | None = None) -> None:
        style = style or self.st(bold)
        f = font(size, style)
        x0 = self.m if x is None else x
        width = width or self.w - x0 - self.m
        for row in wrap(s, f, width):
            if self.y + size > self.h - 40:  # never write off the paper
                return
            xx = {"left": x0, "center": x0 + width / 2, "right": x0 + width}[align]
            self.text(xx, self.y, row, size, style, color, {"left": "la", "center": "ma", "right": "ra"}[align])
            self.y += size * gap

    def both(self, left: str, right: str, size: int = 24, bold: bool = False) -> None:
        self.put(self.m, self.y, left, size, bold)
        self.put(self.w - self.m, self.y, right, size, bold, anchor="ra")
        self.y += size * 1.45

    def rule(self, width: int = 2, color=BLACK, gap: int = 12) -> None:
        self.y += gap / 2
        self.d.line([self.m, self.y, self.w - self.m, self.y], fill=color, width=width)
        self.y += gap

    def footer(self, s: str = FOOTER) -> None:
        size = max(12, int(16 * self.s))
        f = font(size, "regular")
        while f.getlength(s) > self.w - 20 and size > 9:
            size -= 1
            f = font(size, "regular")
        self.text(self.w / 2, self.h - size * 2.2, s, size, "regular", (120, 120, 120), "ma")

    def label(self, en: str, hi_key: str | None = None) -> str:
        return f"{HI[hi_key]} / {en}" if self.bi and hi_key else en

    # handwritten
    def scrawl(self, x: float, y: float, s: str, size: int = 26, max_w: float | None = None, color=None) -> float:
        """Handwritten value: word by word with small size and baseline jitter. Returns the end x."""
        rng = self.rng
        base = int(size * HAND_SCALE[self.hand])
        f = font(base, self.hand)
        while max_w and base > 12 and f.getlength(s) > max_w:
            base -= 1
            f = font(base, self.hand)
        cx, drift = x, 0.0
        for wd in s.split():
            fs = max(10, round(base * rng.uniform(0.94, 1.06)))
            fw = font(fs, self.hand)
            drift = max(-4.0, min(4.0, drift + rng.uniform(-1.2, 1.2)))
            self.d.text((cx, y + drift + (base - fs) * 0.8), wd, font=fw, fill=color or self.ink)
            cx += fw.getlength(wd) + fw.getlength(" ") * rng.uniform(1.0, 1.6)
        return cx

    def scrawl_block(self, x: float, s: str, size: int = 26, width: float | None = None, line_h: float | None = None,
                     ruled: bool = False) -> None:
        width = width or self.w - x - self.m
        line_h = line_h or size * 1.75
        f = font(int(size * HAND_SCALE[self.hand] * 1.06), self.hand)
        for row in wrap(s, f, width * 0.94):
            if self.y + line_h > self.h - 40:
                return
            if ruled:
                self.d.line([x - 6, self.y + line_h - 6, x + width, self.y + line_h - 6], fill=(150, 170, 200), width=1)
            self.scrawl(x, self.y, row, size)
            self.y += line_h

    def fill(self, x: float, y: float, label: str, value: str, size: int = 24, to: float | None = None,
             hand: bool = True, gap: int = 10) -> float:
        """'Label: ______' with the blank filled in. Returns the x where the blank ends."""
        end = self.put(x, y, label, size)
        to = to or self.w - self.m
        self.d.line([end + gap - 4, y + size * 1.2, to, y + size * 1.2], fill=(90, 90, 90), width=1)
        if value:
            if hand:
                self.scrawl(end + gap, y - size * 0.3, value, size + 2, max_w=to - end - gap - 4)
            else:
                self.put(end + gap, y, value, size)
        return to

    def flow(self, segs: list[tuple[str, str]], size: int = 26, line_h: float | None = None) -> None:
        """Running text with blanks: segs are (text, 'p' printed | 'h' handwritten on an underline)."""
        x0, width = self.m, self.w - 2 * self.m
        line_h = line_h or size * 2.0
        fp = font(size, self.reg)
        fh = font(int(size * HAND_SCALE[self.hand] * 1.06), self.hand)
        cx = x0
        for text, kind in segs:
            f = fh if kind == "h" else fp
            for wd in text.split():
                wl, sp = f.getlength(wd), fp.getlength(" ")
                if cx + wl > x0 + width and cx > x0:
                    cx = x0
                    self.y += line_h
                if kind == "h":
                    self.d.line([cx - 6, self.y + size * 1.2, cx + wl * 1.08 + sp, self.y + size * 1.2],
                                fill=(90, 90, 90), width=1)
                    self.scrawl(cx, self.y - size * 0.3, wd, size)
                    cx += wl * 1.08 + sp
                else:
                    self.text(cx, self.y, wd, size, self.reg)
                    cx += wl + sp
        self.y += line_h

    # tables
    def table(self, rows: list[list[str]], widths: list[float], size: int = 22, header: bool = True,
              hand_cols: set[int] | frozenset = frozenset(), hand_rows_from: int = 1, pad: int = 8,
              x0: float | None = None, total: float | None = None, min_h: float = 0, right: set[int] = frozenset(),
              grid: bool = True, head_fill=(228, 228, 228)) -> None:
        x0 = self.m if x0 is None else x0
        total = total or self.w - x0 - self.m
        cw = [total * w for w in widths]
        fh = font(int(size * HAND_SCALE[self.hand]), self.hand)
        for r, row in enumerate(rows):
            head = header and r == 0
            f = font(size, self.st(head))
            cells = []
            for c, txt in enumerate(row):
                hand = not head and r >= hand_rows_from and c in hand_cols
                ff = fh if hand else f
                cells.append((wrap(str(txt), ff, cw[c] - 2 * pad) if str(txt).strip() else [], hand, ff))
            row_h = max([len(ls) * ff.size * 1.3 for ls, _, ff in cells] + [size * 1.3, min_h]) + 2 * pad
            if self.y + row_h > self.h - 50:  # a real form ends at the paper's edge: drop the rows that don't fit
                break
            x = x0
            for c, (ls, hand, ff) in enumerate(cells):
                if head and head_fill:
                    self.d.rectangle([x, self.y, x + cw[c], self.y + row_h], fill=head_fill)
                if grid:
                    self.d.rectangle([x, self.y, x + cw[c], self.y + row_h], outline=BLACK, width=2)
                ty = self.y + pad
                for ln in ls:
                    tx = x + pad if c not in right else x + cw[c] - pad - ff.getlength(ln)
                    if hand:
                        self.scrawl(tx, ty - 2, ln, size)
                    else:
                        self.text(tx, ty, ln, size, self.st(head))
                    ty += ff.size * 1.3
                x += cw[c]
            if not grid:
                self.d.line([x0, self.y + row_h, x0 + total, self.y + row_h], fill=(170, 170, 170), width=1)
            self.y += row_h
        self.y += 14

    # letterhead
    def letterhead(self, org: dict, extra: list[str] | None = None, title_size: int = 46) -> None:
        rng, s = self.rng, self.s
        ts = int(title_size * s)
        v = rng.choice(["center", "left", "band", "center"])
        lines = [org["address"] + "   Ph: " + org["phone"]] + (extra or [])
        if v == "band":
            band_h = ts * 1.6 + (ts * 0.9 if self.bi else 0) + len(lines) * 24 * s * 1.4 + 20
            self.d.rectangle([0, 0, self.w, band_h], fill=self.accent if self.accent != BLACK else (30, 60, 120))
            self.y = 22
            self.say(org["name"], ts, True, "center", (255, 255, 255))
            if self.bi:
                self.say(org["hi"], int(ts * 0.65), False, "center", (255, 255, 255), style="deva")
            for ln in lines:
                self.say(ln, int(22 * s), False, "center", (235, 235, 235))
            self.y = band_h + 20
            return
        if v == "left":
            # a simple logo: a cross in a circle
            r = int(ts * 0.9)
            cx, cy = self.m + r, self.y + r
            self.d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=self.accent, width=4)
            self.d.rectangle([cx - r * 0.18, cy - r * 0.6, cx + r * 0.18, cy + r * 0.6], fill=self.accent)
            self.d.rectangle([cx - r * 0.6, cy - r * 0.18, cx + r * 0.6, cy + r * 0.18], fill=self.accent)
            x = self.m + 2 * r + 24
            self.say(org["name"], ts, True, "left", self.accent, x=x)
            if self.bi:
                self.say(org["hi"], int(ts * 0.6), False, "left", self.accent, style="deva", x=x)
            for ln in lines:
                self.say(ln, int(22 * s), x=x)
            self.y = max(self.y, cy + r) + 6
        else:
            self.say(org["name"], ts, True, "center", self.accent)
            if self.bi:
                self.say(org["hi"], int(ts * 0.62), False, "center", self.accent, style="deva")
            for ln in lines:
                self.say(ln, int(22 * s), False, "center")
        self.rule(rng.choice([2, 3, 4]), self.accent)

    def crop_height(self, h: int) -> None:
        """Cut unused paper off the bottom (till slips). Keeps the recorded spans."""
        spans = self.d.spans
        self.img = self.img.crop((0, 0, self.w, int(h)))
        self.h = int(h)
        self.d = Draw(self.img)
        self.d.spans = spans


def _hand_med(rng: random.Random) -> tuple[str, dict]:
    if rng.random() < 0.5:
        form, brand, generic = rng.choice(ACUTE)
    else:
        m = rng.choice(list(MEDS.values()))
        form, brand, generic = m.form, m.brand, m.generic
    freq, dur, when = rng.choice(FREQ), rng.choice(DUR), rng.choice(WHEN)
    form_w = rng.choice([form, form.rstrip("."), form.upper().rstrip(".")])
    text = f"{form_w} {brand}  {freq}  {when}  {dur}".replace("  ", " ").strip()
    return text, {"form": form, "brand": brand, "generic": generic, "frequency": freq, "timing": when, "duration": dur}


# ---- 1. handwritten prescription --------------------------------------------------------------------------
COMPLAINTS = ["fever x 3 days", "cough & cold x 5 days", "body ache, headache", "loose motions x 2 days",
              "pain abdomen since morning", "burning micturition", "sore throat, fever", "low back pain x 1 week",
              "itching over both legs", "giddiness on & off", "acidity, bloating", "knee pain (R) x 2 months",
              "breathlessness on exertion", "vomiting x 4 episodes", "rash over trunk"]
DIAGNOSES = ["Viral fever", "URTI", "Acute gastroenteritis", "Acid peptic disease", "UTI", "Mechanical LBP",
             "Allergic dermatitis", "Acute pharyngitis", "Osteoarthritis knee", "Tinea corporis", "AGE with mild dehydration",
             "Vertigo - BPPV", "Bronchitis", "Dengue fever (NS1 +ve)", "Enteric fever"]
ADVICE = ["Plenty of oral fluids", "Steam inhalation BD", "Avoid oily & spicy food", "Rest for 3 days",
          "Review after 5 days", "Review SOS", "CBC, Widal, Dengue NS1", "Hot fomentation", "Salt water gargles",
          "Avoid cold drinks", "Sugar free diet", "Walk 30 min daily", "Review with reports"]


def rx_handwritten(rng: random.Random, bilingual: bool = False) -> tuple[Sheet, dict]:
    sh = Sheet(rng.choice([A5, A5, A4]), rng, bilingual, margin=rng.randint(55, 80))
    doc = rng.choice(DOCTORS)
    clinic = rng.choice(CLINICS)
    s = sh.s
    if rng.random() < 0.5:  # doctor's own pad: name big on the left, clinic on the right
        y0 = sh.y
        sh.say(doc[0], int(40 * s), True, color=sh.accent)
        sh.say(doc[1], int(22 * s))
        sh.say(doc[3] + "   Reg. No. " + doc[2], int(20 * s))
        yl = sh.y
        sh.y = y0
        half = sh.w / 2
        sh.say(clinic["name"], int(26 * s), True, "right", sh.accent, x=half, width=half - sh.m)
        if bilingual:
            sh.say(clinic["hi"], int(22 * s), False, "right", sh.accent, style="deva", x=half, width=half - sh.m)
        sh.say(clinic["address"], int(19 * s), False, "right", x=half, width=half - sh.m)
        sh.say("Ph: " + clinic["phone"], int(19 * s), False, "right", x=half, width=half - sh.m)
        sh.y = max(sh.y, yl)
        sh.rule(3, sh.accent)
    else:
        sh.letterhead(clinic, [f"{doc[0]}, {doc[1]}  |  Reg. No. {doc[2]}"], 42)
    timing = rng.choice(["Timings: 10 AM - 2 PM & 5 PM - 8 PM", "Mon - Sat: 9:30 AM to 1:30 PM", "Sunday Closed"])
    sh.say(timing, int(18 * s), color=(90, 90, 90))
    sh.y += 10
    p = Patient(rng)
    when = dt.date(2025, 1, 1) + dt.timedelta(days=rng.randint(0, 690))
    date_s = date_fmt(when, rng)
    size = int(26 * max(s, 0.85))
    bp = f"{rng.randint(104, 162)}/{rng.randint(64, 98)}"
    pulse, temp = rng.randint(64, 112), rng.choice(["98.4", "98.6", "99", "100.2", "101", "102.4"])
    labelled = rng.random() < 0.7
    if labelled:
        y = sh.y
        sh.fill(sh.m, y, sh.label("Name:", "patient"), f"{p.title} {p.name}" if rng.random() < 0.5 else p.name, 22,
                to=sh.w * 0.62)
        sh.fill(sh.w * 0.64, y, sh.label("Date:", "date"), date_s, 22)
        sh.y += 52
        sh.fill(sh.m, sh.y, sh.label("Age/Sex:", "age"), p.age_sex(rng), 22, to=sh.w * 0.45)
        sh.fill(sh.w * 0.47, sh.y, sh.label("Wt:", "weight"), f"{rng.randint(8, 95)} kg", 22, to=sh.w * 0.66)
        sh.fill(sh.w * 0.68, sh.y, "BP:", bp, 22)
        sh.y += 60
    else:
        sh.scrawl(sh.w - sh.m - 260, sh.y, date_s, size)
        sh.y += size * 1.8
        sh.scrawl(sh.m, sh.y, f"{p.name}  {p.age_sex(rng)}", size)
        sh.y += size * 1.9
    complaint, diag = rng.choice(COMPLAINTS), rng.choice(DIAGNOSES)
    notes = [f"c/o {complaint}"]
    if not labelled or rng.random() < 0.5:
        notes.append(f"O/E: BP {bp} mmHg, PR {pulse}/min, T {temp} F")
    if rng.random() < 0.5:
        notes.append(rng.choice(["Chest - B/L clear", "Throat congested", "P/A soft, mild epigastric tenderness",
                                 "CVS - S1 S2 normal", "No pallor / icterus"]))
    notes.append(f"Dx: {diag}" if rng.random() < 0.6 else f"Imp: {diag}")
    for n in notes:
        sh.scrawl_block(sh.m + 10, n, size)
    sh.y += 6
    sh.put(sh.m, sh.y, "Rx", int(48 * max(s, 0.8)), True, sh.accent)
    sh.y += 64 * max(s, 0.8)
    meds, med_truth = [], []
    for i in range(rng.randint(2, 6)):
        text, mt = _hand_med(rng)
        meds.append(f"{i + 1}. {text}" if rng.random() < 0.8 else text)
        med_truth.append(mt)
    for m in meds:
        sh.scrawl_block(sh.m + 40, m, size, line_h=size * 1.95)
    sh.y += 8
    adv = rng.sample(ADVICE, rng.randint(1, 3))
    sh.scrawl_block(sh.m + 10, "Adv: " + ", ".join(adv), size)
    follow = rng.choice(["Review after 5 days", "Follow up after 1 week", f"F/U on {date_fmt(when + dt.timedelta(days=7), rng)}", ""])
    if follow:
        sh.scrawl_block(sh.m + 10, follow, size)
    sh.y = max(sh.y + 20, sh.h - 200 * s - 40)
    sh.put(sh.w - sh.m, sh.y + 70 * s, sh.label("Signature", "sign"), int(20 * s), anchor="ra")
    sh.footer()
    truth = {"doc_type": "prescription_handwritten", "doctor": doc[0], "clinic": clinic["name"], "patient_name": p.name,
             "age": p.age, "sex": p.sex, "date": when.isoformat(), "date_written": date_s, "complaint": complaint,
             "diagnosis": diag, "vitals": {"bp": bp}, "medications": med_truth, "advice": adv}
    return sh, truth


# ---- 2. OPD case sheet / progress notes ----------------------------------------------------------------
KCO = ["T2DM", "HTN", "CAD", "Hypothyroid", "BA", "CKD", "COPD", "Dyslipidemia"]
EXAM = ["Conscious, oriented", "Afebrile", "No pallor, icterus, cyanosis, clubbing, LAP, oedema", "CVS: S1 S2 +, no murmur",
        "RS: B/L AE +, clear", "RS: B/L basal creps +", "P/A: soft, non-tender, no organomegaly", "CNS: NFND",
        "Pedal oedema +", "Chest: wheeze +"]
PLAN = ["Adv: CBC, LFT, KFT, RBS", "Adv: HbA1c, lipid profile", "Adv: ECG, 2D Echo", "Adv: X-ray chest PA",
        "Adv: USG abdomen", "Adv: TSH", "Cont. same Rx", "Inc. dose of Telma to 80 mg", "Add Tab. Amlong 5 mg OD",
        "Stop Brufen", "Refer to Ophthalmology for fundus", "Diet counselling done", "Review after 2 weeks with reports"]


def opd_notes(rng: random.Random, bilingual: bool = False) -> tuple[Sheet, dict]:
    sh = Sheet(A4, rng, bilingual)
    org = rng.choice(HOSPITALS)
    sh.letterhead(org)
    title = rng.choice(["OPD CASE SHEET", "PROGRESS NOTES", "CONTINUATION SHEET", "OUT-PATIENT RECORD"])
    sh.say(title + (f"  /  {HI['opd']}" if bilingual and title.startswith("O") else ""), 32, True, "center")
    sh.y += 8
    p = Patient(rng)
    dept = rng.choice(["Medicine", "General Medicine", "Cardiology", "Pulmonology", "Endocrinology", "Orthopaedics"])
    doc = rng.choice(DOCTORS)[0]
    y = sh.y
    sh.fill(sh.m, y, sh.label("Name:", "patient"), p.name, 23, to=sh.w * 0.58)
    sh.fill(sh.w * 0.6, y, "UHID:", p.uhid, 23)
    sh.y += 52
    sh.fill(sh.m, sh.y, sh.label("Age/Sex:", "age"), p.age_sex(rng), 23, to=sh.w * 0.36)
    sh.fill(sh.w * 0.38, sh.y, "Dept:", dept, 23, to=sh.w * 0.66)
    sh.fill(sh.w * 0.68, sh.y, "Unit:", rng.choice(["I", "II", "III", "IV"]), 23)
    sh.y += 52
    sh.fill(sh.m, sh.y, "Consultant:", doc, 23)
    sh.y += 64
    # ruled table: date | notes | sign
    cols = [0.17, 0.7, 0.13]
    total = sh.w - 2 * sh.m
    xs = [sh.m, sh.m + total * cols[0], sh.m + total * (cols[0] + cols[1]), sh.w - sh.m]
    sh.table([["Date / Time", "Clinical Notes", "Sign"]], cols, 22)
    top = sh.y - 14
    entries = []
    when = dt.date(2025, 1, 1) + dt.timedelta(days=rng.randint(0, 600))
    kco = rng.sample(KCO, rng.randint(0, 2))
    for e in range(rng.randint(2, 4)):
        if sh.y > sh.h - 420:
            break
        ds = date_fmt(when, rng)
        sh.scrawl(xs[0] + 10, sh.y + 6, ds, 22, max_w=xs[1] - xs[0] - 16)
        sh.scrawl(xs[0] + 10, sh.y + 44, f"{rng.randint(9, 17)}:{rng.choice(['00', '15', '30', '45'])}", 22)
        lines = [f"Pt c/o {rng.choice(COMPLAINTS)}"]
        if kco and e == 0:
            lines.append("k/c/o " + ", ".join(kco))
        bp = f"{rng.randint(104, 170)}/{rng.randint(64, 100)}"
        lines.append(f"BP {bp} mmHg, PR {rng.randint(60, 110)}/min, SpO2 {rng.randint(91, 99)}% RA")
        lines += rng.sample(EXAM, rng.randint(1, 3))
        lines += rng.sample(PLAN, rng.randint(1, 2))
        for ln in lines:
            if sh.y > sh.h - 160:
                break
            sh.scrawl_block(xs[1] + 12, ln, 24, width=xs[2] - xs[1] - 24, line_h=44)
        entries.append({"date": ds, "notes": lines})
        sh.scrawl(xs[2] + 12, sh.y - 44, rng.choice(["Dr. " + rng.choice(LAST), rng.choice("ABCDEFGHKMNPRS") + "."]), 20,
                  max_w=xs[3] - xs[2] - 20)
        sh.d.line([sh.m, sh.y + 6, sh.w - sh.m, sh.y + 6], fill=(150, 150, 150), width=1)
        sh.y += 16
        when += dt.timedelta(days=rng.choice([7, 14, 15, 30]))
    bottom = max(sh.y, sh.h - 140)
    for x in xs:
        sh.d.line([x, top, x, bottom], fill=BLACK, width=2)
    sh.d.line([sh.m, bottom, sh.w - sh.m, bottom], fill=BLACK, width=2)
    sh.footer()
    return sh, {"doc_type": "opd_notes", "hospital": org["name"], "patient_name": p.name, "uhid": p.uhid,
                "department": dept, "consultant": doc, "entries": entries}


# ---- 3. radiology report -------------------------------------------------------------------------------
def _xray(p, rng):
    normal = ["Both lung fields are clear.", "Bilateral costophrenic angles are clear.", "Cardiac size is within normal limits.",
              "Both domes of diaphragm are normal in position and contour.", "Trachea is central.", "Bony thorax appears normal."]
    imp, find = [], list(normal)
    r = rng.random()
    if r < 0.25:
        find[0] = "Patchy consolidation is seen in the right lower zone."
        imp.append("Right lower zone consolidation - likely pneumonia.")
    elif r < 0.4:
        find[2] = "Cardiothoracic ratio is increased (0.58)."
        imp.append("Cardiomegaly.")
    elif r < 0.5:
        find[1] = "Blunting of left costophrenic angle is seen."
        imp.append("Mild left pleural effusion.")
    return "X-RAY CHEST PA VIEW", find, imp or ["No significant abnormality detected."]


def _usg(p, rng):
    find, imp = [], []
    liver = rng.uniform(12.0, 16.5)
    if rng.random() < 0.4:
        find.append(f"Liver is normal in size ({liver:.1f} cm) and shows diffusely increased echotexture.")
        imp.append(f"Grade {rng.choice(['I', 'II'])} fatty liver.")
    else:
        find.append(f"Liver is normal in size ({liver:.1f} cm) and echotexture. No focal lesion seen.")
    if rng.random() < 0.25:
        c = rng.randint(5, 14)
        find.append(f"Gall bladder is well distended. Multiple calculi are seen, largest measuring {c} mm.")
        imp.append("Cholelithiasis.")
    else:
        find.append("Gall bladder is well distended with normal wall thickness. No calculus seen.")
    find.append("CBD is not dilated. Pancreas and spleen appear normal.")
    rk = (rng.uniform(9.5, 11.5), rng.uniform(4.2, 5.4))
    lk = (rng.uniform(9.5, 11.5), rng.uniform(4.2, 5.4))
    find.append(f"Right kidney measures {rk[0]:.1f} x {rk[1]:.1f} cm. Left kidney measures {lk[0]:.1f} x {lk[1]:.1f} cm.")
    if rng.random() < 0.25:
        s = rng.randint(4, 11)
        side = rng.choice(["right", "left"])
        find.append(f"A {s} mm calculus is seen in the lower pole of the {side} kidney. No hydronephrosis.")
        imp.append(f"{side.title()} renal calculus ({s} mm).")
    else:
        find.append("Both kidneys are normal in size and echotexture. Corticomedullary differentiation is maintained.")
    find.append("Urinary bladder is well distended with normal wall.")
    if p.sex == "Male":
        pv = rng.randint(14, 38)
        find.append(f"Prostate is {'normal' if pv < 25 else 'enlarged'} in size (volume {pv} cc).")
        if pv >= 25:
            imp.append(f"Grade I prostatomegaly ({pv} cc).")
    else:
        find.append(f"Uterus is anteverted and normal in size ({rng.uniform(6.5, 8.5):.1f} x {rng.uniform(3.5, 4.8):.1f} cm). "
                    "Both ovaries are normal.")
    find.append("No free fluid is seen in the abdomen.")
    return "ULTRASOUND WHOLE ABDOMEN", find, imp or ["No significant abnormality detected."]


def _ct(p, rng):
    find = ["No evidence of intracranial haemorrhage or space occupying lesion.",
            "Grey-white matter differentiation is maintained.", "Ventricles and sulci are normal for age.",
            "Midline structures are central.", "Calvarium appears normal."]
    imp = []
    if rng.random() < 0.3:
        find[2] = "Ventricles and sulci are prominent, suggestive of age-related atrophy."
        imp.append("Age-related cerebral atrophy.")
    if rng.random() < 0.2:
        find.insert(1, "A small hypodense lacune is seen in the right basal ganglia.")
        imp.append("Lacunar infarct in the right basal ganglia.")
    return "NCCT HEAD", find, imp or ["No acute intracranial abnormality."]


def _mri(p, rng):
    lvl = rng.choice(["L4-L5", "L5-S1", "L3-L4"])
    find = ["Lumbar lordosis is straightened.", "Vertebral bodies show normal height and marrow signal.",
            f"Diffuse disc bulge at {lvl} is indenting the thecal sac with bilateral neural foraminal narrowing.",
            "Conus medullaris terminates at L1 level and is normal.", "Paravertebral soft tissues are normal."]
    return "MRI LUMBOSACRAL SPINE", find, [f"{lvl} disc bulge with bilateral foraminal narrowing."]


def radiology_report(rng: random.Random, bilingual: bool = False) -> tuple[Sheet, dict]:
    sh = Sheet(A4, rng, bilingual)
    org = rng.choice(IMAGING)
    sh.letterhead(org, ["Digital X-Ray | Ultrasound | CT | MRI | Colour Doppler"])
    p = Patient(rng)
    when = dt.date(2025, 1, 1) + dt.timedelta(days=rng.randint(0, 690))
    title, find, imp = rng.choice([_xray, _usg, _usg, _ct, _mri])(p, rng)
    ref = rng.choice(DOCTORS)[0]
    reg = f"{rng.choice(['RAD', 'IMG', 'R'])}/{when.year}/{rng.randint(1000, 99999)}"
    sh.table([[f"Name: {p.title} {p.name}", f"Reg. No.: {reg}"],
              [f"Age / Sex: {p.age_sex(rng)}", f"Date: {date_fmt(when, rng)}"],
              [f"Ref. by: {ref}", f"Modality: {title.split()[0]}"]], [0.58, 0.42], 23, header=False,
             grid=rng.random() < 0.6)
    sh.say(title, 30, True, "center")
    sh.y += 8
    sh.say(rng.choice(["FINDINGS:", "Findings:", "OBSERVATIONS:"]), 25, True)
    bullets = rng.random() < 0.5
    for f in find:
        if bullets:
            sh.say("- " + f, 24, x=sh.m + 20)
        else:
            sh.say(f, 24)
    sh.y += 10
    sh.say("IMPRESSION:", 25, True)
    for i, x in enumerate(imp, 1):
        sh.say(f"{i}. {x}" if len(imp) > 1 else x, 25, True, x=sh.m + 20)
    sh.y += 20
    sh.say("Note: Findings to be correlated clinically. This report is not valid for medico-legal purposes.", 18,
           color=(90, 90, 90))
    rad = rng.choice(RADIOLOGISTS)
    sh.y = max(sh.y + 50, sh.h - 260)
    sh.say(rad[0], 24, True, "right")
    sh.say(rad[1], 20, False, "right")
    sh.say("Consultant Radiologist", 20, False, "right")
    sh.footer()
    return sh, {"doc_type": "radiology_report", "centre": org["name"], "patient_name": p.name, "study": title,
                "date": when.isoformat(), "reg_no": reg, "referred_by": ref, "findings": find, "impression": imp,
                "radiologist": rad[0]}


# ---- 4. lab report, other layouts ---------------------------------------------------------------------
METHODS = {"COMPLETE BLOOD COUNT": "Automated cell counter", "DIABETES PROFILE": "Hexokinase / HPLC",
           "LIPID PROFILE": "Enzymatic", "KIDNEY FUNCTION TEST": "Kinetic / Jaffe", "ELECTROLYTES": "ISE Direct",
           "LIVER FUNCTION TEST": "IFCC", "THYROID PROFILE": "CLIA"}
EXTRA_TESTS = [("COMPLETE BLOOD COUNT", "Haematocrit (PCV)", "%", 36.0, 46.0, 1), ("COMPLETE BLOOD COUNT", "MCV", "fL", 83.0, 101.0, 1),
               ("COMPLETE BLOOD COUNT", "Neutrophils", "%", 40.0, 80.0, 0), ("COMPLETE BLOOD COUNT", "Lymphocytes", "%", 20.0, 40.0, 0),
               ("COMPLETE BLOOD COUNT", "ESR", "mm/hr", 0.0, 20.0, 0), ("LIVER FUNCTION TEST", "Alkaline Phosphatase", "U/L", 44.0, 147.0, 0),
               ("LIVER FUNCTION TEST", "Total Protein", "g/dL", 6.0, 8.3, 1), ("LIVER FUNCTION TEST", "Albumin", "g/dL", 3.5, 5.2, 1),
               ("THYROID PROFILE", "Total T3", "ng/dL", 80.0, 200.0, 0), ("ELECTROLYTES", "Serum Chloride", "mmol/L", 98.0, 107.0, 0),
               ("VITAMINS", "Vitamin D (25-OH)", "ng/mL", 30.0, 100.0, 1), ("VITAMINS", "Vitamin B12", "pg/mL", 211.0, 911.0, 0)]


def lab_report_alt(rng: random.Random, bilingual: bool = False) -> tuple[Sheet, dict]:
    sh = Sheet(rng.choice([A4, A4, A5]), rng, bilingual, margin=rng.randint(60, 90))
    s = sh.s
    org = rng.choice(LABS)
    sh.letterhead(org, ["NABL Accredited | Home Collection Available"] if rng.random() < 0.6 else None)
    p = Patient(rng)
    when = dt.date(2025, 1, 1) + dt.timedelta(days=rng.randint(0, 690))
    sid = f"{rng.choice(['SID', 'LAB', 'ACC'])}{rng.randint(1000000, 9999999)}"
    ref = rng.choice(DOCTORS)[0] if rng.random() < 0.8 else "Self"
    info = [("Patient Name", f"{p.title} {p.name}"), ("Age / Gender", p.age_sex(rng)), ("Referred By", ref),
            ("Sample ID", sid), ("Collected", f"{date_fmt(when, rng)} {rng.randint(7, 11)}:{rng.randint(10, 59)} AM"),
            ("Reported", f"{date_fmt(when + dt.timedelta(days=rng.choice([0, 0, 1])), rng)} {rng.randint(1, 7)}:{rng.randint(10, 59)} PM")]
    half = (sh.w - 2 * sh.m) / 2
    sz = int(22 * max(s, 0.8))
    y0 = sh.y
    for i, (k, v) in enumerate(info):
        x = sh.m + (i % 2) * half
        y = y0 + (i // 2) * sz * 1.6
        e = sh.put(x, y, f"{k}", sz, True)
        sh.put(max(e + 12, x + half * 0.36), y, f": {v}", sz)
    sh.y = y0 + 3 * sz * 1.6 + 6
    sh.rule(2)
    tests = [(t.panel, t.name, t.unit, t.low, t.high, t.decimals) for t in LAB_TESTS.values()] + EXTRA_TESTS
    panels = sorted({t[0] for t in tests})
    chosen = rng.sample(panels, rng.randint(1, 2 if sh.w < 1600 else 3))
    results = []
    with_method = rng.random() < 0.5
    for panel in chosen:
        sh.say(panel, int(26 * max(s, 0.8)), True, "center" if rng.random() < 0.5 else "left", sh.accent)
        head = ["Investigation", "Result", "Units", "Reference Range"] + (["Method"] if with_method else [])
        widths = [0.34, 0.14, 0.14, 0.2, 0.18] if with_method else [0.4, 0.16, 0.18, 0.26]
        rows = [head]
        for (pn, name, unit, lo, hi, dec) in (t for t in tests if t[0] == panel):
            lo_ = lo if lo is not None else 0
            hi_ = hi if hi is not None else lo_ * 2
            val = rng.uniform(lo_ * 0.8, hi_ * 1.25) if rng.random() < 0.3 else rng.uniform(lo_ + 0.1 * (hi_ - lo_), hi_ - 0.1 * (hi_ - lo_))
            shown = f"{val:.{dec}f}"
            flag = " H" if hi is not None and val > hi else " L" if lo is not None and val < lo else ""
            rng_txt = f"< {hi:g}" if lo is None else f"> {lo:g}" if hi is None else f"{lo:g} - {hi:g}"
            rows.append([name, shown + flag, unit, rng_txt] + ([METHODS.get(panel, "Photometry")] if with_method else []))
            results.append({"panel": panel, "test": name, "value": shown, "unit": unit, "flag": flag.strip() or "N"})
        sh.table(rows, widths, int(21 * max(s, 0.8)), grid=rng.random() < 0.5, head_fill=(235, 240, 248))
        if sh.y > sh.h - 300:
            break
    if rng.random() < 0.5 and sh.y < sh.h - 360:
        sh.say("Interpretation:", 21, True)
        sh.say("Results relate only to the sample tested. Values outside the reference range should be correlated "
               "with the clinical condition. Kindly consult your doctor.", 19)
    sh.y = max(sh.y + 30, sh.h - 230 * s)
    sh.say("*** End of Report ***", 18, False, "center")
    sh.say(rng.choice(["Dr. Meenakshi Rao, MD (Pathology)", "Dr. Harsh Vardhan, MD (Pathology)",
                       "Dr. Lakshmi Krishnan, MD (Biochemistry)"]), 20, True, "right")
    sh.footer()
    return sh, {"doc_type": "lab_report", "layout": "alt", "lab": org["name"], "patient_name": p.name, "sample_id": sid,
                "referred_by": ref, "date": when.isoformat(), "results": results}


# ---- 5. pharmacy invoice ---------------------------------------------------------------------------------
ONES = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten", "Eleven", "Twelve", "Thirteen",
        "Fourteen", "Fifteen", "Sixteen", "Seventeen", "Eighteen", "Nineteen"]
TENS = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]


def words(n: int) -> str:
    """Indian numbering: 1,23,456 -> One Lakh Twenty Three Thousand Four Hundred Fifty Six."""
    def two(x):
        return ONES[x] if x < 20 else (TENS[x // 10] + (" " + ONES[x % 10] if x % 10 else ""))
    if n == 0:
        return "Zero"
    parts = []
    for div, name in ((10**7, "Crore"), (10**5, "Lakh"), (1000, "Thousand"), (100, "Hundred")):
        if n >= div:
            parts.append(f"{words(n // div) if div == 10**7 else two(n // div)} {name}")
            n %= div
    if n:
        parts.append(two(n))
    return " ".join(parts)


def inr(x: float) -> str:
    return f"{x:,.2f}"


def pharmacy_invoice(rng: random.Random, bilingual: bool = False) -> tuple[Sheet, dict]:
    sh = Sheet(rng.choice([A4, A5L, A5L]), rng, bilingual, margin=rng.randint(50, 80))
    org = rng.choice(PHARMACIES)
    st_code = rng.choice(["03", "07", "09", "19", "29", "33"])
    gstin = f"{st_code}{''.join(rng.choice('ABCDEFGHJKLMNPRSTUVWXYZ') for _ in range(5))}{rng.randint(1000, 9999)}" \
            f"{rng.choice('ABCDEFGHJKLMNP')}1Z{rng.randint(1, 9)}"
    dl = f"D.L. No.: 20B/{rng.randint(100, 999)}/{rng.randint(2015, 2024)}, 21B/{rng.randint(100, 999)}/{rng.randint(2015, 2024)}"
    sh.letterhead(org, [dl + f"   GSTIN: {gstin}"], 40)
    title = rng.choice(["TAX INVOICE", "GST INVOICE", "CASH MEMO", "RETAIL INVOICE"])
    sh.say(title + (f" / {HI['bill']}" if bilingual else ""), 28, True, "center")
    p = Patient(rng)
    when = dt.date(2025, 1, 1) + dt.timedelta(days=rng.randint(0, 690))
    inv = f"{rng.choice(['INV', 'CM', 'SB', 'GST'])}-{rng.randint(1000, 99999)}"
    dr = rng.choice(DOCTORS)[0]
    sh.both(f"Invoice No: {inv}", f"Date: {date_fmt(when, rng)}  {rng.randint(9, 21)}:{rng.randint(10, 59)}", 22)
    sh.both(f"Patient: {p.title} {p.name}", f"Dr.: {dr}", 22)
    if rng.random() < 0.5:
        sh.both(f"Mobile: {p.phone}", f"Payment: {rng.choice(['Cash', 'UPI', 'Card'])}", 22)
    gst = rng.choice([5, 12])
    items, rows, gross, disc_total = [], [], 0.0, 0.0
    head = ["Sr", "Product", "Pack", "Batch", "Exp", "Qty", "MRP", "Disc%", "Amount"]
    for i in range(rng.randint(2, 9 if sh.h > 1500 else 6)):
        if rng.random() < 0.5:
            form, brand, _ = rng.choice(ACUTE)
        else:
            m = rng.choice(list(MEDS.values()))
            form, brand = m.form, m.brand
        pack = {"Syp.": "100 ml", "Drops": "10 ml", "Inj.": "1 vial", "Oint.": "20 g", "Cream": "15 g",
                "Sachet": "21.8 g", "Inh.": "120 MD"}.get(form, rng.choice(["10's", "15's", "1x10", "30's", "1x15"]))
        batch = f"{rng.choice('ABCDEGHKMST')}{rng.choice('ABCDEFGHKLMNPRST')}{rng.randint(10, 99)}{rng.randint(100, 999)}"
        exp = f"{rng.randint(1, 12):02d}/{rng.choice([26, 27, 27, 28, 29])}"
        mrp = round(rng.uniform(18, 420), 2)
        qty = rng.choice([1, 1, 1, 2, 3])
        disc = rng.choice([0, 0, 5, 10, 12, 15, 18, 20])
        amt = round(qty * mrp * (1 - disc / 100), 2)
        gross += qty * mrp
        disc_total += qty * mrp - amt
        rows.append([str(i + 1), f"{form.upper().rstrip('.')} {brand}".upper(), pack, batch, exp, str(qty), inr(mrp),
                     str(disc), inr(amt)])
        items.append({"product": f"{form} {brand}", "pack": pack, "batch": batch, "expiry": exp, "qty": qty, "mrp": mrp,
                      "discount_pct": disc, "amount": amt})
    sh.table([head] + rows, [0.05, 0.3, 0.08, 0.11, 0.08, 0.06, 0.11, 0.08, 0.13], 19, right={5, 6, 7, 8},
             grid=rng.random() < 0.7)
    net = round(gross - disc_total, 2)
    taxable = round(net / (1 + gst / 100), 2)
    half_tax = round((net - taxable) / 2, 2)
    rounded = round(net)
    lines = [("Gross Amount", inr(gross)), ("Less Discount", inr(disc_total)), (f"Taxable Value", inr(taxable)),
             (f"CGST @ {gst / 2:g}%", inr(half_tax)), (f"SGST @ {gst / 2:g}%", inr(half_tax)),
             ("Round Off", f"{rounded - net:+.2f}"), ("NET PAYABLE", inr(rounded))]
    x_lab = sh.w - sh.m - 520 * max(sh.s, 0.8)
    for k, v in lines:
        bold = k == "NET PAYABLE"
        sh.put(x_lab, sh.y, k, 22, bold)
        sh.put(sh.w - sh.m, sh.y, v, 22, bold, anchor="ra")
        sh.y += 32
    sh.y += 8
    sh.say(f"Rupees {words(rounded)} Only", 21, True)
    if sh.y < sh.h - 180:
        sh.say("Goods once sold will not be taken back. Please check expiry before leaving the counter.", 17,
               color=(80, 80, 80))
    sh.put(sh.w - sh.m, sh.h - 110, "For " + org["name"], 19, True, anchor="ra")
    sh.put(sh.w - sh.m, sh.h - 82, "(Pharmacist)", 17, anchor="ra")
    sh.footer()
    return sh, {"doc_type": "pharmacy_invoice", "pharmacy": org["name"], "gstin": gstin, "invoice_no": inv,
                "date": when.isoformat(), "patient_name": p.name, "doctor": dr, "items": items, "gst_pct": gst,
                "net_payable": rounded, "amount_in_words": f"Rupees {words(rounded)} Only"}


# ---- 7. referral letter --------------------------------------------------------------------------------
def referral_letter(rng: random.Random, bilingual: bool = False) -> tuple[Sheet, dict]:
    sh = Sheet(A4, rng, bilingual, margin=rng.randint(90, 130))
    frm = rng.choice(DOCTORS)
    org = rng.choice(CLINICS)
    sh.letterhead(org, [f"{frm[0]}, {frm[1]}"])
    p = Patient(rng)
    when = dt.date(2025, 1, 1) + dt.timedelta(days=rng.randint(0, 690))
    to = rng.choice([x for x in DOCTORS if x != frm])
    hosp = rng.choice(HOSPITALS)
    dept = to[3].replace("Consultant ", "")
    sz = 25
    sh.say(f"Date: {date_fmt(when, rng)}", sz, align="right")
    sh.y += 10
    for ln in ["To,", to[0], to[3], hosp["name"], hosp["address"]]:
        sh.say(ln, sz)
    sh.y += 16
    cond = rng.sample(list(CONDITIONS.values()), rng.randint(1, 3))
    reason = rng.choice(["further evaluation and management", "expert opinion", "admission and further management",
                         "evaluation of uncontrolled blood sugar", "evaluation of chest pain on exertion"])
    sh.say(f"Subject: Referral of {p.title} {p.name}, {p.age} years, for {reason}", sz, True)
    sh.y += 10
    sh.say("Dear Doctor,", sz)
    sh.y += 6
    known = ", ".join(c.name.lower() for c in cond)
    hist = (f"I am referring {p.title} {p.name}, a {p.age} year old {p.sex.lower()}, a known case of {known}. "
            f"{'He' if p.sex == 'Male' else 'She'} presented to me on {d(when)} with {rng.choice(COMPLAINTS)}. "
            f"On examination BP was {rng.randint(110, 176)}/{rng.randint(70, 104)} mmHg and pulse {rng.randint(60, 118)}/min. ")
    sh.say(hist, sz)
    sh.y += 8
    sh.say("Current medications:", sz, True)
    meds = []
    for c in cond:
        for o in c.meds:
            m = o.med
            line = f"{m.form} {m.brand} ({m.generic}) {m.strength} - {o.frequency}"
            meds.append(line)
            sh.say("- " + line, 24, x=sh.m + 20)
    sh.y += 8
    sh.say("Relevant investigations:", sz, True)
    inv = [f"HbA1c {rng.uniform(5.6, 11.2):.1f} %", f"S. Creatinine {rng.uniform(0.6, 2.4):.2f} mg/dL",
           f"Hb {rng.uniform(9.5, 15.5):.1f} g/dL", "ECG: " + rng.choice(["normal sinus rhythm", "LVH", "T wave inversion V4-V6"])]
    inv = rng.sample(inv, rng.randint(2, 4))
    for x in inv:
        sh.say("- " + x, 24, x=sh.m + 20)
    sh.y += 12
    sh.say("Kindly evaluate and do the needful. Thanking you.", sz)
    sh.y += 30
    sh.say("Yours sincerely,", sz)
    sh.y += 70
    sh.say(frm[0], sz, True)
    sh.say(f"{frm[1]}  |  Reg. No. {frm[2]}", 21)
    if rng.random() < 0.4 and sh.y < sh.h - 160:
        sh.y += 20
        sh.scrawl_block(sh.m, rng.choice(["Pls see urgently", "Kindly do 2D Echo also", "Pt is anxious - pls counsel",
                                          "Thanks!"]), 26)
    sh.footer()
    return sh, {"doc_type": "referral_letter", "from_doctor": frm[0], "to_doctor": to[0], "to_hospital": hosp["name"],
                "department": dept, "patient_name": p.name, "age": p.age, "date": when.isoformat(), "reason": reason,
                "conditions": [c.name for c in cond], "medications": meds, "investigations": inv}


# ---- 8. consent form -------------------------------------------------------------------------------------
CLAUSES = [
    "I have been explained the nature of my illness and the need for the proposed procedure in a language I understand.",
    "The benefits, risks, possible complications and alternative methods of treatment have been explained to me.",
    "I understand that no guarantee or assurance has been given to me about the results of the procedure.",
    "I consent to the administration of anaesthesia as considered necessary by the anaesthetist.",
    "I consent to the transfusion of blood or blood products if found necessary during or after the procedure.",
    "I agree that any tissue removed may be sent for histopathological examination and disposed of as per hospital policy.",
    "I authorise the doctors to perform any additional procedure that may become necessary during the operation.",
    "I understand that complications such as bleeding, infection, allergic reaction or rarely death may occur.",
    "I have had the opportunity to ask questions and all my questions have been answered to my satisfaction.",
    "I agree to follow the instructions given by the treating team before and after the procedure.",
    "I consent to photographs or video recording for medical records, education and research, with my identity protected.",
    "I declare that the information given by me about my health and previous illnesses is true to the best of my knowledge.",
]
HINDI_CLAUSES = ["मुझे मेरी बीमारी, प्रस्तावित ऑपरेशन तथा उसके लाभ और जोखिम मेरी समझ में आने वाली भाषा में समझा दिए गए हैं।",
                 "मैं अपने पूरे होश में और बिना किसी दबाव के इस ऑपरेशन के लिए अपनी सहमति देता/देती हूँ।",
                 "आवश्यकता पड़ने पर खून चढ़ाने की अनुमति भी देता/देती हूँ।"]
PROCEDURES = ["Laparoscopic Cholecystectomy", "Appendicectomy", "Total Knee Replacement (Right)", "Cataract Surgery (Left Eye) with IOL",
              "Lower Segment Caesarean Section", "Coronary Angiography", "Hernioplasty (Inguinal)", "Upper GI Endoscopy",
              "Excision of Lipoma", "TURP"]


def consent_form(rng: random.Random, bilingual: bool = False) -> tuple[Sheet, dict]:
    sh = Sheet(A4, rng, bilingual, margin=rng.randint(70, 100))
    org = rng.choice(HOSPITALS)
    sh.letterhead(org)
    sh.say(rng.choice(["INFORMED CONSENT FOR SURGERY / PROCEDURE", "CONSENT FOR OPERATION AND ANAESTHESIA",
                       "HIGH RISK INFORMED CONSENT"]), 28, True, "center")
    if bilingual:
        sh.say(HI["consent"], 24, False, "center", style="deva")
    sh.y += 6
    p = Patient(rng)
    proc = rng.choice(PROCEDURES)
    surgeon = rng.choice(DOCTORS)[0]
    when = dt.datetime(2025, 1, 1) + dt.timedelta(days=rng.randint(0, 690), hours=rng.randint(7, 20), minutes=rng.randint(0, 59))
    y = sh.y
    sh.fill(sh.m, y, sh.label("Patient Name:", "patient"), p.name, 22, to=sh.w * 0.6)
    sh.fill(sh.w * 0.62, y, "UHID:", p.uhid, 22)
    sh.y += 50
    sh.fill(sh.m, sh.y, sh.label("Age/Sex:", "age"), p.age_sex(rng), 22, to=sh.w * 0.4)
    sh.fill(sh.w * 0.42, sh.y, "Ward/Bed:", f"{rng.choice(['GW', 'PVT', 'SPVT', 'ICU'])}-{rng.randint(1, 40)}", 22)
    sh.y += 50
    sh.fill(sh.m, sh.y, "Procedure:", proc, 22)
    sh.y += 50
    sh.fill(sh.m, sh.y, "Surgeon:", surgeon, 22)
    sh.y += 50
    x = sh.put(sh.m, sh.y, "Anaesthesia:", 22) + 16
    anaes = rng.choice(["General", "Spinal", "Local", "Sedation"])
    for opt in ["General", "Spinal", "Local", "Sedation"]:
        x = sh.checkbox("anaesthesia", opt, opt == anaes, x, sh.y + 3, 18, label_size=21) + 26
    sh.y += 56
    size = rng.randint(18, 21)
    clauses = rng.sample(CLAUSES, rng.randint(7, 11))
    for i, c in enumerate(clauses, 1):
        sh.say(f"{i}. {c}", size, gap=1.35)
        sh.y += 3
    if bilingual:
        sh.y += 6
        for c in HINDI_CLAUSES:
            sh.say(c, size, style="deva", gap=1.5)
    sh.y += 18
    guardian = rng.random() < 0.4
    signer = f"{rng.choice(MALE + FEMALE)} {p.last}" if guardian else p.name
    relation = rng.choice(["Husband", "Wife", "Son", "Daughter", "Father", "Mother", "Brother"]) if guardian else "Self"
    witness = f"{rng.choice(MALE + FEMALE)} {rng.choice(LAST)}"
    rows = [("Signature of patient / guardian:", ""), ("Name:", signer), ("Relationship with patient:", relation),
            ("Date & Time:", f"{date_fmt(when.date(), rng)} {when:%H:%M}"), ("Witness name:", witness),
            ("Doctor obtaining consent:", rng.choice(DOCTORS)[0])]
    for k, v in rows:
        if sh.y > sh.h - 120:
            break
        sh.fill(sh.m, sh.y, k, v, 21, to=sh.w * 0.75)
        sh.y += 50
    sh.footer()
    return sh, {"doc_type": "consent_form", "hospital": org["name"], "patient_name": p.name, "uhid": p.uhid,
                "procedure": proc, "surgeon": surgeon, "anaesthesia": anaes, "signed_by": signer, "relationship": relation,
                "witness": witness, "datetime": when.isoformat(timespec="minutes"), "clauses": clauses}


# ---- 10. vitals / sugar chart -----------------------------------------------------------------------------
def vitals_chart(rng: random.Random, bilingual: bool = False) -> tuple[Sheet, dict]:
    landscape = rng.random() < 0.5
    sh = Sheet((A4[1], A4[0]) if landscape else A4, rng, bilingual, margin=60)
    org = rng.choice(HOSPITALS)
    sh.letterhead(org, None, 36)
    kind = rng.choice(["tpr", "tpr", "sugar"])
    sh.say({"tpr": rng.choice(["TPR CHART", "VITAL SIGNS MONITORING CHART", "NURSING OBSERVATION CHART"]),
            "sugar": "BLOOD SUGAR MONITORING CHART"}[kind], 28, True, "center")
    p = Patient(rng)
    doa = dt.date(2025, 1, 1) + dt.timedelta(days=rng.randint(0, 690))
    ipd = f"IPD/{doa.year}/{rng.randint(1000, 99999)}"
    y = sh.y
    q = (sh.w - 2 * sh.m) / 4
    for i, (k, v) in enumerate([(sh.label("Name:", "patient"), p.name), ("IPD No.:", ipd),
                                (sh.label("Ward:", "ward"), rng.choice(["Medical Ward", "ICU", "Surgical Ward", "HDU", "Private"])),
                                ("Bed:", str(rng.randint(1, 48)))]):
        x = sh.m + i * q
        sh.fill(x, y, k, v, 20, to=x + q - 16)
    sh.y += 60
    readings = []
    times = ["06:00", "10:00", "14:00", "18:00", "22:00", "02:00"]
    day = doa
    if kind == "tpr":
        head = ["Date", "Time", "Temp (F)", "Pulse", "Resp", "BP", "SpO2 %", "Intake (ml)", "Output (ml)", "Sign"]
        rows = [head]
        n = rng.randint(8, 14 if landscape else 18)
        fever = rng.random() < 0.5
        for i in range(n):
            t = times[i % len(times)]
            if i and t == "06:00":
                day += dt.timedelta(days=1)
            r = {"date": d(day)[:5], "time": t, "temp": f"{rng.uniform(98.2, 102.6 if fever else 99.2):.1f}",
                 "pulse": str(rng.randint(68, 118)), "resp": str(rng.randint(14, 26)),
                 "bp": f"{rng.randint(100, 160)}/{rng.randint(60, 96)}", "spo2": str(rng.randint(90, 100)),
                 "in": str(rng.choice([200, 250, 300, 400, 500, 750])) if rng.random() < 0.7 else "",
                 "out": str(rng.choice([150, 200, 300, 400, 600])) if rng.random() < 0.6 else "",
                 "sign": rng.choice(["SN", "RK", "Jyoti", "Mary", "PK"])}
            rows.append([r["date"] if i == 0 or t == "06:00" else "", r["time"], r["temp"], r["pulse"], r["resp"],
                         r["bp"], r["spo2"], r["in"], r["out"], r["sign"]])
            readings.append(r)
        widths = [0.09, 0.08, 0.1, 0.08, 0.07, 0.12, 0.09, 0.13, 0.13, 0.11]
    else:
        head = ["Date", "Time", "Before/After Meal", "Blood Sugar (mg/dL)", "Insulin (units)", "Remarks", "Sign"]
        rows = [head]
        for i in range(rng.randint(8, 16)):
            slot = ["Fasting", "Pre-lunch", "Pre-dinner", "Bedtime"][i % 4]
            if i and slot == "Fasting":
                day += dt.timedelta(days=1)
            bs = rng.randint(78, 340)
            ins = (f"{rng.choice(['Actrapid', 'H. Actrapid', 'Lantus', 'Mixtard'])} {max(2, (bs - 120) // 25)} U"
                   if bs > 150 and slot != "Bedtime" else "")
            rem = "Hypo - juice given" if bs < 80 else ("Informed Dr." if bs > 300 else "")
            r = {"date": d(day)[:5], "slot": slot, "sugar": str(bs), "insulin": ins, "remarks": rem,
                 "sign": rng.choice(["SN", "RK", "Jyoti", "Mary"])}
            rows.append([r["date"] if slot == "Fasting" or i == 0 else "", ["07:00", "12:30", "19:30", "22:00"][i % 4],
                         slot, r["sugar"], ins, rem, r["sign"]])
            readings.append(r)
        widths = [0.1, 0.09, 0.15, 0.16, 0.18, 0.2, 0.12]
    hand_cols = set(range(len(head))) - ({2} if kind == "sugar" else set())
    sh.table(rows, widths, 19 if landscape else 18, hand_cols=hand_cols, pad=6, min_h=34)
    sh.footer()
    return sh, {"doc_type": "vitals_chart", "kind": kind, "hospital": org["name"], "patient_name": p.name, "ipd_no": ipd,
                "readings": readings}


# ---- 11. thermal receipt ---------------------------------------------------------------------------------
def thermal_receipt(rng: random.Random, bilingual: bool = False) -> tuple[Sheet, dict]:
    w = rng.choice([576, 576, 420])
    sh = Sheet((w, 2600), rng, bilingual, margin=18)
    sh.reg, sh.bold = rng.choice([("lmono", "lmono_bold"), ("mono", "lmono_bold"), ("lsans", "lsans_bold")])
    grey = rng.choice([(20, 20, 20), (60, 60, 60), (95, 95, 95)])
    sz = 22 if w > 500 else 17
    kind = rng.choice(["opd", "lab", "pharmacy"])
    org = rng.choice({"opd": HOSPITALS + CLINICS, "lab": LABS, "pharmacy": PHARMACIES}[kind])
    sh.y = 20

    def c(s, bold=False, size=sz):
        sh.say(s, size, bold, "center", grey)

    def lr(a, b, bold=False):
        sh.put(sh.m, sh.y, a, sz, bold, grey)
        sh.put(sh.w - sh.m, sh.y, b, sz, bold, grey, anchor="ra")
        sh.y += sz * 1.45

    def dash():
        sh.say("-" * int((sh.w - 2 * sh.m) / font(sz, sh.reg).getlength("-")), sz, color=grey)

    c(org["name"].upper(), True, sz + 4)
    if bilingual:
        sh.say(org["hi"], sz, False, "center", grey, style="deva")
    c(org["address"])
    c("Ph: " + org["phone"])
    if kind == "pharmacy":
        c(f"GSTIN: 03{rng.randint(10**9, 10**10 - 1)}Z{rng.randint(1, 9)}")
    dash()
    c({"opd": "OPD REGISTRATION SLIP", "lab": "PAYMENT RECEIPT", "pharmacy": "CASH BILL"}[kind], True)
    dash()
    p = Patient(rng)
    when = dt.datetime(2025, 1, 1) + dt.timedelta(days=rng.randint(0, 690), hours=rng.randint(8, 20), minutes=rng.randint(0, 59))
    bill = f"{rng.choice(['R', 'B', 'OP'])}{rng.randint(100000, 999999)}"
    lr("Bill No:", bill)
    lr("Date:", f"{when:%d-%m-%Y %H:%M}")
    lr("UHID:", p.uhid)
    lr("Name:", p.name[:22] if w < 500 else p.name)
    lr("Age/Sex:", f"{p.age}Y/{p.sex[0]}")
    items = []
    if kind == "opd":
        doc = rng.choice(DOCTORS)
        lr("Doctor:", doc[0][:20] if w < 500 else doc[0])
        lr("Token No:", str(rng.randint(1, 120)))
        items = [("Consultation Fee", rng.choice([300, 400, 500, 600, 800, 1000]))]
        if rng.random() < 0.4:
            items.append(("Registration", rng.choice([50, 100, 150])))
    elif kind == "lab":
        tests = rng.sample(["CBC", "LFT", "KFT", "Lipid Profile", "HbA1c", "TSH", "Vitamin D", "Urine R/M", "Blood Sugar F",
                            "Dengue NS1", "Widal", "CRP"], rng.randint(1, 5))
        items = [(t, rng.choice([150, 200, 250, 350, 400, 450, 600, 800, 1200])) for t in tests]
    else:
        for _ in range(rng.randint(1, 5)):
            form, brand, _ = rng.choice(ACUTE)
            items.append((f"{brand[:16]} x{rng.randint(1, 3)}", round(rng.uniform(25, 260))))
    dash()
    lr("Particulars", "Amount", True)
    for n, a in items:
        lr(n, f"{a:.2f}")
    dash()
    total = sum(a for _, a in items)
    disc = rng.choice([0, 0, 0, round(total * 0.1)])
    if disc:
        lr("Discount:", f"-{disc:.2f}")
    lr("TOTAL:", f"{total - disc:.2f}", True)
    mode = rng.choice(["Cash", "UPI", "Card", "UPI"])
    lr("Paid by:", mode)
    upi = ""
    if mode == "UPI":
        upi = str(rng.randint(10**11, 10**12 - 1))
        lr("UPI Ref:", upi)
    dash()
    c("Thank you! Get well soon." if kind != "pharmacy" else "Get well soon. No return without bill.")
    if bilingual:
        sh.say(HI["thanks"], sz, False, "center", grey, style="deva")
    sh.y += 10
    c("SYNTHETIC SAMPLE", False, sz - 4)
    sh.crop_height(sh.y + 40)
    return sh, {"doc_type": "thermal_receipt", "kind": kind, "org": org["name"], "bill_no": bill,
                "datetime": when.isoformat(timespec="minutes"), "patient_name": p.name, "uhid": p.uhid,
                "items": [{"item": n, "amount": a} for n, a in items], "total": total - disc, "payment_mode": mode,
                "upi_ref": upi}


# ---- 12. insurance / TPA card --------------------------------------------------------------------------------
TPAS = ["Suraksha Health TPA Pvt. Ltd.", "Medisure TPA Services", "HealthBridge TPA Ltd.", "Sahyog Health Insurance TPA"]
PLANS = ["Family Floater Gold", "Individual Silver", "Group Mediclaim", "Senior Citizen Care", "Arogya Plus"]


def insurance_ecard(rng: random.Random, bilingual: bool = False) -> tuple[Sheet, dict]:
    sh = Sheet((1012, 638), rng, bilingual, margin=40)
    band = rng.choice([(20, 60, 140), (0, 110, 110), (120, 30, 60), (30, 100, 50)])
    sh.d.rounded_rectangle([2, 2, sh.w - 3, sh.h - 3], 28, outline=(160, 160, 160), width=3)
    sh.d.rounded_rectangle([2, 2, sh.w - 3, 130], 28, fill=band)
    sh.d.rectangle([2, 100, sh.w - 3, 130], fill=band)
    tpa = rng.choice(TPAS)
    plan = rng.choice(PLANS)
    sh.put(sh.m, 22, tpa, 34, True, (255, 255, 255))
    sh.put(sh.m, 74, "HEALTH CARD  |  " + plan, 22, False, (230, 230, 230))
    p = Patient(rng)
    start = dt.date(2025, rng.randint(1, 12), rng.randint(1, 28))
    mid = f"{rng.choice(['ST', 'MS', 'HB', 'SH'])}{rng.randint(10**8, 10**9 - 1)}"
    pol = f"{rng.randint(1000, 9999)}/{rng.randint(10**6, 10**7 - 1)}/{start.year % 100:02d}/{rng.randint(1, 9):03d}"
    rows = [("Name", p.name), ("Member ID", mid), ("Policy No.", pol), ("DOB", d(p.dob)),
            ("Gender", p.sex), ("Relation", rng.choice(["Self", "Spouse", "Son", "Daughter"])),
            ("Valid", f"{d(start)} to {d(start + dt.timedelta(days=364))}")]
    y = 150
    for k, v in rows:
        sh.put(sh.m, y, k, 22, True, (60, 60, 60))
        sh.put(sh.m + 190, y, ": " + v, 23)
        y += 44
    # photo placeholder
    px0, py0 = sh.w - 220, 160
    sh.d.rectangle([px0, py0, px0 + 170, py0 + 200], fill=(225, 225, 225), outline=(150, 150, 150), width=2)
    sh.d.ellipse([px0 + 50, py0 + 30, px0 + 120, py0 + 100], fill=(180, 180, 180))
    sh.d.ellipse([px0 + 25, py0 + 110, px0 + 145, py0 + 230], fill=(180, 180, 180))
    sh.d.rectangle([px0, py0 + 200, px0 + 170, py0 + 240], fill=(255, 255, 255))
    help_no = f"1800-{rng.randint(100, 999)}-{rng.randint(1000, 9999)}"
    sh.put(sh.m, sh.h - 80, f"24x7 Helpline (Toll Free): {help_no}", 19, True, band)
    sh.put(sh.m, sh.h - 52, "Valid only with a government photo ID.  SYNTHETIC SAMPLE CARD", 16, False, (100, 100, 100))
    return sh, {"doc_type": "insurance_card", "tpa": tpa, "plan": plan, "member_name": p.name, "member_id": mid,
                "policy_no": pol, "dob": p.dob.isoformat(), "valid_from": start.isoformat(), "helpline": help_no}


BUILDERS = {"rx_handwritten": rx_handwritten, "opd_notes": opd_notes, "radiology_report": radiology_report,
            "lab_report_alt": lab_report_alt, "pharmacy_invoice": pharmacy_invoice,
            "referral_letter": referral_letter, "consent_form": consent_form, "vitals_chart": vitals_chart,
            "thermal_receipt": thermal_receipt, "insurance_ecard": insurance_ecard}
