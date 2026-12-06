# CaseSort AI

**Sorts a small personal-injury firm's cases and documents by priority, so staff can find any file fast and have it ready before the client walks in.**

CaseSort reads incoming case documents and picks out the people named on them and their dates (appointments, hearings, deadlines). It then:

- shows **who is coming in, in arrival order**, with every file on their case one click away;
- **sorts cases and documents by priority**: soonest date, due soon, case priority, needs attention, or newest;
- lets staff **find anything from one search box**: a person's name, a case number, a file name, or any word in a document;
- **flags** what is missing or conflicting and turns each flag into a follow-up task with an owner and a due date.

Staff confirm every item. Attorneys decide anything that touches a legal date. The system gives no legal advice and contacts no one.

Final project for CEN 4010 (Principles of Software Engineering), Florida Atlantic University. Author: Esdras Moline. Full report: [Solution Design Report (PDF)](docs/report/Esdras_Moline_CaseSort_AI_Final_Report.pdf).

![Solution architecture](docs/diagrams/architecture.png)

---

## The problem

At a small injury firm, case information lives in folders, email, a calendar and people's memory. Before anyone can act on a matter, someone has to find the file and work out its current state: what is the next date, is anything missing, do two documents disagree, and who is supposed to do what next. Which matter gets attention first depends on who happens to notice.

The idea came from my own experience as a client of a personal-injury firm, where I watched staff spend real time locating files. The workflow details follow the course's Injury Law Office scenario. No firm staff have been interviewed yet (see [Known limitations](#known-limitations)).

## What the prototype does

| Step | What happens | Who decides |
|---|---|---|
| 1. Intake | A document (text, PDF or image) is registered under a matter with source, type, time and a SHA-256 fingerprint. Unreadable files are kept and flagged. | Staff upload |
| 2. Extraction | The extractor proposes the names of the people on the document (client, patient, plaintiff, claimant…), the matter number and type, and the next appointment, hearing date and filing/response deadline. Each item carries the exact line it came from. | AI proposes |
| 3. Checks | An item is dropped if its quote is not in the document, its date does not parse, or it contains advice / case-value language. Drops are logged. | Rules |
| 4. Flags and tasks | Missing date, conflicting dates, unreadable document and possible misfiling each open a flag **and** a task with an owner and a due date. A conflict on a hearing or filing deadline is assigned to the attorney. | Rules |
| 5. Review | Staff confirm, correct (with a reason) or reject each item. Fixing the dates closes the related flag and task. | Staff |
| 6. Coming in (home page) | Upcoming appointments in the order people arrive, grouped by day, with the person's name, the case, open tasks, and every file linked. A time that is not confirmed yet, or that two documents disagree on, is still shown, and clearly labeled. | — |
| 7. Work queue | Cases ranked by their soonest **confirmed** date. Staff can order by soonest date, priority level, or overdue follow-up first, and can pin a case with a reason. Cases with no confirmed date stay visible in their own list. | Staff |
| 8. Documents | Every file with the names on it and its soonest date. Sort by most urgent, needs attention, case priority or newest, and filter by type. Staff can star a document as important to keep it on top. | Staff |
| 9. Search | One box on every page: names, case numbers, file names and words inside documents. Results only include cases the user is assigned to. | — |
| 10. Tasks | Besides the tasks CaseSort creates from flags, staff can add their own task to any case, with an owner and a due date. | Staff |
| 11. Audit | Every action, including opening an original file, is logged with who and when. The office administrator can read the full log and filter it by field (e.g. `next_appointment`, `matter_type`), action, person, case or any word. | — |

![Coming in: who arrives first, with their files](docs/screenshots/coming_in.png)

![Documents sorted by priority, with the names on each](docs/screenshots/documents.png)

## Quick start

Requires Python 3.10 or newer.

```bash
git clone https://github.com/EsdrasM-art/casesort-ai.git
cd casesort-ai
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt

python -m casesort.seed --reviewed # creates instance/casesort.db with demo data
flask --app casesort.web run       # open http://127.0.0.1:5000
```

