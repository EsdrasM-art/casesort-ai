"""Task + Queue Service.

Two jobs:
  1. Follow-up tasks: each open flag becomes a task with an owner and a due date.
  2. The work queue: one ranked list of the matters a user can see (FR-06).

Queue options (staff choose with a selector):
  - "soonest"  (default): pinned matters first, then the soonest CONFIRMED date,
                regardless of whether it is an appointment, hearing or deadline.
  - "priority": staff-set priority level (urgent > normal > low), then soonest date.
  - "overdue":  matters with overdue follow-up tasks first, then soonest date.
Ties on the same date and time: deadlines, then hearings, then appointments,
then matter number. Matters with no confirmed date are never hidden; they are
listed under "Needs a confirmed date".
"""

from datetime import date, datetime, timedelta

from . import access
from .monitor import is_overdue, label

MODES = ("soonest", "priority", "overdue")
TIE_ORDER = {"filing_deadline": 0, "hearing_date": 1, "next_appointment": 2}
PRIORITY_ORDER = {"urgent": 0, "normal": 1, "low": 2}

# How long staff have to act on each kind of flag (business days).
DUE_IN_BUSINESS_DAYS = {
    "missing_date": 2,
    "date_conflict": 1,
    "unreadable_document": 1,
    "matter_mismatch": 1,
}
TASK_TITLES = {
    "missing_date": "Find the next appointment or deadline",
    "date_conflict": "Resolve conflicting dates",
    "unreadable_document": "Get a readable copy of the document",
    "matter_mismatch": "Check if document is filed under the wrong matter",
}


def add_business_days(start: date, days: int) -> date:
    d = start
    while days > 0:
        d += timedelta(days=1)
        if d.weekday() < 5:
            days -= 1
    return d


def default_owner(conn, matter_id):
    """The matter's paralegal; if none is assigned, the first admin."""
    row = conn.execute(
        "SELECT u.* FROM matters m JOIN users u ON u.id = m.assigned_paralegal WHERE m.id = ?",
        (matter_id,),
    ).fetchone()
    return row or conn.execute("SELECT * FROM users WHERE role = 'admin' ORDER BY id").fetchone()


def next_confirmed_date(conn, matter_id, today=None):
    """Soonest confirmed/corrected date that has not passed yet."""
    start = datetime.combine(today or date.today(), datetime.min.time()).isoformat()
    rows = conn.execute(
        "SELECT field, value FROM candidates WHERE matter_id = ? AND status IN ('confirmed', 'corrected')"
        " AND field IN ('next_appointment', 'hearing_date', 'filing_deadline') AND value >= ?",
        (matter_id, start),
    ).fetchall()
    if not rows:
        return None
    return min(rows, key=lambda r: (r["value"], TIE_ORDER[r["field"]]))


def build_queue(conn, user, mode="soonest", today=None):
    """Return (ranked, needs_date) lists of dicts for the matters `user` can see."""
    if mode not in MODES:
        mode = "soonest"
    today = today or date.today()
    ids = access.visible_matter_ids(conn, user)
    ranked, needs_date = [], []

    for m in conn.execute("SELECT * FROM matters WHERE status = 'active' ORDER BY matter_number"):
        if m["id"] not in ids:
            continue
        tasks = conn.execute(
            "SELECT t.*, u.display_name AS owner_name FROM tasks t JOIN users u ON u.id = t.owner_id"
            " WHERE t.matter_id = ? AND t.status = 'open' ORDER BY t.due_date", (m["id"],)
        ).fetchall()
        pending = conn.execute(
            "SELECT COUNT(*) FROM candidates WHERE matter_id = ? AND status = 'candidate'", (m["id"],)
        ).fetchone()[0]
        nxt = next_confirmed_date(conn, m["id"], today)
        item = {
            "matter": dict(m),
            "next_date": nxt["value"] if nxt else None,
            "next_label": label(nxt["field"]) if nxt else None,
            "next_field": nxt["field"] if nxt else None,
            "open_tasks": len(tasks),
            "overdue_tasks": sum(1 for t in tasks if is_overdue(t, today)),
            "attorney_review": sum(1 for t in tasks if t["needs_attorney"]),
            "pending_review": pending,
            "next_task": dict(tasks[0]) if tasks else None,
        }
        (ranked if nxt else needs_date).append(item)

    def key(i):
        base = (i["next_date"], TIE_ORDER[i["next_field"]], i["matter"]["matter_number"])
        if mode == "priority":
            return (-i["matter"]["pinned"], PRIORITY_ORDER[i["matter"]["priority_level"]]) + base
        if mode == "overdue":
            return (-i["matter"]["pinned"], -min(i["overdue_tasks"], 1)) + base
        return (-i["matter"]["pinned"],) + base

    ranked.sort(key=key)
    needs_date.sort(key=lambda i: (-i["matter"]["pinned"], -i["overdue_tasks"], i["matter"]["matter_number"]))
    return ranked, needs_date


def tasks_for(conn, user, only_mine=True, today=None):
    ids = access.visible_matter_ids(conn, user)
    rows = conn.execute(
        "SELECT t.*, m.matter_number, m.client_name, u.display_name AS owner_name, f.kind AS flag_kind"
        " FROM tasks t JOIN matters m ON m.id = t.matter_id JOIN users u ON u.id = t.owner_id"
        " LEFT JOIN flags f ON f.id = t.flag_id"
        " WHERE t.status = 'open' ORDER BY t.due_date, t.id"
    ).fetchall()
    out = []
    for t in rows:
        if t["matter_id"] not in ids or (only_mine and t["owner_id"] != user["id"]):
            continue
        out.append(dict(t, overdue=is_overdue(t, today)))
    return out
