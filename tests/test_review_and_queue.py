"""Human review, follow-up tasks and the queue: FR-06 to FR-08, FR-10, NFR-08."""

from datetime import date

import pytest

from casesort import audit, workflow, workqueue
from casesort.access import AccessDenied

from .conftest import candidates, matter_id, open_flags


def confirm_dates(conn, user, number):
    for c in candidates(conn, number):
        if c["field"] in ("next_appointment", "hearing_date", "filing_deadline") and c["status"] == "candidate":
            workflow.confirm(conn, user, c["id"])


def numbers(items):
    return [i["matter"]["matter_number"] for i in items]


def test_nfr08_nothing_is_ranked_before_staff_review(conn, users):
    ranked, needs_date = workqueue.build_queue(conn, users["alex"])
    assert ranked == []
    assert len(needs_date) == 6          # every matter still visible


def test_fr06_queue_is_soonest_first_across_date_types(conn, users):
    confirm_dates(conn, users["pat"], "2026-PI-0185")   # appointment, day +7
    confirm_dates(conn, users["sam"], "2026-PI-0178")   # appointment, day +1
    (deadline,) = candidates(conn, "2026-PI-0152", "filing_deadline")
    workflow.confirm(conn, users["pat"], deadline["id"])  # deadline, day +9
    ranked, _ = workqueue.build_queue(conn, users["alex"])
    assert numbers(ranked) == ["2026-PI-0178", "2026-PI-0185", "2026-PI-0152"]
    assert [i["next_date"] for i in ranked] == sorted(i["next_date"] for i in ranked)


def test_fr07_correction_updates_value_and_requeues(conn, users):
    confirm_dates(conn, users["pat"], "2026-PI-0185")
    confirm_dates(conn, users["sam"], "2026-PI-0178")
    (appt,) = candidates(conn, "2026-PI-0185", "next_appointment")
    workflow.correct(conn, users["pat"], appt["id"], f"{date.today().year + 1}-01-01 08:00", "Old date; wrong year")
    workflow.correct(conn, users["pat"], appt["id"], f"{date.today().isoformat()} 23:59", "Client moved it up to tonight")
    ranked, _ = workqueue.build_queue(conn, users["alex"])
    assert numbers(ranked)[0] == "2026-PI-0185"
    row = conn.execute("SELECT * FROM candidates WHERE id = ?", (appt["id"],)).fetchone()
    assert row["status"] == "corrected" and row["original_value"] != row["value"]


def test_correction_needs_a_reason_and_a_real_date(conn, users):
    (appt,) = candidates(conn, "2026-PI-0185", "next_appointment")
    with pytest.raises(workflow.WorkflowError):
        workflow.correct(conn, users["pat"], appt["id"], "2027-01-01 08:00", "")
    with pytest.raises(workflow.WorkflowError):
        workflow.correct(conn, users["pat"], appt["id"], "next-ish", "typo")


def test_conflict_clears_when_staff_reject_one_value(conn, users):
    first, second = candidates(conn, "2026-PI-0141", "next_appointment")
    workflow.reject(conn, users["pat"], first["id"], "Office meeting was moved to the clinic visit")
    assert not open_flags(conn, "2026-PI-0141", "date_conflict")
    task = conn.execute("SELECT * FROM tasks WHERE matter_id = ? AND title LIKE 'Resolve%'",
                        (matter_id(conn, "2026-PI-0141"),)).fetchone()
    assert task["status"] == "done"


def test_hearing_conflict_goes_to_the_attorney(conn, users):
    task = conn.execute("SELECT * FROM tasks WHERE matter_id = ? AND needs_attorney = 1",
                        (matter_id(conn, "2026-PI-0163"),)).fetchone()
    assert task["owner_id"] == users["jordan"]["id"]
    with pytest.raises(AccessDenied):                # a paralegal cannot close it
        workflow.complete_task(conn, users["sam"], task["id"], "done")
    workflow.complete_task(conn, users["jordan"], task["id"], "Amended notice controls; use the new date.")
    assert audit.history(conn, task["matter_id"])[-1]["action"] == "attorney_decision_recorded"


def test_every_flag_has_a_task_with_owner_and_due_date(conn):
    for f in conn.execute("SELECT * FROM flags"):
        t = conn.execute("SELECT * FROM tasks WHERE flag_id = ?", (f["id"],)).fetchone()
        assert t is not None and t["owner_id"] and date.fromisoformat(t["due_date"]) > date.today()