Log in with any demo user. The password for all of them is `demo`.

| User | Role | Sees |
|---|---|---|
| `pat` | Paralegal | Matters 0141, 0152, 0170, 0185 |
| `sam` | Paralegal | Matters 0163, 0178 |
| `alex` | Office administrator | Everything, plus the audit log |
| `jordan` | Attorney | Everything, read-only except attorney-review items |

`python -m casesort.seed` without `--reviewed` gives the raw state, before any staff review. Running the seed again resets the demo.

## Demo path (normal and exception cases)

All demo data is synthetic and dated relative to today, so it never goes stale.

| Matter | What it shows | Try this |
|---|---|---|
| — | **Who comes in first** | Log in as `alex`. The home page lists tomorrow's visits in order (David Chen 8:30, Grace Okafor 9:30), then Maria Lopez, then Luis Martinez, each with their files |
| — | **Find anything** | Type `Thompson` in the search box. As `alex` you get her case and files. As `pat` you only get the notice misfiled under David Chen's case, because Pat isn't assigned to Thompson's case |
| — | **Documents by priority** | Open **Documents**, switch the order to "Needs attention first", then star a document and watch it move to the top |
| 2026-PI-0185 Luis Martinez | Normal path: clean intake form, confirmed, ranked | Log in as `pat`, open the queue |
| 2026-PI-0141 Maria Lopez | **Conflict:** intake form and clinic notice give different appointment times | Open the matter, reject one time with a reason, and watch the flag close and the matter enter the queue |
| 2026-PI-0152 David Chen | Deadline read from a **PDF**; therapy appointment tomorrow; a court notice for another matter was **misfiled** here | Open the matter, see the mismatch flag, reject the stray hearing date, resolve the flag with a note |
| 2026-PI-0163 Aisha Thompson | Hearing moved by an amended notice: **legal-date conflict → attorney** | Log in as `sam` (cannot close it), then as `jordan` and record the decision |
| 2026-PI-0170 Robert Kim | Medical record with only past dates: **missing date** flag | See it under "Needs a confirmed date" with a task due in 2 business days |
| 2026-PI-0178 Grace Okafor | **Unreadable scan** kept and flagged, readable intake form processed | Log in as `sam`, open the matter |
| — | **Access control** | As `sam`, open `/matters/1`: you get "Not allowed" |

