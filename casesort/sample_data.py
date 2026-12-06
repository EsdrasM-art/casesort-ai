"""Synthetic demo data. All people, matters and documents are invented.

Dates are written relative to today, so the demo never goes stale.
Each matter shows one behavior:

  2026-PI-0141  Maria Lopez     two sources disagree on the appointment time
  2026-PI-0152  David Chen      insurer deadline (PDF), therapy appointment tomorrow,
                                and a misfiled court notice
  2026-PI-0163  Aisha Thompson  hearing moved: conflict on a legal date -> attorney
  2026-PI-0170  Robert Kim      medical record with no upcoming date -> missing date
  2026-PI-0178  Grace Okafor    unreadable scan + a readable intake form
  2026-PI-0185  Luis Martinez   clean intake form, nothing wrong
"""

from datetime import date, datetime, timedelta
from pathlib import Path

USERS = [
    # username, display name, role
    ("pat", "Pat Rivera (Paralegal)", "paralegal"),
    ("sam", "Sam Patel (Paralegal)", "paralegal"),
    ("alex", "Alex Morgan (Office Administrator)", "admin"),
    ("jordan", "Jordan Hayes (Attorney)", "attorney"),
]
DEMO_PASSWORD = "demo"

# matter number, client, paralegal
MATTERS = [
    ("2026-PI-0141", "Maria Lopez", "pat"),
    ("2026-PI-0152", "David Chen", "pat"),
    ("2026-PI-0163", "Aisha Thompson", "sam"),
    ("2026-PI-0170", "Robert Kim", "pat"),
    ("2026-PI-0178", "Grace Okafor", "sam"),
    ("2026-PI-0185", "Luis Martinez", "pat"),
]


def _d(days: int, hour: int = 9, minute: int = 0, today=None) -> str:
    """A readable date `days` from today, e.g. 'December 9, 2026 at 2:30 PM'."""
    when = datetime.combine((today or date.today()) + timedelta(days=days), datetime.min.time())
    when = when.replace(hour=hour, minute=minute)
    return f"{when.strftime('%B')} {when.day}, {when.year} at {when.strftime('%I:%M %p').lstrip('0')}"


def documents(today=None):
    """Return (matter_number, filename, source, doc_type, text) for each demo document.
    Text of None means 'write a PDF with no readable text' (a bad scan)."""
    t = today
    return [
        ("2026-PI-0141", "lopez_intake_form.txt", "intake_form", "intake_form",
         f"ASHFORD LEGAL PARTNERS - CLIENT INTAKE FORM\n"
         f"Client Name: Maria Lopez\nMatter No.: 2026-PI-0141\nMatter Type: Auto accident\n"
         f"Summary: Rear-end collision on I-95. Client reports back pain.\n"
         f"Follow-up appointment with client at our office: {_d(3, 10, 0, t)}\n"),
        ("2026-PI-0141", "lopez_clinic_notice.txt", "portal_upload", "appointment_notice",
         f"Coastal Spine & Rehab - Appointment Notice\nPatient: Maria Lopez\n"
         f"Referring firm matter no. 2026-PI-0141\n"
         f"Your appointment is confirmed for {_d(3, 14, 30, t)}. Please arrive 15 minutes early.\n"),

        ("2026-PI-0152", "chen_insurer_letter.pdf", "email", "insurer_letter",
         f"Sunshine Mutual Insurance - Claims Department\nRe: Claim of David Chen\n"
         f"Your file no. 2026-PI-0152\n"
         f"We have received the medical bills submitted to date.\n"
         f"Please respond by {_d(9, 17, 0, t)} with the remaining records listed below.\n"
         f"- Emergency room records\n- Physical therapy notes\n"),
        ("2026-PI-0152", "chen_therapy_reminder.txt", "portal_upload", "appointment_notice",
         f"Sunrise Physical Therapy - Appointment Reminder\nPatient: David Chen\n"
         f"Referring firm file no. 2026-PI-0152\n"
         f"Your appointment is confirmed for {_d(1, 8, 30, t)}.\n"
         f"Please bring your insurance card and a photo ID.\n"),
        ("2026-PI-0152", "court_notice_misfiled.txt", "scan", "court_notice",
         f"COUNTY COURT - NOTICE OF HEARING\nCase No. 2026-PI-0163\nPlaintiff: Aisha Thompson\n"
         f"A hearing is set for {_d(5, 9, 0, t)} in Courtroom 4B.\n"),

        ("2026-PI-0163", "thompson_court_notice.txt", "scan", "court_notice",
         f"COUNTY COURT - NOTICE OF HEARING\nCase No. 2026-PI-0163\nPlaintiff: Aisha Thompson\n"
         f"A hearing is set for {_d(5, 9, 0, t)} in Courtroom 4B.\n"
         f"The witness list must be filed no later than {_d(2, 17, 0, t)}.\n"),
        ("2026-PI-0163", "thompson_amended_notice.txt", "portal_upload", "court_notice",
         f"COUNTY COURT - AMENDED NOTICE\nCase No. 2026-PI-0163\n"
         f"The hearing is reset to {_d(12, 13, 30, t)} in Courtroom 2A.\n"),

        ("2026-PI-0170", "kim_medical_record.txt", "portal_upload", "medical_record",
         f"Bayview Medical Group - Visit Summary\nPatient: Robert Kim\nMatter No.: 2026-PI-0170\n"
         f"Date of visit: {_d(-20, 11, 0, t)}\n"
         f"Chief complaint: neck pain after slip and fall.\nPlan: physical therapy twice weekly.\n"),

        ("2026-PI-0178", "okafor_scanned_folder.pdf", "scan", "other", None),
        ("2026-PI-0178", "okafor_intake_form.txt", "intake_form", "intake_form",
         f"ASHFORD LEGAL PARTNERS - CLIENT INTAKE FORM\n"
         f"Client Name: Grace Okafor\nMatter No.: 2026-PI-0178\nMatter Type: Premises liability\n"
         f"Initial consultation appointment: {_d(1, 9, 30, t)}\n"),

        ("2026-PI-0185", "martinez_intake_form.txt", "intake_form", "intake_form",
         f"ASHFORD LEGAL PARTNERS - CLIENT INTAKE FORM\n"
         f"Client Name: Luis Martinez\nMatter No.: 2026-PI-0185\nMatter Type: Motorcycle accident\n"
         f"Follow-up appointment with client at our office: {_d(7, 15, 0, t)}\n"),
    ]


def write_documents(folder, today=None):
    """Write the demo documents to `folder`. Returns a list of
    (matter_number, path, source, doc_type)."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    out = []
    for matter, name, source, doc_type, text in documents(today):
        path = folder / name
        if name.endswith(".pdf"):
            _write_pdf(path, text)
        else:
            path.write_text(text, encoding="utf-8")
        out.append((matter, path, source, doc_type))
    return out


def _write_pdf(path, text):
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas

    c = canvas.Canvas(str(path), pagesize=letter)
    if text is None:
        # A "scan" with no text layer: just gray shapes, like a bad photocopy.
        c.setFillGray(0.85)
        c.rect(60, 300, 480, 400, fill=1, stroke=0)
        c.setFillGray(0.6)
        for y in range(650, 330, -28):
            c.rect(80, y, 420, 8, fill=1, stroke=0)
    else:
        y = 740
        for line in text.splitlines():
            c.drawString(60, y, line)
            y -= 16
    c.save()
