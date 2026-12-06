"""Finding people and files: names on documents (FR-15), Coming in (FR-16),
Documents list (FR-17), search (FR-18)."""

import io

import pytest

from casesort import finder, workflow, workqueue
from casesort.access import AccessDenied
from casesort.config import Settings
from casesort.db import connect
from casesort.extraction import OfflineExtractor
from casesort.seed import seed
from casesort.web import create_app

from .conftest import candidates, matter_id


def doc_id(conn, filename):
    return conn.execute("SELECT id FROM documents WHERE filename = ?", (filename,)).fetchone()["id"]


# ---------------------------------------------------------------- names on documents

def test_fr15_names_of_individuals_are_read_from_documents(conn):
    names = {c["value"] for c in candidates(conn, "2026-PI-0141", "person_name")}
    assert names == {"Maria Lopez"}                                   # "Patient: Maria Lopez"
    assert {c["value"] for c in candidates(conn, "2026-PI-0152", "person_name")} == \
        {"David Chen", "Aisha Thompson"}                              # "Claim of ..." and the misfiled notice


def test_fr15_names_are_shown_per_document_with_review_status(conn, users):
    did = doc_id(conn, "lopez_clinic_notice.txt")
    (n,) = finder.names_by_document(conn, [did])[did]
    assert n == {"name": "Maria Lopez", "confirmed": False}
    (c,) = [c for c in candidates(conn, "2026-PI-0141", "person_name")]
    workflow.confirm(conn, users["pat"], c["id"])
    assert finder.names_by_document(conn, [did])[did][0]["confirmed"] is True


# ---------------------------------------------------------------- coming in

def test_fr16_coming_in_lists_visits_in_arrival_order_with_files(conn, users):
    for name in ("chen_therapy_reminder.txt", "okafor_intake_form.txt", "martinez_intake_form.txt"):
        for c in conn.execute("SELECT id FROM candidates WHERE document_id = ? AND field = 'next_appointment'",
                              (doc_id(conn, name),)).fetchall():
            workflow.confirm(conn, users["alex"], c["id"])
    visits = [v for _, vs in workqueue.coming_in(conn, users["alex"]) for v in vs]
    assert [v["client_name"] for v in visits] == ["David Chen", "Grace Okafor", "Maria Lopez", "Luis Martinez"]
    assert [v["when"] for v in visits] == sorted(v["when"] for v in visits)
    chen = visits[0]
    assert chen["confirmed"] and chen["documents"][0]["filename"] == "chen_therapy_reminder.txt"
    assert len(chen["documents"]) == 3                                # every file on the case is linked


def test_fr16_unconfirmed_or_conflicting_visit_is_shown_not_hidden(conn, users):
    visits = [v for _, vs in workqueue.coming_in(conn, users["pat"]) for v in vs]
    lopez = next(v for v in visits if v["client_name"] == "Maria Lopez")
    assert not lopez["confirmed"] and lopez["conflict"]
    assert lopez["when"].endswith("T10:00") and lopez["other_times"][0].endswith("T14:30")


def test_fr16_coming_in_respects_matter_access(conn, users):
    names = {v["client_name"] for _, vs in workqueue.coming_in(conn, users["sam"]) for v in vs}
    assert names == {"Grace Okafor"}                                  # Sam only sees 0163 and 0178


# ---------------------------------------------------------------- documents list

def test_fr17_documents_sorted_most_urgent_first(conn, users):
    docs = finder.list_documents(conn, users["alex"], "urgent")
    dated = [d["key_date"]["value"] for d in docs if d["key_date"]]
    assert dated == sorted(dated)
    assert docs[0]["filename"] == "chen_therapy_reminder.txt"         # tomorrow 8:30 AM
    assert docs[-1]["key_date"] is None                               # no upcoming date goes last


def test_fr17_important_document_goes_to_the_top(conn, users):
    did = doc_id(conn, "kim_medical_record.txt")
    workflow.set_important(conn, users["pat"], did, True)
    assert finder.list_documents(conn, users["alex"], "urgent")[0]["id"] == did
    with pytest.raises(AccessDenied):
        workflow.set_important(conn, users["sam"], did, False)        # not Sam's case


def test_fr17_needs_attention_puts_problem_files_first(conn, users):
    docs = finder.list_documents(conn, users["alex"], "attention")
    assert {docs[0]["filename"], docs[1]["filename"]} == {"okafor_scanned_folder.pdf", "court_notice_misfiled.txt"}


