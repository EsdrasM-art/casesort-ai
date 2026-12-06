"""Create a fresh demo database: users, matters and synthetic documents.

    python -m casesort.seed            # documents processed, nothing reviewed yet
    python -m casesort.seed --reviewed # also does a few review steps as demo staff,
                                       # so the queue already has confirmed dates
"""

import argparse
import shutil
from pathlib import Path

from werkzeug.security import generate_password_hash

from . import intake, workflow
from .config import load_settings
from .db import connect, init_schema
from .extraction import get_extractor
from .sample_data import DEMO_PASSWORD, MATTERS, USERS, write_documents


def seed(conn, upload_dir, extractor, reviewed=False, today=None):
    init_schema(conn)
    for username, name, role in USERS:
        conn.execute(
            "INSERT INTO users (username, display_name, role, password_hash) VALUES (?, ?, ?, ?)",
            (username, name, role, generate_password_hash(DEMO_PASSWORD)),
        )
    users = {r["username"]: r for r in conn.execute("SELECT * FROM users")}

    for number, client, paralegal in MATTERS:
        mid = intake.find_or_create_matter(conn, number, client, "alex", users[paralegal]["id"])
        conn.execute("INSERT OR IGNORE INTO matter_access VALUES (?, ?)", (users["jordan"]["id"], mid))
    conn.commit()

    docs_dir = Path(upload_dir).parent / "sample_docs"
    for number, path, source, doc_type in write_documents(docs_dir, today):
        mid = conn.execute("SELECT id FROM matters WHERE matter_number = ?", (number,)).fetchone()["id"]
        actor = "pat" if mid in _matters_of(conn, users["pat"]["id"]) else "sam"
        doc_id = intake.register_document(conn, mid, path, source, doc_type, actor, upload_dir)
        workflow.process_document(conn, doc_id, extractor, actor)

    if reviewed:
        _demo_review(conn, users)
    conn.commit()


def _matters_of(conn, user_id):
    return {r[0] for r in conn.execute("SELECT matter_id FROM matter_access WHERE user_id = ?", (user_id,))}


def _demo_review(conn, users):
    """A few review steps so the queue is not empty on first run."""
    def confirm_all(matter_number, who, fields=None):
        rows = conn.execute(
            "SELECT c.id, c.field FROM candidates c JOIN matters m ON m.id = c.matter_id"
            " WHERE m.matter_number = ? AND c.status = 'candidate'", (matter_number,)).fetchall()
        for r in rows:
            if fields is None or r["field"] in fields:
                workflow.confirm(conn, users[who], r["id"])

    confirm_all("2026-PI-0185", "pat")
    confirm_all("2026-PI-0178", "sam")
    confirm_all("2026-PI-0152", "pat", fields={"filing_deadline", "next_appointment"})
    confirm_all("2026-PI-0163", "sam", fields={"filing_deadline"})
    star = conn.execute("SELECT id FROM documents WHERE filename = 'thompson_court_notice.txt'").fetchone()
    workflow.set_important(conn, users["sam"], star["id"], True)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--reviewed", action="store_true", help="run a few demo review steps")
    args = parser.parse_args()

    settings = load_settings()
    db_path = Path(settings.database)
    if db_path.exists():
        db_path.unlink()
    shutil.rmtree(settings.upload_dir, ignore_errors=True)

    conn = connect(str(db_path))
    seed(conn, settings.upload_dir, get_extractor(settings), reviewed=args.reviewed)
    print(f"Demo database created at {db_path} (extractor: {settings.extractor}).")
    print(f"Log in with any of: {', '.join(u for u, _, _ in USERS)}  (password: {DEMO_PASSWORD})")


if __name__ == "__main__":
    main()
