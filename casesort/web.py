"""Human Workbench: the Flask web app staff and attorneys use.

    flask --app casesort.web run      (after: python -m casesort.seed)
"""

import tempfile
from datetime import date, datetime
from functools import wraps
from pathlib import Path

from flask import (Flask, abort, flash, g, redirect, render_template, request,
                   send_file, session, url_for)
from werkzeug.security import check_password_hash
from werkzeug.utils import secure_filename

from . import access, audit, finder, intake, workflow, workqueue
from .config import load_settings
from .db import connect, init_schema
from .extraction import get_extractor
from .intake import DOC_TYPES, SOURCES
from .monitor import is_overdue, label

ALLOWED_UPLOADS = {".txt", ".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff"}


def create_app(settings=None, conn=None):
    settings = settings or load_settings()
    app = Flask(__name__)
    app.config.update(SECRET_KEY=settings.secret_key, MAX_CONTENT_LENGTH=10 * 1024 * 1024)
    app.extensions["casesort"] = {
        "settings": settings,
        "conn": conn or connect(settings.database),
        "extractor": get_extractor(settings),
    }
    init_schema(app.extensions["casesort"]["conn"])

    def db():
        return app.extensions["casesort"]["conn"]

    @app.before_request
    def load_user():
        g.user = None
        if "user_id" in session:
            g.user = db().execute("SELECT * FROM users WHERE id = ?", (session["user_id"],)).fetchone()

    @app.context_processor
    def helpers():
        return {"label": label, "fmt": _fmt, "fmt_day": _fmt_day, "fmt_time": _fmt_time,
                "today": date.today(), "day_label": workqueue.day_label}

    @app.errorhandler(access.AccessDenied)
    def denied(exc):
        return render_template("error.html", message=str(exc)), 403

    def login_required(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if g.user is None:
                return redirect(url_for("login", next=request.path))
            return view(*args, **kwargs)
        return wrapped

    def act(fn, *args, success):
        """Run a workflow action and turn its errors into a message for the user."""
        try:
            fn(db(), g.user, *args)
            flash(success, "ok")
        except workflow.WorkflowError as exc:
            flash(str(exc), "error")

    # ------------------------------------------------------------ login

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            user = db().execute("SELECT * FROM users WHERE username = ?",
                                (request.form.get("username", "").strip().lower(),)).fetchone()
            if user and check_password_hash(user["password_hash"], request.form.get("password", "")):
                session.clear()
                session["user_id"] = user["id"]
                audit.record(db(), user["username"], "login")
                db().commit()
                return redirect(request.args.get("next") or url_for("coming_in"))
            flash("Wrong username or password.", "error")
        users = db().execute("SELECT username, display_name FROM users ORDER BY id").fetchall()
        return render_template("login.html", users=users)

    @app.route("/logout")
    def logout():
        session.clear()
        return redirect(url_for("login"))

    # ------------------------------------------------------------ home, queue, tasks

    @app.route("/")
    @login_required
    def coming_in():
        days = workqueue.coming_in(db(), g.user)
        ranked, needs_date = workqueue.build_queue(db(), g.user)
        return render_template("coming_in.html", days=days, needs_date=len(needs_date))

    @app.route("/queue")
    @login_required
    def queue():
        mode = request.args.get("mode", "soonest")
        ranked, needs_date = workqueue.build_queue(db(), g.user, mode)
        return render_template("queue.html", ranked=ranked, needs_date=needs_date,
                               mode=mode, modes=workqueue.MODES)

    @app.route("/tasks")
    @login_required
    def tasks():
        scope = request.args.get("scope", "mine")
        rows = workqueue.tasks_for(db(), g.user, only_mine=(scope == "mine"))
        return render_template("tasks.html", tasks=rows, scope=scope, users=_users(db()))

    # ------------------------------------------------------------ matter view

    @app.route("/matters/<int:matter_id>")
    @login_required
    def matter(matter_id):
        conn = db()
        access.require_view(conn, g.user, matter_id)
        m = conn.execute("SELECT m.*, u.display_name AS paralegal FROM matters m"
                         " LEFT JOIN users u ON u.id = m.assigned_paralegal WHERE m.id = ?",
                         (matter_id,)).fetchone()
        if m is None:
            abort(404)
        candidates = conn.execute(
            "SELECT c.*, d.filename, u.display_name AS reviewer FROM candidates c"
            " JOIN documents d ON d.id = c.document_id LEFT JOIN users u ON u.id = c.reviewed_by"
            " WHERE c.matter_id = ? ORDER BY c.field, c.id", (matter_id,)).fetchall()
        tasks = [dict(t, overdue=is_overdue(t)) for t in conn.execute(
            "SELECT t.*, u.display_name AS owner_name, f.kind AS flag_kind FROM tasks t"
            " JOIN users u ON u.id = t.owner_id LEFT JOIN flags f ON f.id = t.flag_id"
            " WHERE t.matter_id = ? ORDER BY t.status DESC, t.due_date", (matter_id,))]
        return render_template(
            "matter.html", m=m, candidates=candidates, tasks=tasks,
            documents=finder.document_rows(conn, g.user, matter_id=matter_id),
            flags=conn.execute("SELECT * FROM flags WHERE matter_id = ? ORDER BY status DESC, id",
                               (matter_id,)).fetchall(),
            history=audit.history(conn, matter_id),
            next_date=workqueue.next_confirmed_date(conn, matter_id),
            staff=g.user["role"] in ("paralegal", "admin"),
            users=_users(conn),
        )

    # ------------------------------------------------------------ documents + search

    @app.route("/documents")
    @login_required
    def documents_list():
        order = request.args.get("order", "urgent")
        doc_type = request.args.get("type") or None
        docs = finder.list_documents(db(), g.user, order, doc_type)
        return render_template("documents.html", docs=docs, order=order, orders=finder.DOC_ORDERS,
                               doc_type=doc_type, doc_types=DOC_TYPES,
                               staff=g.user["role"] in ("paralegal", "admin"))

    @app.route("/search")
    @login_required
    def search():
        q = request.args.get("q", "")
        return render_template("search.html", q=q, results=finder.search(db(), g.user, q))

    @app.route("/documents/<int:doc_id>")
    @login_required
    def document(doc_id):
        conn = db()
        doc = conn.execute("SELECT d.*, m.matter_number, m.client_name FROM documents d"
                           " JOIN matters m ON m.id = d.matter_id WHERE d.id = ?", (doc_id,)).fetchone()
        if doc is None:
            abort(404)
        access.require_view(conn, g.user, doc["matter_id"])
        found = conn.execute("SELECT * FROM candidates WHERE document_id = ? ORDER BY field, id",
                             (doc_id,)).fetchall()
        return render_template("document.html", doc=doc, found=found,
                               names=finder.names_by_document(conn, [doc_id]).get(doc_id, []),
                               highlight=request.args.get("q", ""),
                               staff=g.user["role"] in ("paralegal", "admin"))

    @app.route("/documents/<int:doc_id>/file")
    @login_required
    def document_file(doc_id):
        """Open the original file (PDF, image or text) exactly as it was received."""
        conn = db()
        doc = conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
        if doc is None:
            abort(404)
        access.require_view(conn, g.user, doc["matter_id"])
        folder = Path(app.extensions["casesort"]["settings"].upload_dir).resolve()
        path = (folder / f"{doc['sha256'][:12]}_{doc['filename']}").resolve()
        if folder not in path.parents or not path.exists():
            abort(404)
        audit.record(conn, g.user["username"], "original_file_opened", doc["matter_id"],
                     document_id=doc_id, filename=doc["filename"])
        conn.commit()
        return send_file(path, download_name=doc["filename"])

    @app.post("/documents/<int:doc_id>/important")
    @login_required
    def document_important(doc_id):
        important = request.form.get("important") == "1"
        act(workflow.set_important, doc_id, important,
            success="Marked as important." if important else "No longer marked important.")
        return redirect(request.referrer or url_for("documents_list"))

    # ------------------------------------------------------------ staff actions

    @app.post("/candidates/<int:cid>/confirm")
    @login_required
    def confirm(cid):
        act(workflow.confirm, cid, success="Confirmed.")
        return redirect(request.referrer or url_for("queue"))

    @app.post("/candidates/<int:cid>/correct")
    @login_required
    def correct(cid):
        act(workflow.correct, cid, request.form.get("value", ""), request.form.get("reason", ""),
            success="Correction saved. The queue has been updated.")
        return redirect(request.referrer or url_for("queue"))

    @app.post("/candidates/<int:cid>/reject")
    @login_required
    def reject(cid):
        act(workflow.reject, cid, request.form.get("reason", ""), success="Rejected.")
        return redirect(request.referrer or url_for("queue"))

    @app.post("/flags/<int:fid>/resolve")
    @login_required
    def resolve_flag(fid):
        act(workflow.resolve_flag, fid, request.form.get("note", ""), success="Flag resolved.")
        return redirect(request.referrer or url_for("queue"))

    @app.post("/tasks/<int:tid>/complete")
    @login_required
    def complete_task(tid):
        act(workflow.complete_task, tid, request.form.get("note", ""), success="Task closed.")
        return redirect(request.referrer or url_for("tasks"))

    @app.post("/tasks/<int:tid>/escalate")
    @login_required
    def escalate_task(tid):
        act(workflow.escalate_task, tid, request.form.get("reason", ""),
            success="Sent to the attorney for review.")
        return redirect(request.referrer or url_for("tasks"))

    @app.post("/tasks/<int:tid>/reassign")
    @login_required
    def reassign_task(tid):
        act(workflow.reassign_task, tid, int(request.form.get("owner_id", 0)), success="Task reassigned.")
        return redirect(request.referrer or url_for("tasks"))

    @app.post("/matters/<int:matter_id>/pin")
    @login_required
    def pin(matter_id):
        pinned = request.form.get("pinned") == "1"
        act(workflow.set_pin, matter_id, pinned, request.form.get("reason", ""),
            success="Queue position updated.")
        return redirect(request.referrer or url_for("queue"))

    @app.post("/matters/<int:matter_id>/tasks")
    @login_required
    def add_task(matter_id):
        act(workflow.add_task, matter_id, request.form.get("title", ""),
            int(request.form.get("owner_id") or 0), request.form.get("due_date", ""), success="Task added.")
        return redirect(url_for("matter", matter_id=matter_id))

    @app.post("/matters/<int:matter_id>/priority")
    @login_required
    def priority(matter_id):
        act(workflow.set_priority, matter_id, request.form.get("level", ""),
            request.form.get("reason", ""), success="Priority updated.")
        return redirect(request.referrer or url_for("queue"))

    # ------------------------------------------------------------ intake

    @app.route("/intake", methods=["GET", "POST"])
    @login_required
    def intake_page():
        conn = db()
        if g.user["role"] == "attorney":
            raise access.AccessDenied("Only staff register documents.")
        visible = access.visible_matter_ids(conn, g.user)
        matters = [m for m in conn.execute("SELECT * FROM matters ORDER BY matter_number") if m["id"] in visible]

        if request.method == "POST":
            upload = request.files.get("file")
            name = secure_filename(upload.filename) if upload else ""
            if not name or Path(name).suffix.lower() not in ALLOWED_UPLOADS:
                flash("Choose a .txt, .pdf or image file.", "error")
                return redirect(url_for("intake_page"))

            matter_id = request.form.get("matter_id", "")
            if matter_id == "new":
                number = request.form.get("new_number", "").strip().upper()
                client = request.form.get("new_client", "").strip()
                if not number or not client:
                    flash("A new matter needs a matter number and a client name.", "error")
                    return redirect(url_for("intake_page"))
                paralegal = g.user["id"] if g.user["role"] == "paralegal" else None
                matter_id = intake.find_or_create_matter(conn, number, client, g.user["username"], paralegal)
                attorney = conn.execute("SELECT id FROM users WHERE role = 'attorney' ORDER BY id").fetchone()
                if attorney:
                    conn.execute("INSERT OR IGNORE INTO matter_access VALUES (?, ?)", (attorney["id"], matter_id))
            else:
                matter_id = int(matter_id)
            access.require_staff(conn, g.user, matter_id)

            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / name
                upload.save(path)
                doc_id = intake.register_document(
                    conn, matter_id, path, request.form.get("source", "scan"),
                    request.form.get("doc_type", "other"), g.user["username"],
                    app.extensions["casesort"]["settings"].upload_dir)
            found = workflow.process_document(conn, doc_id, app.extensions["casesort"]["extractor"],
                                              g.user["username"])
            flash(f"Registered {name}. {len(found)} candidate item(s) need review.", "ok")
            return redirect(url_for("matter", matter_id=matter_id))

        return render_template("intake.html", matters=matters, sources=SOURCES, doc_types=DOC_TYPES)

    # ------------------------------------------------------------ attorney + audit

    @app.route("/attorney")
    @login_required
    def attorney_review():
        rows = [t for t in workqueue.tasks_for(db(), g.user, only_mine=False) if t["needs_attorney"]]
        return render_template("attorney.html", tasks=rows, users=_users(db()))

    @app.route("/audit")
    @login_required
    def audit_log():
        if g.user["role"] != "admin":
            raise access.AccessDenied("Only the office administrator can read the full audit log.")
        f = {k: request.args.get(k) or None for k in ("field", "action", "actor", "matter", "q")}
        rows = audit.search(db(), field=f["field"], action=f["action"], actor=f["actor"],
                            matter_id=int(f["matter"]) if f["matter"] else None, text=f["q"])
        matters = db().execute("SELECT id, matter_number, client_name FROM matters ORDER BY matter_number").fetchall()
        return render_template("audit.html", history=rows, f=f, choices=audit.filter_choices(db()),
                               matters=matters)

    return app


def _users(conn):
    return conn.execute("SELECT id, display_name FROM users ORDER BY id").fetchall()


def _fmt(iso_value):
    if not iso_value:
        return ""
    try:
        return datetime.fromisoformat(iso_value).strftime("%a %b %d, %Y · %I:%M %p")
    except ValueError:
        return iso_value


def _fmt_time(iso_value):
    try:
        return datetime.fromisoformat(iso_value).strftime("%I:%M %p").lstrip("0")
    except (ValueError, TypeError):
        return iso_value or ""


def _fmt_day(iso_value):
    try:
        return date.fromisoformat(iso_value[:10]).strftime("%a %b %d")
    except (ValueError, TypeError):
        return iso_value or ""


if __name__ == "__main__":  # pragma: no cover
    create_app().run(debug=True)