def test_fr17_case_priority_and_type_filter(conn, users):
    workflow.set_priority(conn, users["pat"], matter_id(conn, "2026-PI-0170"), "urgent", "Surgery next week")
    docs = finder.list_documents(conn, users["alex"], "case_priority")
    assert docs[0]["matter_number"] == "2026-PI-0170"
    court = finder.list_documents(conn, users["alex"], "urgent", doc_type="court_notice")
    assert court and all(d["doc_type"] == "court_notice" for d in court)


# ---------------------------------------------------------------- search

def test_fr18_search_by_name_case_and_file(conn, users):
    r = finder.search(conn, users["alex"], "lopez")
    assert [m["matter_number"] for m in r["cases"]] == ["2026-PI-0141"]
    assert {d["filename"] for d in r["documents"]} == {"lopez_intake_form.txt", "lopez_clinic_notice.txt"}
    assert finder.search(conn, users["alex"], "2026-PI-0185")["cases"][0]["client_name"] == "Luis Martinez"
    assert finder.search(conn, users["alex"], "insurer_letter")["documents"][0]["filename"] == "chen_insurer_letter.pdf"


def test_fr18_search_finds_words_inside_documents(conn, users):
    r = finder.search(conn, users["alex"], "courtroom 2a")
    assert [d["filename"] for d in r["documents"]] == ["thompson_amended_notice.txt"]


def test_fr18_search_only_returns_cases_the_user_can_see(conn, users):
    r = finder.search(conn, users["sam"], "lopez")
    assert r == {"cases": [], "documents": []}
    # Pat cannot see Aisha Thompson's case, but finds the notice misfiled under Chen's case.
    r = finder.search(conn, users["pat"], "thompson")
    assert r["cases"] == []
    assert [(d["filename"], d["matter_number"], d["misfiled"]) for d in r["documents"]] == \
        [("court_notice_misfiled.txt", "2026-PI-0152", True)]


def test_search_needs_two_letters(conn, users):
    assert finder.search(conn, users["alex"], "a") == {"cases": [], "documents": []}


# ---------------------------------------------------------------- web


@pytest.fixture
def client(tmp_path):
    settings = Settings(database=":memory:", upload_dir=str(tmp_path / "up"), extractor="offline",
                        anthropic_api_key="", anthropic_model="", secret_key="test")
    c = connect(":memory:")
    seed(c, settings.upload_dir, OfflineExtractor(), reviewed=True)
    app = create_app(settings, c)
    app.config["TESTING"] = True
    return app.test_client()


def login(client, user):
    client.post("/login", data={"username": user, "password": "demo"})


def test_home_page_is_coming_in(client):
    login(client, "alex")
    page = client.get("/").get_data(as_text=True)
    assert "Coming in" in page and "David Chen" in page and "chen_therapy_reminder.txt" in page


def test_original_file_opens_only_for_allowed_users(client):
    login(client, "pat")
    r = client.get("/documents/3/file")                                 # Chen's insurer letter (PDF)
    assert r.status_code == 200 and r.data[:4] == b"%PDF"
    client.get("/logout")
    login(client, "sam")
    assert client.get("/documents/3/file").status_code == 403


def test_opening_a_file_is_logged(client):
    login(client, "pat")
    client.get("/documents/1/file")
    client.get("/logout")
    login(client, "alex")
    assert "original file opened" in client.get("/audit").get_data(as_text=True)


def test_search_box_works_from_the_browser(client):
    login(client, "pat")
    page = client.get("/search?q=Maria").get_data(as_text=True)
    assert "2026-PI-0141" in page and "lopez_clinic_notice.txt" in page


def test_star_from_the_browser(client):
    login(client, "pat")
    assert "★ Important" not in client.get("/documents/8").get_data(as_text=True)
    client.post("/documents/8/important", data={"important": "1"})       # Robert Kim's record
    assert "★ Important" in client.get("/documents/8").get_data(as_text=True)


def test_audit_filter_page(client):
    login(client, "alex")
    page = client.get("/audit?field=next_appointment").get_data(as_text=True)
    assert "next appointment" in page.lower() and "Filter" in page


def test_add_task_from_the_browser(client):
    from datetime import date, timedelta
    login(client, "pat")
    due = (date.today() + timedelta(days=2)).isoformat()
    r = client.post("/matters/1/tasks", data={"title": "Call clinic to confirm time", "owner_id": "1",
                                              "due_date": due}, follow_redirects=True)
    assert "Task added." in r.get_data(as_text=True)
    assert "Call clinic to confirm time" in client.get("/tasks").get_data(as_text=True)
