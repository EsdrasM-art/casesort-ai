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
