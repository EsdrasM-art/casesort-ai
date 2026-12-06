"""Deadline + SLA Monitor.

Looks at one matter's candidate dates and decides which conditions are true:
  - missing_date:  no usable date at all (FR-04)
  - date_conflict: two sources give different values for the same date (FR-05)
It also answers "is this task overdue?" for the queue and the task lists.
"""

from collections import defaultdict
from datetime import date, datetime

from .db import DATE_FIELDS

LIVE = ("candidate", "confirmed", "corrected")   # everything except "rejected"


def date_conditions(conn, matter_id):
    """Return a list of (kind, field, detail) that are true right now."""
    rows = conn.execute(
        "SELECT c.*, d.filename FROM candidates c JOIN documents d ON d.id = c.document_id"
        " WHERE c.matter_id = ? AND c.field IN (?, ?, ?) AND c.status IN (?, ?, ?)",
        (matter_id, *DATE_FIELDS, *LIVE),
    ).fetchall()

    if not rows:
        return [("missing_date", None,
                 "No appointment, hearing or deadline found in this matter's documents.")]

    by_field = defaultdict(dict)          # field -> value -> [filenames]
    for r in rows:
        by_field[r["field"]].setdefault(r["value"], []).append(r["filename"])

    conditions = []
    for field, values in by_field.items():
        if len(values) > 1:
            parts = [f"{_pretty(v)} ({', '.join(sorted(set(f)))})" for v, f in sorted(values.items())]
            conditions.append(("date_conflict", field,
                               f"{label(field)} has {len(values)} different values: " + "; ".join(parts)))
    return conditions


def is_overdue(task, today=None) -> bool:
    today = today or date.today()
    return task["status"] == "open" and date.fromisoformat(task["due_date"]) < today


def label(field: str) -> str:
    return {
        "next_appointment": "Next appointment",
        "hearing_date": "Hearing",
        "filing_deadline": "Filing / response deadline",
        "client_name": "Client name",
        "person_name": "Name on document",
        "matter_number": "Matter number",
        "matter_type": "Matter type",
    }.get(field, field)


def _pretty(iso_value: str) -> str:
    try:
        return datetime.fromisoformat(iso_value).strftime("%b %d, %Y %I:%M %p")
    except ValueError:
        return iso_value
