"""Finding things: search and the Documents list.

These are read-only queries over the Case Record + State Store. They only
return matters the user is allowed to see (NFR-04).

Names and dates shown here come from the extractor. If staff have not
confirmed them yet, they are shown with a "not confirmed" label. They help
people find a file. They never change the work queue, which uses confirmed
dates only.
"""

from collections import defaultdict
from datetime import date, datetime

from . import access
from .db import DATE_FIELDS, NAME_FIELDS
from .monitor import label
from .workqueue import PRIORITY_ORDER

LIVE = ("candidate", "confirmed", "corrected")
DOC_ORDERS = {
    "urgent": "Most urgent first",
    "attention": "Needs attention first",
    "case_priority": "By case priority",
    "newest": "Newest first",
}


def _start_of(today):
    return datetime.combine(today or date.today(), datetime.min.time()).isoformat()


def names_by_document(conn, doc_ids):
    """{document_id: [{"name", "confirmed"}]} for the individuals named on each document."""
    out = defaultdict(list)
    if not doc_ids:
        return out
    marks = ",".join("?" * len(doc_ids))
    rows = conn.execute(
        f"SELECT document_id, value, status FROM candidates WHERE document_id IN ({marks})"
        f" AND field IN ({','.join('?' * len(NAME_FIELDS))}) AND status IN ('candidate', 'confirmed', 'corrected')"
        " ORDER BY id", (*doc_ids, *NAME_FIELDS)).fetchall()
    for r in rows:
        names = out[r["document_id"]]
        confirmed = r["status"] != "candidate"
        existing = next((n for n in names if n["name"].lower() == r["value"].lower()), None)
        if existing:
            existing["confirmed"] = existing["confirmed"] or confirmed
        else:
            names.append({"name": r["value"], "confirmed": confirmed})
    return out


def key_dates(conn, doc_ids, today=None):
    """{document_id: {"value", "field", "label", "confirmed"}}: the soonest upcoming
    date found on each document (appointment, hearing or deadline)."""
    out = {}
    if not doc_ids:
        return out
    marks = ",".join("?" * len(doc_ids))
    rows = conn.execute(
        f"SELECT document_id, field, value, status FROM candidates WHERE document_id IN ({marks})"
        f" AND field IN (?, ?, ?) AND status IN ('candidate', 'confirmed', 'corrected') AND value >= ?"
        " ORDER BY value", (*doc_ids, *DATE_FIELDS, _start_of(today))).fetchall()
    for r in rows:
        if r["document_id"] not in out:
            out[r["document_id"]] = {"value": r["value"], "field": r["field"], "label": label(r["field"]),
                                     "confirmed": r["status"] != "candidate"}
    return out


def document_rows(conn, user, matter_id=None, today=None):
    """Every document the user can see (or one matter's), with names, key date and
    what needs attention."""
    ids = access.visible_matter_ids(conn, user)
    sql = ("SELECT d.id, d.matter_id, d.filename, d.source, d.doc_type, d.received_at, d.status,"
           " d.important, m.matter_number, m.client_name, m.priority_level, m.pinned"
           " FROM documents d JOIN matters m ON m.id = d.matter_id")
    args = ()
    if matter_id is not None:
        sql += " WHERE d.matter_id = ?"
        args = (matter_id,)
    docs = [dict(r) for r in conn.execute(sql + " ORDER BY d.id", args) if r["matter_id"] in ids]
    doc_ids = [d["id"] for d in docs]

    names = names_by_document(conn, doc_ids)
    dates = key_dates(conn, doc_ids, today)
    misfiled = {r["document_id"] for r in conn.execute(
        "SELECT document_id FROM flags WHERE kind = 'matter_mismatch' AND status = 'open'"
        " AND document_id IS NOT NULL")}
    pending = defaultdict(int)
    for r in conn.execute("SELECT document_id, COUNT(*) AS n FROM candidates WHERE status = 'candidate'"
                          " GROUP BY document_id"):
        pending[r["document_id"]] = r["n"]

    for d in docs:
        d["names"] = names.get(d["id"], [])
        d["key_date"] = dates.get(d["id"])
        d["misfiled"] = d["id"] in misfiled
        d["pending"] = pending[d["id"]]
        d["attention"] = [reason for reason, on in (
            ("Unreadable", d["status"] == "unreadable"),
            ("Possible misfile", d["misfiled"]),
            (f"{d['pending']} to review", d["pending"] > 0),
        ) if on]
    return docs


def list_documents(conn, user, order="urgent", doc_type=None, today=None):
    """The Documents screen: every visible document, in the chosen order.

    urgent        starred documents, then soonest date on the document,
                  then documents with no upcoming date (newest first)
    attention     unreadable or possibly misfiled first, then waiting for review
    case_priority pinned cases, then urgent > normal > low cases
    newest        most recently received first
    """
    if order not in DOC_ORDERS:
        order = "urgent"
    docs = document_rows(conn, user, today=today)
    if doc_type:
        docs = [d for d in docs if d["doc_type"] == doc_type]

    docs.sort(key=lambda d: (d["received_at"], d["id"]), reverse=True)   # newest first
    if order == "newest":
        return docs

    def urgency(d):
        k = d["key_date"]
        return (0 if d["important"] else 1, 0 if k else 1, k["value"] if k else "")

    docs.sort(key=urgency)
    if order == "attention":
        # Problems with the file itself first, then items waiting for review.
        docs.sort(key=lambda d: 0 if (d["status"] == "unreadable" or d["misfiled"]) else 1 if d["pending"] else 2)
    elif order == "case_priority":
        docs.sort(key=lambda d: (-d["pinned"], PRIORITY_ORDER[d["priority_level"]]))
    return docs


def search(conn, user, query, today=None):
    """Find cases and documents by person name, matter number, file name or
    words in the document. Returns {"cases": [...], "documents": [...]}."""
    q = (query or "").strip().lower()
    if len(q) < 2:
        return {"cases": [], "documents": []}
    ids = access.visible_matter_ids(conn, user)

    cases = [dict(m) for m in conn.execute("SELECT * FROM matters ORDER BY matter_number")
             if m["id"] in ids and (q in m["matter_number"].lower() or q in m["client_name"].lower())]

    texts = {r["id"]: r["text"] or "" for r in conn.execute("SELECT id, text FROM documents")}
    found = []
    for d in document_rows(conn, user, today=today):
        why = []
        hits = [n["name"] for n in d["names"] if q in n["name"].lower()]
        if hits:
            why.append("Name on document: " + ", ".join(hits))
        if q in d["filename"].lower():
            why.append("File name")
        if q in d["client_name"].lower() or q in d["matter_number"].lower():
            why.append("Case: " + d["matter_number"])
        line = next((ln.strip() for ln in texts.get(d["id"], "").splitlines() if q in ln.lower()), None)
        if line and not hits:
            why.append(f"Text: “{line[:120]}”")
        if why:
            d["why"] = why
            found.append(d)
    # Documents that name the person come first, then the rest.
    found.sort(key=lambda d: 0 if any(w.startswith("Name") for w in d["why"]) else 1)
    return {"cases": cases, "documents": found}
