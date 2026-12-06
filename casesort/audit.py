"""Outcome + Audit Record.

Every registration, extraction, review action, override, flag and task change
is written here with who did it and when (FR-10, NFR-09). Rows are only ever
inserted, never updated or deleted.
"""

import json
from datetime import datetime


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def record(conn, actor: str, action: str, matter_id=None, **detail) -> None:
    conn.execute(
        "INSERT INTO audit_log (ts, actor, action, matter_id, detail) VALUES (?, ?, ?, ?, ?)",
        (now(), actor, action, matter_id, json.dumps(detail, default=str)),
    )


def history(conn, matter_id=None):
    if matter_id is None:
        rows = conn.execute("SELECT * FROM audit_log ORDER BY id").fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM audit_log WHERE matter_id = ? ORDER BY id", (matter_id,)
        ).fetchall()
    return [dict(r, detail=json.loads(r["detail"])) for r in rows]


def search(conn, field=None, action=None, actor=None, matter_id=None, text=None):
    """Filter the audit log, newest first.

    field   a fact or date type, e.g. "next_appointment" or "matter_type"
    action  e.g. "candidate_corrected", "queue_pinned"
    actor   a username or "system:..."
    text    any words in the entry's details (case-insensitive)
    """
    rows = history(conn, matter_id)
    text = (text or "").strip().lower()
    out = []
    for r in reversed(rows):
        if field and r["detail"].get("field") != field:
            continue
        if action and r["action"] != action:
            continue
        if actor and r["actor"] != actor:
            continue
        if text and text not in (r["action"] + " " + r["actor"] + " " + json.dumps(r["detail"])).lower():
            continue
        out.append(r)
    return out


def filter_choices(conn):
    """Values to offer in the audit log's filter menus."""
    rows = history(conn)
    return {
        "fields": sorted({r["detail"]["field"] for r in rows if r["detail"].get("field")}),
        "actions": sorted({r["action"] for r in rows}),
        "actors": sorted({r["actor"] for r in rows}),
    }
