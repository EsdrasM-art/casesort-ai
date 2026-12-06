"""Who may see and change what (NFR-04, NFR-08).

- admin (office administrator): sees every matter, can do every staff action,
  reads the full audit log.
- paralegal: sees only matters assigned to them; reviews candidates, works
  tasks, uploads documents, overrides the queue.
- attorney: sees only matters assigned to them; read-only, except recording a
  decision on items escalated for attorney review.
"""


class AccessDenied(PermissionError):
    pass


def visible_matter_ids(conn, user) -> set[int]:
    if user["role"] == "admin":
        return {r["id"] for r in conn.execute("SELECT id FROM matters")}
    return {r["matter_id"] for r in conn.execute(
        "SELECT matter_id FROM matter_access WHERE user_id = ?", (user["id"],))}


def require_view(conn, user, matter_id) -> None:
    if matter_id not in visible_matter_ids(conn, user):
        raise AccessDenied("You are not assigned to this matter.")


def require_staff(conn, user, matter_id) -> None:
    """Staff actions: review, correct, override, resolve, upload."""
    require_view(conn, user, matter_id)
    if user["role"] not in ("paralegal", "admin"):
        raise AccessDenied("Only staff can change matter records.")


def attorney_for(conn, matter_id):
    return conn.execute(
        "SELECT u.* FROM users u JOIN matter_access a ON a.user_id = u.id"
        " WHERE a.matter_id = ? AND u.role = 'attorney' ORDER BY u.id LIMIT 1",
        (matter_id,),
    ).fetchone()
