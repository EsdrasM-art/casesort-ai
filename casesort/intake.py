"""Case Intake Service.

Registers an incoming document under a matter (FR-01), keeps a copy of the
file, and reads its text. A document whose text cannot be read is marked
"unreadable" instead of being dropped (NFR-10).
"""

import hashlib
import shutil
import subprocess
from pathlib import Path

from . import audit

SOURCES = ("scan", "portal_upload", "intake_form", "email", "calendar")
DOC_TYPES = (
    "intake_form",
    "medical_record",
    "insurer_letter",
    "appointment_notice",
    "court_notice",
    "other",
)
MIN_READABLE_CHARS = 40


def read_text(path: Path) -> str:
    """Return the document's text, or '' if it cannot be read."""
    suffix = path.suffix.lower()
    try:
        if suffix in (".txt", ".md"):
            return path.read_text(encoding="utf-8", errors="replace")
        if suffix == ".pdf":
            import pdfplumber

            with pdfplumber.open(path) as pdf:
                return "\n".join((page.extract_text() or "") for page in pdf.pages)
        if suffix in (".png", ".jpg", ".jpeg", ".tif", ".tiff"):
            return _ocr(path)
    except Exception:  # a corrupt file is "unreadable", not a crash
        return ""
    return ""


def _ocr(path: Path) -> str:
    if shutil.which("tesseract") is None:
        return ""
    result = subprocess.run(
        ["tesseract", str(path), "-", "--psm", "4"],
        capture_output=True, text=True, timeout=60,
    )
    return result.stdout if result.returncode == 0 else ""


def find_or_create_matter(conn, matter_number, client_name, actor, paralegal_id=None):
    row = conn.execute(
        "SELECT * FROM matters WHERE matter_number = ?", (matter_number,)
    ).fetchone()
    if row:
        return row["id"]
    cur = conn.execute(
        "INSERT INTO matters (matter_number, client_name, assigned_paralegal, created_at)"
        " VALUES (?, ?, ?, ?)",
        (matter_number, client_name, paralegal_id, audit.now()),
    )
    matter_id = cur.lastrowid
    if paralegal_id:
        conn.execute(
            "INSERT OR IGNORE INTO matter_access (user_id, matter_id) VALUES (?, ?)",
            (paralegal_id, matter_id),
        )
    audit.record(conn, actor, "matter_opened", matter_id,
                 matter_number=matter_number, client_name=client_name)
    return matter_id


def register_document(conn, matter_id, file_path, source, doc_type, actor, upload_dir):
    """Store the file and its metadata. Returns the new document id."""
    if source not in SOURCES:
        raise ValueError(f"unknown source: {source}")
    if doc_type not in DOC_TYPES:
        raise ValueError(f"unknown document type: {doc_type}")

    file_path = Path(file_path)
    data = file_path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()

    stored = Path(upload_dir) / f"{digest[:12]}_{file_path.name}"
    stored.parent.mkdir(parents=True, exist_ok=True)
    stored.write_bytes(data)

    text = read_text(stored)
    status = "registered" if len(text.strip()) >= MIN_READABLE_CHARS else "unreadable"

    cur = conn.execute(
        "INSERT INTO documents (matter_id, filename, source, doc_type, sha256, received_at, status, text)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (matter_id, file_path.name, source, doc_type, digest, audit.now(), status, text),
    )
    audit.record(conn, actor, "document_registered", matter_id,
                 document_id=cur.lastrowid, filename=file_path.name,
                 source=source, doc_type=doc_type, status=status)
    return cur.lastrowid
