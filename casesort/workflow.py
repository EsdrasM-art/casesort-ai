"""Workflow Orchestrator.

Runs the pipeline for a new document and applies every human action:

  register -> extract (AI proposes) -> check -> store as "candidate"
           -> monitor flags -> follow-up tasks -> queue
  staff confirm / correct / reject -> monitor runs again -> queue re-ranks

Rules it enforces:
  - Nothing becomes "confirmed" without a staff action (NFR-08).
  - Conflicts are flagged, never guessed (FR-05).
  - A conflict on a hearing or filing deadline needs attorney review.
  - Every step is written to the audit log (FR-10).
"""

from datetime import date

from dateutil import parser as dateparser

from . import access, audit
from .db import DATE_FIELDS, FACT_FIELDS
from .extraction import check_candidates
from .monitor import date_conditions
from .workqueue import (DUE_IN_BUSINESS_DAYS, TASK_TITLES, add_business_days,
                        default_owner)

ATTORNEY_FIELDS = ("hearing_date", "filing_deadline")


class WorkflowError(ValueError):
    pass


# ---------------------------------------------------------------- pipeline

def process_document(conn, document_id, extractor, actor):
    """Extract candidates from a registered document and update the matter."""
    doc = conn.execute("SELECT * FROM documents WHERE id = ?", (document_id,)).fetchone()
    matter_id = doc["matter_id"]
    system = f"system:{extractor.name}"

    if doc["status"] == "unreadable":
        open_flag(conn, matter_id, "unreadable_document", None,
                  f"Could not read text from {doc['filename']}. Nothing was extracted.", actor,
                  document_id=document_id)
        conn.commit()
        return []

    proposed = extractor.extract(doc["text"])
    if getattr(extractor, "last_error", None):
        audit.record(conn, system, "ai_call_failed_used_offline_rules", matter_id,
                     document_id=document_id, error=extractor.last_error)

    accepted, dropped = check_candidates(proposed, doc["text"])
    for c, reason in dropped:
        audit.record(conn, system, "candidate_dropped", matter_id, document_id=document_id,
                     field=c.field, value=c.value, reason=reason)

    ids = []
    for c in accepted:
        cur = conn.execute(
            "INSERT INTO candidates (matter_id, document_id, field, value, original_value,"
            " source_snippet, extractor, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (matter_id, document_id, c.field, c.value, c.value, c.source_snippet,
             extractor.name, audit.now()),
        )
        ids.append(cur.lastrowid)
        audit.record(conn, system, "candidate_extracted", matter_id, candidate_id=cur.lastrowid,
                     document_id=document_id, field=c.field, value=c.value)

    _check_matter_number(conn, matter_id, doc, accepted, actor)
    conn.execute("UPDATE documents SET status = 'processed' WHERE id = ?", (document_id,))
    refresh_flags(conn, matter_id, actor)
    conn.commit()
    return ids


def _check_matter_number(conn, matter_id, doc, accepted, actor):
    matter = conn.execute("SELECT matter_number FROM matters WHERE id = ?", (matter_id,)).fetchone()
    for c in accepted:
        if c.field == "matter_number" and c.value.upper() != matter["matter_number"].upper():
            open_flag(conn, matter_id, "matter_mismatch", None,
                      f"{doc['filename']} names matter {c.value}, but it was filed under "
                      f"{matter['matter_number']}.", actor, document_id=doc["id"])


# ---------------------------------------------------------------- flags + tasks