To add your own document, use **Add document** (any `.txt`, `.pdf` or image). For OCR on images, [Tesseract](https://github.com/tesseract-ocr/tesseract) must be installed; without it, images are flagged as unreadable.

## Configuration

Copy `.env.example` to `.env` or set environment variables. Everything is optional.

| Variable | Default | Meaning |
|---|---|---|
| `CASESORT_EXTRACTOR` | `offline` | `offline` = rule-based extractor, no key, no network. `claude` = Anthropic Claude via API. |
| `ANTHROPIC_API_KEY` | — | Needed only for `claude`. Never commit it. |
| `CASESORT_MODEL` | `claude-haiku-5-5` | Claude model used by the extractor. |
| `CASESORT_DB` | `instance/casesort.db` | SQLite database file. |
| `CASESORT_UPLOADS` | `instance/uploads` | Where registered files are stored. |
| `CASESORT_SECRET_KEY` | dev value | Flask session secret. Change it anywhere outside a local demo. |

To try the Claude extractor:

```bash
export CASESORT_EXTRACTOR=claude ANTHROPIC_API_KEY=sk-ant-...
python -m casesort.seed --reviewed && flask --app casesort.web run
```

The Claude reply goes through the same checks as the offline rules. If the call fails or the reply is not valid JSON, CaseSort falls back to the offline rules and logs `ai_call_failed_used_offline_rules`. **Only send synthetic data.** Real client data may only go to an AI provider the firm has approved.

## Tests

```bash
pytest
```

62 tests cover every functional requirement (FR-01 to FR-20) and the testable non-functional ones. The tests run with the offline extractor, so they need no key or network. A fake Claude extractor is used to test the AI path: checking its answer, dropping made-up quotes, and falling back when the call fails. GitHub Actions runs the suite on every push ([workflow](.github/workflows/ci.yml)). The full requirement-to-test map is in [docs/validation.md](docs/validation.md).

## How the code maps to the architecture

The architecture follows the course's canonical **(6) Case and Workflow Intelligence** pipeline. The extraction step is taken from **(1) Document Intelligence**.

| # | Component | File |
|---|---|---|
| 1 | Case Intake Service | [`casesort/intake.py`](casesort/intake.py) |
| 2 | GenAI Extraction Service | [`casesort/extraction/`](casesort/extraction) (`offline.py`, `claude.py`, checks in `base.py`) |
| 3 | Case Record + State Store | [`casesort/db.py`](casesort/db.py) (SQLite schema), [`casesort/finder.py`](casesort/finder.py) (search and Documents list) |
| 4 | Workflow Orchestrator | [`casesort/workflow.py`](casesort/workflow.py) |
| 5 | Task + Queue Service | [`casesort/workqueue.py`](casesort/workqueue.py) (tasks, work queue, Coming in) |
| 6 | Deadline + SLA Monitor | [`casesort/monitor.py`](casesort/monitor.py) |
| 7 | Human Workbench | [`casesort/web.py`](casesort/web.py), [`templates/`](casesort/templates) |
| 8 | Outcome + Audit Record | [`casesort/audit.py`](casesort/audit.py) |
| — | Controls | [`casesort/guardrails.py`](casesort/guardrails.py), [`casesort/access.py`](casesort/access.py) |

There are more diagrams (sequence and state) and the processing rules in [docs/architecture.md](docs/architecture.md).

```
casesort-ai/
├── casesort/            application package (see table above)
│   ├── extraction/      offline rules, Claude extractor, candidate checks
│   ├── templates/       Jinja pages for the workbench
│   ├── sample_data.py   synthetic demo documents
│   └── seed.py          builds the demo database
├── tests/               pytest suite (requirement IDs in test names)
├── docs/                architecture, validation, AI-assistance log, diagrams, screenshots
├── scripts/             diagram generator
└── .github/             CI workflow and PR template
```

## Data guidance

- Use **synthetic data only**. Every name, matter and document in this repo is invented. "Ashford Legal Partners" is a made-up firm name.
- Do not commit real client documents, `.env` files, API keys or the `instance/` folder. `.gitignore` already excludes them.

## Known limitations

- **No stakeholder interview yet.** The problem comes from my experience as a client plus the course scenario. The rules (due-date windows, what counts as a conflict) are assumptions to check with a real office.
- **Offline extractor only understands phrasing it has rules for.** It handles labeled fields and dates on lines that mention an appointment, a hearing or a deadline. The Claude extractor handles freer wording but was tested here only with a fake client, not live calls.
- **One "next appointment" per matter.** Two genuinely different appointments show as a conflict; staff reject the one that is not next.
- **Names are found only when labeled** (Client, Patient, Plaintiff, Claimant, Insured, Witness, "Claim of …"). A name only mentioned in a sentence is not picked up by the offline rules.
- **Search is simple text matching.** It does not handle typos or nicknames.
- **A missing date is fixed by adding a document** that contains the date. There is no form to type a date by hand yet.
- **A misfiled document is flagged, not moved.** Staff reject its items and note where it belongs.
- **Demo login only.** Passwords are `demo`, there is no account management, and the app runs on Flask's development server. It is not production-ready.
- **Corrections are logged but not learned from.** The extractor does not improve from staff corrections.

## AI assistance

This project was built with Claude (Anthropic) as a coding assistant, under my direction. What it produced, what I changed or rejected, and how it was checked is logged in [docs/ai-assistance.md](docs/ai-assistance.md). Commits with AI-written code carry a `Co-authored-by: Claude` line.

## License

[MIT](LICENSE)