def test_fr08_override_needs_reason_and_is_logged(conn, users):
    mid = matter_id(conn, "2026-PI-0170")
    with pytest.raises(workflow.WorkflowError):
        workflow.set_pin(conn, users["pat"], mid, True, " ")
    workflow.set_pin(conn, users["pat"], mid, True, "Client is in the lobby")
    entry = audit.history(conn, mid)[-1]
    assert entry["actor"] == "pat" and entry["action"] == "queue_pinned"
    assert entry["detail"]["reason"] == "Client is in the lobby" and entry["ts"]


def test_pinned_matter_goes_first(conn, users):
    confirm_dates(conn, users["pat"], "2026-PI-0185")
    confirm_dates(conn, users["sam"], "2026-PI-0178")
    workflow.set_pin(conn, users["pat"], matter_id(conn, "2026-PI-0185"), True, "Client called")
    ranked, _ = workqueue.build_queue(conn, users["alex"])
    assert numbers(ranked)[0] == "2026-PI-0185"


def test_priority_mode_orders_by_level_then_date(conn, users):
    confirm_dates(conn, users["pat"], "2026-PI-0185")
    confirm_dates(conn, users["sam"], "2026-PI-0178")
    workflow.set_priority(conn, users["pat"], matter_id(conn, "2026-PI-0185"), "urgent", "Surgery scheduled")
    ranked, _ = workqueue.build_queue(conn, users["alex"], mode="priority")
    assert numbers(ranked) == ["2026-PI-0185", "2026-PI-0178"]
    ranked, _ = workqueue.build_queue(conn, users["alex"], mode="soonest")
    assert numbers(ranked) == ["2026-PI-0178", "2026-PI-0185"]


def test_overdue_task_is_detected(conn, users):
    conn.execute("UPDATE tasks SET due_date = '2000-01-03' WHERE id = (SELECT MIN(id) FROM tasks)")
    rows = workqueue.tasks_for(conn, users["alex"], only_mine=False)
    assert any(t["overdue"] for t in rows)


def test_fr10_history_of_a_matter_can_be_rebuilt(conn, users):
    (appt,) = candidates(conn, "2026-PI-0185", "next_appointment")
    workflow.confirm(conn, users["pat"], appt["id"])
    actions = [h["action"] for h in audit.history(conn, matter_id(conn, "2026-PI-0185"))]
    assert actions[0] == "matter_opened"
    assert {"document_registered", "candidate_extracted", "candidate_confirmed"} <= set(actions)
    assert all(h["actor"] and h["ts"] for h in audit.history(conn))


def test_date_tasks_cannot_be_closed_by_hand(conn, users):
    task = conn.execute("SELECT * FROM tasks WHERE matter_id = ? AND title LIKE 'Resolve%'",
                        (matter_id(conn, "2026-PI-0141"),)).fetchone()
    with pytest.raises(workflow.WorkflowError):
        workflow.complete_task(conn, users["pat"], task["id"], "looked at it")


def test_staff_can_add_their_own_task(conn, users):
    from datetime import timedelta
    mid = matter_id(conn, "2026-PI-0141")
    due = (date.today() + timedelta(days=3)).isoformat()
    tid = workflow.add_task(conn, users["pat"], mid, "Request ER records", users["pat"]["id"], due)
    mine = workqueue.tasks_for(conn, users["pat"])
    assert any(t["id"] == tid and t["due_date"] == due for t in mine)
    workflow.complete_task(conn, users["pat"], tid, "Records requested by fax")
    assert audit.history(conn, mid)[-1]["action"] == "task_completed"
    with pytest.raises(workflow.WorkflowError):
        workflow.add_task(conn, users["pat"], mid, "", users["pat"]["id"], due)
    with pytest.raises(workflow.WorkflowError):
        workflow.add_task(conn, users["pat"], mid, "Late", users["pat"]["id"], "2000-01-01")
    with pytest.raises(AccessDenied):
        workflow.add_task(conn, users["jordan"], mid, "x", users["pat"]["id"], due)


def test_audit_log_can_be_filtered(conn, users):
    (appt,) = candidates(conn, "2026-PI-0185", "next_appointment")
    workflow.confirm(conn, users["pat"], appt["id"])
    rows = audit.search(conn, field="next_appointment")
    assert rows and all(r["detail"]["field"] == "next_appointment" for r in rows)
    assert audit.search(conn, field="matter_type") and \
        all(r["detail"]["field"] == "matter_type" for r in audit.search(conn, field="matter_type"))
    confirmed = audit.search(conn, action="candidate_confirmed", actor="pat")
    assert len(confirmed) == 1 and confirmed[0]["detail"]["candidate_id"] == appt["id"]
    assert all(r["matter_id"] == matter_id(conn, "2026-PI-0141")
               for r in audit.search(conn, matter_id=matter_id(conn, "2026-PI-0141")))
    assert audit.search(conn, text="lopez")
    assert "next_appointment" in audit.filter_choices(conn)["fields"]