def open_flag(conn, matter_id, kind, field, detail, actor, document_id=None):
    """Open a flag and its follow-up task, unless the same flag is already open.
    Document flags (unreadable, misfiled) are kept per document."""
    existing = conn.execute(
        "SELECT id FROM flags WHERE matter_id = ? AND kind = ? AND IFNULL(field, '') = IFNULL(?, '')"
        " AND IFNULL(document_id, 0) = IFNULL(?, 0) AND status = 'open'",
        (matter_id, kind, field, document_id),
    ).fetchone()
    if existing:
        conn.execute("UPDATE flags SET detail = ? WHERE id = ?", (detail, existing["id"]))
        return existing["id"]

    cur = conn.execute(
        "INSERT INTO flags (matter_id, kind, field, document_id, detail, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        (matter_id, kind, field, document_id, detail, audit.now()),
    )
    flag_id = cur.lastrowid
    audit.record(conn, "system:monitor", "flag_opened", matter_id, flag_id=flag_id,
                 kind=kind, field=field, document_id=document_id, detail=detail)

    needs_attorney = kind == "date_conflict" and field in ATTORNEY_FIELDS
    owner = access.attorney_for(conn, matter_id) if needs_attorney else None
    owner = owner or default_owner(conn, matter_id)
    due = add_business_days(date.today(), DUE_IN_BUSINESS_DAYS[kind]).isoformat()
    title = TASK_TITLES[kind] + (" (attorney review: legal date)" if needs_attorney else "")
    cur = conn.execute(
        "INSERT INTO tasks (matter_id, flag_id, title, owner_id, due_date, needs_attorney, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?)",
        (matter_id, flag_id, title, owner["id"], due, int(needs_attorney), audit.now()),
    )
    audit.record(conn, "system:orchestrator", "task_created", matter_id, task_id=cur.lastrowid,
                 title=title, owner=owner["username"], due_date=due, needs_attorney=needs_attorney)
    return flag_id


def refresh_flags(conn, matter_id, actor):
    """Re-check missing/conflicting dates. Open new flags; close ones that no
    longer apply because of a staff action (the staff member is the actor)."""
    current = {(k, f): d for k, f, d in date_conditions(conn, matter_id)}
    for (kind, field), detail in current.items():
        open_flag(conn, matter_id, kind, field, detail, actor)

    for flag in conn.execute(
        "SELECT * FROM flags WHERE matter_id = ? AND status = 'open'"
        " AND kind IN ('missing_date', 'date_conflict')", (matter_id,)
    ).fetchall():
        if (flag["kind"], flag["field"]) not in current:
            _close_flag(conn, flag, actor, "Condition cleared by the review actions on this matter.")


def _close_flag(conn, flag, actor, note):
    user_id = _user_id(conn, actor)
    conn.execute(
        "UPDATE flags SET status = 'resolved', resolved_by = ?, resolved_at = ?, resolution_note = ?"
        " WHERE id = ?", (user_id, audit.now(), note, flag["id"]))
    conn.execute(
        "UPDATE tasks SET status = 'done', completed_by = ?, completed_at = ?, completion_note = ?"
        " WHERE flag_id = ? AND status = 'open'", (user_id, audit.now(), note, flag["id"]))
    audit.record(conn, actor, "flag_resolved", flag["matter_id"], flag_id=flag["id"],
                 kind=flag["kind"], note=note)


def _user_id(conn, username):
    row = conn.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
    return row["id"] if row else None


# ---------------------------------------------------------------- staff review (FR-07)

def _candidate(conn, candidate_id):
    c = conn.execute("SELECT * FROM candidates WHERE id = ?", (candidate_id,)).fetchone()
    if c is None:
        raise WorkflowError("No such candidate.")
    return c


def confirm(conn, user, candidate_id):
    c = _candidate(conn, candidate_id)
    access.require_staff(conn, user, c["matter_id"])
    _set_status(conn, user, c, "confirmed", c["value"], "candidate_confirmed")


def correct(conn, user, candidate_id, new_value, reason):
    c = _candidate(conn, candidate_id)
    access.require_staff(conn, user, c["matter_id"])
    if not reason.strip():
        raise WorkflowError("A correction needs a reason.")
    new_value = new_value.strip()
    if c["field"] in DATE_FIELDS:
        try:
            new_value = dateparser.parse(new_value).isoformat(timespec="minutes")
        except (ValueError, OverflowError, TypeError):
            raise WorkflowError("That is not a date and time I can read.") from None
    elif not new_value:
        raise WorkflowError("A corrected value cannot be empty.")
    _set_status(conn, user, c, "corrected", new_value, "candidate_corrected", reason=reason)


