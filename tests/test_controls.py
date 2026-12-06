"""Controls: access (NFR-04), no outside contact (FR-11), no legal advice (FR-12),
AI fallback (NFR-07, reliability) and the web workbench."""

import re
import urllib.error
from pathlib import Path

import pytest

from casesort import workflow
from casesort.access import AccessDenied
from casesort.config import Settings
from casesort.db import connect
from casesort.extraction import ClaudeExtractor, OfflineExtractor
from casesort.extraction.claude import parse_reply
from casesort.guardrails import ALLOWED_OUTBOUND_HOSTS, find_prohibited
from casesort.seed import seed
from casesort.web import create_app

from .conftest import candidates, matter_id

PACKAGE = Path(__file__).resolve().parents[1] / "casesort"


def test_nfr04_paralegal_cannot_see_or_change_other_matters(conn, users):
    mid = matter_id(conn, "2026-PI-0141")            # Pat's matter
    (c,) = candidates(conn, "2026-PI-0141", "client_name")
    with pytest.raises(AccessDenied):
        workflow.confirm(conn, users["sam"], c["id"])
    with pytest.raises(AccessDenied):
        workflow.set_pin(conn, users["sam"], mid, True, "test")


def test_attorney_is_read_only_for_staff_actions(conn, users):
    (c,) = candidates(conn, "2026-PI-0141", "client_name")
    with pytest.raises(AccessDenied):
        workflow.confirm(conn, users["jordan"], c["id"])


def test_fr11_code_has_no_way_to_contact_anyone():
    source = "\n".join(p.read_text() for p in PACKAGE.rglob("*.py"))
    for banned in ("smtplib", "twilio", "sendgrid", "requests.post", "mailto:"):
        assert banned not in source
    hosts = set(re.findall(r"https?://([a-z0-9.-]+)", source))
    assert hosts <= set(ALLOWED_OUTBOUND_HOSTS)


def test_fr12_prohibited_language_is_detected():
    assert find_prohibited("We recommend you settle for $40,000")
    assert find_prohibited("This is a strong case")
    assert not find_prohibited("Filing / response deadline: Dec 15, 2026")


def test_fr12_ai_output_with_advice_is_dropped():
    from casesort.extraction import Candidate, check_candidates
    text = "Matter Type: Auto accident - strong case\n"
    c = Candidate("matter_type", "Auto accident - strong case", "Matter Type: Auto accident - strong case")
    accepted, dropped = check_candidates([c], text)
    assert not accepted and dropped[0][1] == "prohibited language"


class _BrokenClaude(ClaudeExtractor):
    def _call(self, text):
        raise urllib.error.URLError("network down")


class _FakeClaude(ClaudeExtractor):
    def __init__(self, reply):
        super().__init__("test-key", "test-model", fallback=OfflineExtractor())
        self.reply = reply

    def _call(self, text):
        return self.reply


def test_ai_failure_falls_back_to_offline_rules_and_is_logged(tmp_path):
    conn = connect(":memory:")
    seed(conn, str(tmp_path / "up"), _BrokenClaude("k", "m", fallback=OfflineExtractor()))
    actions = [r["action"] for r in conn.execute("SELECT action FROM audit_log")]
    assert "ai_call_failed_used_offline_rules" in actions
    assert conn.execute("SELECT COUNT(*) FROM candidates").fetchone()[0] > 0


def test_ai_answer_is_checked_before_it_is_stored():
    text = "Client Name: Ana Ruiz\nThe hearing is set for May 4, 2027 at 10:00 AM.\n"
    reply = ('Here you go: [{"field": "hearing_date", "value": "2027-05-04 10:00",'
             ' "source_quote": "The hearing is set for May 4, 2027 at 10:00 AM."},'
             ' {"field": "filing_deadline", "value": "2027-05-01 09:00",'
             ' "source_quote": "Answer due May 1, 2027."}]')
    from casesort.extraction import check_candidates
    accepted, dropped = check_candidates(_FakeClaude(reply).extract(text), text)
    assert [c.field for c in accepted] == ["hearing_date"]
    assert dropped[0][1] == "source snippet not found in document"


def test_bad_json_from_ai_raises_so_fallback_runs():
    with pytest.raises(ValueError):
        parse_reply("I could not find any dates.")


# ------------------------------------------------------------------ web


@pytest.fixture
def client(tmp_path):
    settings = Settings(database=":memory:", upload_dir=str(tmp_path / "up"), extractor="offline",
                        anthropic_api_key="", anthropic_model="", secret_key="test")
    conn = connect(":memory:")
    seed(conn, settings.upload_dir, OfflineExtractor(), reviewed=True)
    app = create_app(settings, conn)
    app.config["TESTING"] = True
    return app.test_client()


def login(client, user):
    return client.post("/login", data={"username": user, "password": "demo"})


def test_pages_require_login(client):
    assert client.get("/").status_code == 302


def test_every_page_renders_without_advice_language(client):
    login(client, "alex")
    pages = ["/", "/queue", "/queue?mode=priority", "/queue?mode=overdue", "/tasks?scope=all", "/attorney",
             "/intake", "/audit", "/search?q=chen", "/search?q=hearing"]
    pages += [f"/documents?order={o}" for o in ("urgent", "attention", "case_priority", "newest")]
    pages += [f"/matters/{i}" for i in range(1, 7)] + [f"/documents/{i}" for i in range(1, 12)]
    for page in pages:
        r = client.get(page)
        assert r.status_code == 200, page
        assert not find_prohibited(r.get_data(as_text=True)), page


def test_web_upload_runs_pipeline(client, tmp_path):
    login(client, "pat")
    data = {"matter_id": "new", "new_number": "2026-PI-0199", "new_client": "Test Client",
            "source": "email", "doc_type": "appointment_notice",
            "file": (__import__("io").BytesIO(b"Matter No.: 2026-PI-0199\nYour appointment is confirmed for "
                                               b"February 2, 2027 at 9:00 AM.\n"), "notice.txt")}
    r = client.post("/intake", data=data, content_type="multipart/form-data", follow_redirects=True)
    page = r.get_data(as_text=True)
    assert "2026-PI-0199" in page and "candidate item(s) need review" in page


def test_sam_is_blocked_from_pats_matter_in_the_browser(client):
    login(client, "sam")
    assert client.get("/matters/1").status_code == 403


def test_audit_log_is_admin_only(client):
    login(client, "pat")
    assert client.get("/audit").status_code == 403
