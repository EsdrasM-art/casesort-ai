# AI assistance log

The course asks for a record of material AI assistance, what was rejected or revised, and how the work was checked. I used Claude (Anthropic) as a coding and writing assistant for the final project. I made the scope and design decisions listed below. Claude wrote most of the first-draft code, tests and documentation from those decisions. Commits with AI-written code carry a `Co-authored-by: Claude` line.

## Decisions I made

- Keep the CaseSort AI project from Assignments 1 and 2. Do not start over.
- Add an **owner and a due date** to every follow-up item. This comes from Exercise 1, where the office needs to know who owns the next action.
- Give staff **options for ordering** the queue, not only "soonest date".
- Use Python, Flask and SQLite, so the code stays small enough for me to explain.
- Follow the course's canonical Case and Workflow architecture, after Assignment 2 feedback said my architecture did not match the standard models.
- Add sequence and state diagrams, also from that feedback.
- **Correct the direction of the first build.** After reading the first version, I said it was not what CaseSort is supposed to be. I want a program that sorts cases **and documents** by priority, shows the names of the people on each document, makes any file easy to find, and shows files first based on who comes in first. That led to the Coming in home screen, the Documents list, names on documents, and search.

## AI output that was rejected or changed

| What the AI produced | What happened | Why |
|---|---|---|
| Assignment 2 draft: a feature for clients to upload their own documents. | Removed (in Assignment 2). | Out of scope, and it weakens the no-outside-contact rule. |
| First version let a paralegal close a "resolve conflicting dates" task by hand. | **Fixed** (commit "Date-conflict and missing-date tasks close only through date review"). | Found while clicking through the UI: the task closed but the conflict flag stayed open. |
| First build centered on a ranked list of cases, with documents tucked inside each case and no search. | **Changed** after my review: added Coming in, Documents, names on documents and search (FR-15 to FR-18). | It did not match what I wanted the program to do. |
| A test corrected a date to the text "today 23:59". | Fixed to a real date. | The date parser cannot read "today"; the test was wrong, not the code. |
| First architecture diagram had labels running over boxes and lines crossing the control box. | Redrawn twice. | Readability; the course stresses diagrams a reader understands in seconds. |
| Claude-only extraction (a key needed to run anything). | Changed to **offline rules by default**, with Claude as an option and offline rules as the fallback. | Graders and other developers must be able to run it with no key. Also keeps client text off outside services by default. |

## How the AI's work was checked

- 62 automated tests, written against the requirement IDs from Assignment 1, plus new requirements FR-13 to FR-18.
- Ran the app and clicked through every page as each of the four demo users; screenshots are in `docs/screenshots/`.
- The extractor's output is never trusted. Every proposed item must quote the document, and every quote is checked.

## My review

Throughout this project, the first draft my AI assistant made was wrong. It was a fail, so I had to give it a more broken-down approach and explain exactly what was needed. That was the biggest change. I also had a filter added to the audit log, which the website needed. I didn't remove much; the first version was mainly lackluster, and a lot of features were missing, so I kept adding them over time. I also decided on the priorities and how they would work, among many other things.