def reject(conn, user, candidate_id, reason):
    c = _candidate(conn, candidate_id)
    access.require_staff(conn, user, c["matter_id"])
    if not reason.strip():
        raise WorkflowError("Rejecting a candidate needs a reason.")
    _set_status(conn, user, c, "rejected", c["value"], "candidate_rejected", reason=reason)


def _set_status(conn, user, c, status, value, action, reason=None):
    conn.execute(
        "UPDATE candidates SET status = ?, value = ?, reviewed_by = ?, reviewed_at = ? WHERE id = ?",
        (status, value, user["id"], audit.now(), c["id"]),
    )
    audit.record(conn, user["username"], action, c["matter_id"], candidate_id=c["id"],
                 field=c["field"], old_value=c["value"], new_value=value, reason=reason)
    if c["field"] in FACT_FIELDS and status in ("confirmed", "corrected"):
        _apply_fact(conn, c["matter_id"], c["field"], value)
    refresh_flags(conn, c["matter_id"], user["username"])
    conn.commit()


def _apply_fact(conn, matter_id, field, value):
    # A confirmed client name or matter type updates the matter header.
    # A matter number is never changed this way; a mismatch is a flag instead.
    if field in ("client_name", "matter_type"):
        conn.execute(f"UPDATE matters SET {field} = ? WHERE id = ?", (value, matter_id))


# ---------------------------------------------------------------- flags, tasks, queue

def resolve_flag(conn, user, flag_id, note):
    flag = conn.execute("SELECT * FROM flags WHERE id = ?", (flag_id,)).fetchone()
    if flag is None:
        raise WorkflowError("No such flag.")
    access.require_staff(conn, user, flag["matter_id"])
    if flag["kind"] in ("missing_date", "date_conflict"):
        raise WorkflowError("This flag closes by itself once the dates are reviewed.")
    if not note.strip():
        raise WorkflowError("Resolving a flag needs a note.")
    _close_flag(conn, flag, user["username"], note)
    conn.commit()


def complete_task(conn, user, task_id, note):
    task = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    if task is None or task["status"] != "open":
        raise WorkflowError("No open task with that id.")
    access.require_view(conn, user, task["matter_id"])
    if task["needs_attorney"]:
        if user["role"] != "attorney" and user["role"] != "admin":
            raise access.AccessDenied("Only the attorney can close an attorney-review item.")
    elif user["role"] == "attorney":
        raise access.AccessDenied("Attorneys only close items escalated to them.")
    if not task["needs_attorney"] and _auto_closing(conn, task):
        raise WorkflowError("This task closes by itself once the dates are reviewed.")
    if not note.strip():
        raise WorkflowError("Closing a task needs a note.")
    conn.execute(
        "UPDATE tasks SET status = 'done', completed_by = ?, completed_at = ?, completion_note = ?"
        " WHERE id = ?", (user["id"], audit.now(), note, task_id))
    action = "attorney_decision_recorded" if task["needs_attorney"] else "task_completed"
    audit.record(conn, user["username"], action, task["matter_id"], task_id=task_id, note=note)
    conn.commit()


def _auto_closing(conn, task):
    """Tasks for missing/conflicting dates close when the dates are fixed, not by hand."""
    if task["flag_id"] is None:
        return False
    flag = conn.execute("SELECT kind FROM flags WHERE id = ?", (task["flag_id"],)).fetchone()
    return flag["kind"] in ("missing_date", "date_conflict")


def escalate_task(conn, user, task_id, reason):
    task = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    if task is None or task["status"] != "open":
        raise WorkflowError("No open task with that id.")
    access.require_staff(conn, user, task["matter_id"])
    if not reason.strip():
        raise WorkflowError("Escalating needs a reason.")
    attorney = access.attorney_for(conn, task["matter_id"])
    if attorney is None:
        raise WorkflowError("No attorney is assigned to this matter.")
    conn.execute("UPDATE tasks SET needs_attorney = 1, owner_id = ? WHERE id = ?",
                 (attorney["id"], task_id))
    audit.record(conn, user["username"], "task_escalated_to_attorney", task["matter_id"],
                 task_id=task_id, attorney=attorney["username"], reason=reason)
    conn.commit()


