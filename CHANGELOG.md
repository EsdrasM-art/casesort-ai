# Changelog

## 1.1.0 (2026-12-06)

- **Coming in** home screen: upcoming appointments in arrival order with every file on the case linked.
- **Documents** screen: names on each document, soonest date, four sort orders, type filter, star important documents.
- **Search** box on every page: names, case numbers, file names, document text.
- Names of individuals extracted from documents; original files can be opened (access-checked and logged).
- Staff can add their own tasks to a case (owner + due date).
- Audit log filters: field (e.g. next_appointment, matter_type), action, person, case, text.
- 62 tests (FR-01 to FR-20).

## 1.0.0 (2026-12-06), Final Project prototype

- End-to-end pipeline: intake, extraction (offline rules or Claude), candidate checks, flags, owned follow-up tasks, ranked queue, audit log.
- Web workbench with paralegal, office administrator, and attorney views.
- Queue orders: soonest confirmed date, priority level, overdue follow-up first; pin with reason.
- Attorney review for hearing and filing-deadline conflicts.
- 40 tests mapped to FR-01 to FR-14 and the non-functional requirements.
