# Architecture and design

## Solution architecture

![Solution architecture](diagrams/architecture.png)

CaseSort follows the course's canonical **(6) Case and Workflow Intelligence Agentic AI Pipeline**. Its seven elements map one-to-one onto CaseSort components. One element is added from **(1) Document Intelligence**: the GenAI Extraction Service. This project has to read documents before it can coordinate work.

| # | Canonical element | CaseSort component | Responsibility | Can change |
|---|---|---|---|---|
| 1 | Case Intake Service | `intake.py` | Register a file under a matter, store it, fingerprint it, read its text | documents |
| 2 | GenAI Extraction Service *(from pattern 1)* | `extraction/` | Propose facts and dates, each with an exact source quote | nothing (returns proposals only) |
| 3 | Case Record + State Store | `db.py`, `finder.py` | Hold matters, documents, candidates, flags, tasks; answer searches and the Documents list | — (storage, read-only queries) |
| 4 | Workflow Orchestrator | `workflow.py` | Run the pipeline, apply the checks, apply staff actions | candidates, flags, tasks, matters |
| 5 | Task + Queue Service | `workqueue.py` | Owner and due date for each task; rank the work queue; build the Coming in list | tasks (on creation) |
| 6 | Deadline + SLA Monitor | `monitor.py` | Detect missing dates, conflicts, overdue tasks | nothing (reports conditions) |
| 7 | Human Workbench | `web.py`, `templates/` | Coming in (home), work queue, Documents, search, case pages; where staff and attorneys review, correct, override, decide | through the orchestrator only |
| 8 | Outcome + Audit Record | `audit.py` | Insert-only log of every action | audit_log |

**Changes from Assignment 2.** The nine components from Assignment 2 were renamed and merged to match the canonical model. The "Priority Queue Orchestrator" and "Daily Work Queue" became the Task + Queue Service. The "Date and Conflict Monitor" became the Deadline + SLA Monitor. The "Staff Review Workbench" and the read-only "Attorney View" became one Human Workbench with role-based views. Follow-up tasks with owners and due dates are new. They come from the Exercise 1 problem brief and the canonical Task + Queue element.

## Main flow (sequence)

![Sequence diagram](diagrams/sequence.png)

## Status models

| Extracted fact or date | Follow-up task |
|---|---|
| ![Candidate states](diagrams/state_candidate.png) | ![Task states](diagrams/state_task.png) |

## Data model

| Table | Key fields | Notes |
|---|---|---|
| `users` | username, role (`paralegal`, `admin`, `attorney`) | demo passwords hashed with Werkzeug |
| `matters` | matter_number, client_name, priority_level, pinned, pin_reason, assigned_paralegal | |
| `matter_access` | user_id, matter_id | who can see which matter (admins see all) |
| `documents` | filename, source, doc_type, sha256, received_at, status (`registered`, `processed`, `unreadable`), important, text | |
| `candidates` | field, value, original_value, source_snippet, extractor, status (`candidate`, `confirmed`, `corrected`, `rejected`), reviewed_by | one row per proposed fact or date |
| `flags` | kind (`missing_date`, `date_conflict`, `unreadable_document`, `matter_mismatch`), field, document_id, detail, status | document_id is set for unreadable and misfiled documents |
| `tasks` | title, owner_id, due_date, needs_attorney, status, completion_note | one per flag, plus escalations |
| `audit_log` | ts, actor, action, matter_id, detail (JSON) | insert-only |

## Interface between extractor and orchestrator

Every extractor has one method, `extract(text) -> list[Candidate]`, where a `Candidate` is `(field, value, source_snippet)`. The Claude extractor asks the model for a JSON array of `{field, value, source_quote}`. The orchestrator never trusts this output. `check_candidates()` runs before anything is stored.

## Processing rules

| Rule | Behavior |
|---|---|
| Grounding | A candidate whose quote is not in the document text is dropped and logged. |
| Date format | A date that does not parse is dropped; stored dates are ISO `YYYY-MM-DDTHH:MM`. |
| No advice | A value containing advice or case-value language is dropped (`guardrails.py`). |
| Missing date | No live date candidate on the matter → flag + task, due in 2 business days. |
| Conflict | Same date field with 2+ different live values → flag + task, due next business day. Nothing is picked automatically. |
| Legal-date conflict | A conflict on `hearing_date` or `filing_deadline` is assigned to the matter's attorney. Only the attorney (or admin) closes it, with a decision note. |
| Misfile | Extracted matter number ≠ the matter it was filed under → flag + task. |
| Unreadable | Fewer than 40 characters of text → document kept as `unreadable`, flag + task. |
| Ranking | Only `confirmed`/`corrected` dates from today onward count. Pinned first, then by the chosen order. Ties: deadline, then hearing, then appointment, then matter number. |
| Queue orders | `soonest` (default), `priority` (urgent → normal → low, then date), `overdue` (matters with overdue tasks first, then date). |
| Overrides | Pin, unpin, priority change, correction, rejection, task closing and escalation all require a reason or note, and are logged. |
| Coming in | Upcoming client appointments, earliest first, grouped by day. A confirmed time wins. If nothing is confirmed, the visit is still listed at the earliest time found and labeled "not confirmed"; if documents disagree, every time is shown. The file the time came from is listed first. |
| Documents order | Most urgent (starred, then soonest date on the document, then no date, newest first) · Needs attention (unreadable or possible misfile, then items to review) · Case priority (pinned, urgent, normal, low) · Newest. |
| Names | Names come from labeled lines (Client, Patient, Plaintiff, Insured, Witness, "Claim of …"). Unconfirmed names are shown in grey italics. |
| Search | Case-insensitive match on case number, client name, names on documents, file name and document text. Only cases the user is assigned to. At least two letters. |
| Original files | Opened from the stored copy; access-checked and logged. |
| Auto-close | Missing-date and conflict flags close themselves (with their task) when a staff review action removes the condition. They cannot be closed by hand. |