def reassign_task(conn, user, task_id, owner_id):
    task = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    if task is None or task["status"] != "open":
        raise WorkflowError("No open task with that id.")
    if user["role"] != "admin":
        raise access.AccessDenied("Only the office administrator reassigns tasks.")
    owner = conn.execute("SELECT * FROM users WHERE id = ?", (owner_id,)).fetchone()
    if owner is None:
        raise WorkflowError("No such user.")
    conn.execute("INSERT OR IGNORE INTO matter_access (user_id, matter_id) VALUES (?, ?)",
                 (owner_id, task["matter_id"]))
    conn.execute("UPDATE tasks SET owner_id = ? WHERE id = ?", (owner_id, task_id))
    audit.record(conn, user["username"], "task_reassigned", task["matter_id"],
                 task_id=task_id, new_owner=owner["username"])
    conn.commit()


def set_pin(conn, user, matter_id, pinned, reason):
    """Manual queue override (FR-08): needs a reason, always logged."""
    access.require_staff(conn, user, matter_id)
    if not reason.strip():
        raise WorkflowError("A queue override needs a reason.")
    conn.execute("UPDATE matters SET pinned = ?, pin_reason = ? WHERE id = ?",
                 (int(pinned), reason if pinned else None, matter_id))
    audit.record(conn, user["username"], "queue_pinned" if pinned else "queue_unpinned",
                 matter_id, reason=reason)
    conn.commit()


def set_priority(conn, user, matter_id, level, reason):
    access.require_staff(conn, user, matter_id)
    if level not in ("urgent", "normal", "low"):
        raise WorkflowError("Priority must be urgent, normal or low.")
    if not reason.strip():
        raise WorkflowError("Changing priority needs a reason.")
    old = conn.execute("SELECT priority_level FROM matters WHERE id = ?", (matter_id,)).fetchone()
    conn.execute("UPDATE matters SET priority_level = ? WHERE id = ?", (level, matter_id))
    audit.record(conn, user["username"], "priority_changed", matter_id,
                 old=old["priority_level"], new=level, reason=reason)
    conn.commit()


def set_important(conn, user, document_id, important):
    """Star or unstar a document so it sorts to the top of the Documents list."""
    doc = conn.execute("SELECT * FROM documents WHERE id = ?", (document_id,)).fetchone()
    if doc is None:
        raise WorkflowError("No such document.")
    access.require_staff(conn, user, doc["matter_id"])
    conn.execute("UPDATE documents SET important = ? WHERE id = ?", (int(important), document_id))
    audit.record(conn, user["username"],
                 "document_marked_important" if important else "document_unmarked_important",
                 doc["matter_id"], document_id=document_id, filename=doc["filename"])
    conn.commit()


def add_task(conn, user, matter_id, title, owner_id, due_date):
    """Staff add their own follow-up task to a case (owner and due date required)."""
    access.require_staff(conn, user, matter_id)
    title = (title or "").strip()
    if not title:
        raise WorkflowError("A task needs a description.")
    try:
        due = date.fromisoformat(due_date)
    except (TypeError, ValueError):
        raise WorkflowError("Choose a due date.") from None
    if due < date.today():
        raise WorkflowError("The due date cannot be in the past.")
    owner = conn.execute("SELECT * FROM users WHERE id = ?", (owner_id,)).fetchone()
    if owner is None:
        raise WorkflowError("Choose who owns the task.")
    conn.execute("INSERT OR IGNORE INTO matter_access (user_id, matter_id) VALUES (?, ?)",
                 (owner["id"], matter_id))
    cur = conn.execute(
        "INSERT INTO tasks (matter_id, title, owner_id, due_date, needs_attorney, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        (matter_id, title, owner["id"], due.isoformat(), int(owner["role"] == "attorney"), audit.now()))
    audit.record(conn, user["username"], "task_added", matter_id, task_id=cur.lastrowid,
                 title=title, owner=owner["username"], due_date=due.isoformat())
    conn.commit()
    return cur.lastrowid
