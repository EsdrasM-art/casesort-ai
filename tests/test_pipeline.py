"""Intake, extraction and flagging: FR-01 to FR-05, FR-09, NFR-02, NFR-10."""

from casesort import intake, workflow
from casesort.extraction import Candidate, OfflineExtractor, check_candidates
from casesort.sample_data import write_documents

from .conftest import candidates, matter_id, open_flags


def test_fr01_documents_register_under_one_matter_with_metadata(conn):
    docs = conn.execute("SELECT * FROM documents WHERE matter_id = ?",
                        (matter_id(conn, "2026-PI-0141"),)).fetchall()
    assert {d["filename"] for d in docs} == {"lopez_intake_form.txt", "lopez_clinic_notice.txt"}
    for d in docs:
        assert d["source"] and d["doc_type"] and d["received_at"] and len(d["sha256"]) == 64


def test_fr02_extracted_facts_start_as_candidates(conn):
    facts = candidates(conn, "2026-PI-0141", "client_name")
    assert facts and all(f["status"] == "candidate" for f in facts)
    assert facts[0]["value"] == "Maria Lopez"


def test_fr03_dates_match_source_and_link_back(conn):
    (deadline,) = candidates(conn, "2026-PI-0152", "filing_deadline")   # from the PDF
    doc = conn.execute("SELECT * FROM documents WHERE id = ?", (deadline["document_id"],)).fetchone()
    assert doc["filename"] == "chen_insurer_letter.pdf"
    assert deadline["source_snippet"] in doc["text"]
    assert deadline["value"].endswith("T17:00")


def test_fr04_matter_with_no_date_is_flagged_not_hidden(conn):
    assert len(open_flags(conn, "2026-PI-0170", "missing_date")) == 1


def test_fr05_conflicting_dates_are_flagged_with_both_values(conn):
    (flag,) = open_flags(conn, "2026-PI-0141", "date_conflict")
    assert "lopez_intake_form.txt" in flag["detail"] and "lopez_clinic_notice.txt" in flag["detail"]
    assert all(c["status"] == "candidate" for c in candidates(conn, "2026-PI-0141", "next_appointment"))


def test_misfiled_document_is_flagged(conn):
    (flag,) = open_flags(conn, "2026-PI-0152", "matter_mismatch")
    assert "2026-PI-0163" in flag["detail"]


def test_nfr10_unreadable_document_is_kept_and_flagged(conn):
    doc = conn.execute("SELECT * FROM documents WHERE filename = 'okafor_scanned_folder.pdf'").fetchone()
    assert doc["status"] == "unreadable"
    assert len(open_flags(conn, "2026-PI-0178", "unreadable_document")) == 1


def test_fr09_all_documents_for_a_matter_come_back_together(conn):
    mid = matter_id(conn, "2026-PI-0163")
    names = [r["filename"] for r in conn.execute("SELECT filename FROM documents WHERE matter_id = ?", (mid,))]
    assert sorted(names) == ["thompson_amended_notice.txt", "thompson_court_notice.txt"]


def test_nfr02_every_candidate_has_a_source_found_in_its_document(conn):
    for c in conn.execute("SELECT c.source_snippet, d.text FROM candidates c JOIN documents d ON d.id = c.document_id"):
        assert c["source_snippet"] and c["source_snippet"] in c["text"]


def test_made_up_quote_is_dropped_by_grounding_check():
    text = "Client Name: Ana Ruiz\nYour appointment is confirmed for March 3, 2027 at 9:00 AM.\n"
    good = Candidate("next_appointment", "2027-03-03 09:00", "Your appointment is confirmed for March 3, 2027 at 9:00 AM.")
    invented = Candidate("hearing_date", "2027-04-01 09:00", "A hearing is set for April 1, 2027.")
    accepted, dropped = check_candidates([good, invented], text)
    assert accepted == [good]
    assert dropped[0][1] == "source snippet not found in document"


def test_past_visit_date_is_not_treated_as_an_appointment():
    found = OfflineExtractor().extract("Date of visit: November 2, 2026 at 11:00 AM\nPlan: rest.")
    assert not [c for c in found if c.field == "next_appointment"]


def test_registering_same_matter_twice_reuses_it(conn, tmp_path):
    first = intake.find_or_create_matter(conn, "2026-PI-0141", "Maria Lopez", "pat")
    assert first == matter_id(conn, "2026-PI-0141")


def test_new_document_runs_the_whole_pipeline(conn, users, tmp_path):
    path = tmp_path / "kim_pt_notice.txt"
    path.write_text("Matter No.: 2026-PI-0170\nYour appointment is confirmed for January 20, 2027 at 8:15 AM.\n")
    mid = matter_id(conn, "2026-PI-0170")
    doc_id = intake.register_document(conn, mid, path, "portal_upload", "appointment_notice", "pat", str(tmp_path / "up"))
    ids = workflow.process_document(conn, doc_id, OfflineExtractor(), "pat")
    assert len(ids) == 2                                     # matter number + appointment
    assert not open_flags(conn, "2026-PI-0170", "missing_date")  # a date now exists


def test_sample_documents_are_written(tmp_path):
    written = write_documents(tmp_path)
    assert all(p.exists() for _, p, _, _ in written)
