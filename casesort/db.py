"""Case Record + State Store.

One SQLite database holds every matter's documents, candidate facts and dates,
flags, follow-up tasks and the audit log. Status values are fixed lists so an
item is never left unlabeled (NFR-05).
"""

import sqlite3
from pathlib import Path

CANDIDATE_STATUSES = ("candidate", "confirmed", "corrected", "rejected")
DATE_FIELDS = ("next_appointment", "hearing_date", "filing_deadline")
FACT_FIELDS = ("client_name", "person_name", "matter_number", "matter_type")
NAME_FIELDS = ("client_name", "person_name")   # names of individuals on a document
FLAG_KINDS = (
    "missing_date",
    "date_conflict",
    "unreadable_document",
    "matter_mismatch",
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY,
    username      TEXT UNIQUE NOT NULL,
    display_name  TEXT NOT NULL,
    role          TEXT NOT NULL CHECK (role IN ('paralegal', 'admin', 'attorney')),
    password_hash TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS matters (
    id                 INTEGER PRIMARY KEY,
    matter_number      TEXT UNIQUE NOT NULL,
    client_name        TEXT NOT NULL,
    matter_type        TEXT NOT NULL DEFAULT 'Personal injury',
    status             TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'closed')),
    priority_level     TEXT NOT NULL DEFAULT 'normal' CHECK (priority_level IN ('urgent', 'normal', 'low')),
    assigned_paralegal INTEGER REFERENCES users(id),
    pinned             INTEGER NOT NULL DEFAULT 0,
    pin_reason         TEXT,
    created_at         TEXT NOT NULL
);

-- Which users may see which matters (admins see all).
CREATE TABLE IF NOT EXISTS matter_access (
    user_id   INTEGER NOT NULL REFERENCES users(id),
    matter_id INTEGER NOT NULL REFERENCES matters(id),
    PRIMARY KEY (user_id, matter_id)
);

CREATE TABLE IF NOT EXISTS documents (
    id          INTEGER PRIMARY KEY,
    matter_id   INTEGER NOT NULL REFERENCES matters(id),
    filename    TEXT NOT NULL,
    source      TEXT NOT NULL,
    doc_type    TEXT NOT NULL,
    sha256      TEXT NOT NULL,
    received_at TEXT NOT NULL,
    status      TEXT NOT NULL CHECK (status IN ('registered', 'processed', 'unreadable')),
    important   INTEGER NOT NULL DEFAULT 0,      -- staff can star a document
    text        TEXT
);

CREATE TABLE IF NOT EXISTS candidates (
    id             INTEGER PRIMARY KEY,
    matter_id      INTEGER NOT NULL REFERENCES matters(id),
    document_id    INTEGER NOT NULL REFERENCES documents(id),
    field          TEXT NOT NULL,
    value          TEXT NOT NULL,
    original_value TEXT NOT NULL,
    source_snippet TEXT NOT NULL,
    extractor      TEXT NOT NULL,
    status         TEXT NOT NULL DEFAULT 'candidate'
                   CHECK (status IN ('candidate', 'confirmed', 'corrected', 'rejected')),
    created_at     TEXT NOT NULL,
    reviewed_by    INTEGER REFERENCES users(id),
    reviewed_at    TEXT
);

CREATE TABLE IF NOT EXISTS flags (
    id              INTEGER PRIMARY KEY,
    matter_id       INTEGER NOT NULL REFERENCES matters(id),
    kind            TEXT NOT NULL,
    field           TEXT,
    document_id     INTEGER REFERENCES documents(id),   -- set for unreadable / misfiled documents
    detail          TEXT NOT NULL,
    status          TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'resolved')),
    created_at      TEXT NOT NULL,
    resolved_by     INTEGER REFERENCES users(id),
    resolved_at     TEXT,
    resolution_note TEXT
);

-- Follow-up work: every open flag becomes a task with an owner and a due date.
CREATE TABLE IF NOT EXISTS tasks (
    id              INTEGER PRIMARY KEY,
    matter_id       INTEGER NOT NULL REFERENCES matters(id),
    flag_id         INTEGER REFERENCES flags(id),
    title           TEXT NOT NULL,
    owner_id        INTEGER NOT NULL REFERENCES users(id),
    due_date        TEXT NOT NULL,
    needs_attorney  INTEGER NOT NULL DEFAULT 0,
    status          TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'done')),
    created_at      TEXT NOT NULL,
    completed_by    INTEGER REFERENCES users(id),
    completed_at    TEXT,
    completion_note TEXT
);

CREATE TABLE IF NOT EXISTS audit_log (
    id        INTEGER PRIMARY KEY,
    ts        TEXT NOT NULL,
    actor     TEXT NOT NULL,
    action    TEXT NOT NULL,
    matter_id INTEGER,
    detail    TEXT NOT NULL
);
"""


def connect(path: str) -> sqlite3.Connection:
    if path != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, detect_types=0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    conn.commit()
