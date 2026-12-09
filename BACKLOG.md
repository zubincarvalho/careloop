# CareLoop Backlog

Assignee for every task is Zubin. Status is one of To Do, In Progress, Done. Update status here as tasks finish, then sync to the GitHub Project with `scripts/create_issues.sh`.

Milestones: **Alpha**, then **Beta**, then **Final**, built in that order.

## Alpha

| ID | Title | Description | Status | Priority |
|---|---|---|---|---|
| CL-01 | Repo scaffold | Create the layout in CLAUDE.md, Makefile, .env.example, README, empty DEVLOG.md. Backend and frontend both start with `make dev`. | To Do | High |
| CL-02 | Data model and seed | SQLAlchemy models for Patient, Note, CarePlan, Item, Reminder, MessageLog on SQLite. `make seed` loads 3 demo patients. | To Do | High |
| CL-03 | Synthetic fixtures | Write 12 synthetic visit notes with expected item JSON, covering ENT, primary care, cardiology and the edge cases listed in CLAUDE.md. | To Do | High |
| CL-04 | LLM wrapper with mock mode | `services/llm.py` with real Anthropic calls and a mock mode that returns fixture outputs. | To Do | High |
| CL-05 | Extraction endpoint | `POST /notes` and `POST /notes/{id}/extract` returning validated items with source quotes. Drop items whose quote is not in the note. | To Do | High |
| CL-06 | Staff review page | Next.js page listing draft items with their source quotes, inline edit, delete, and add item. | To Do | High |
| CL-07 | Summary and approval | `POST /plans/{id}/summary` from approved items with reading grade; `POST /plans/{id}/approve` locks the plan, creates a patient token and reminders. | To Do | High |
| CL-08 | Approval guard test | Test that no SMS is sent and no patient view loads for a plan in draft status. | To Do | High |
| CL-09 | Patient view | `/p/[token]` mobile page showing summary, checklist and warning signs, with mark done buttons. | To Do | High |
| CL-10 | Fake SMS and phone simulator | FakeSmsSender writing to MessageLog, `/dev/phone` page showing the thread, reply box posting to the SMS webhook. | To Do | High |
| CL-11 | Reminder runner with dev clock | `POST /dev/run-reminders?now=` sends due reminders and marks overdue items. Button on the dashboard to advance time. | To Do | Medium |
| CL-12 | Clinic dashboard | Patients with item counts, overdue flags and "needs staff reply" flags. | To Do | High |
| CL-13 | Extraction eval script | `evals/run_eval.py` with recall and precision per type, threshold exit code, results.json. | To Do | High |
| CL-14 | CI workflow | GitHub Actions running lint, tests, PHI scan and mock eval as required checks on main. | To Do | Medium |
| CL-15 | PHI scan | `scripts/phi_scan.py` and a pre-commit hook. | To Do | Medium |
| CL-16 | Alpha screenshots and writeup | Playwright screenshots of the demo flow and `docs/alpha_release.tex` compiled to PDF. | To Do | High |

## Beta

| ID | Title | Description | Status | Priority |
|---|---|---|---|---|
| CL-17 | Expand fixtures to 40 | Add 28 more synthetic notes, including harder edge cases and messy abbreviations. | To Do | High |
| CL-18 | Real-mode eval in CI | CI job that runs real extraction when the API key secret is set and posts scores on the PR. | To Do | Medium |
| CL-19 | Prompt iteration | Improve the extraction prompt until real-mode recall reaches 0.95 and precision 0.90. Track each change in results history. | To Do | High |
| CL-20 | Postgres and deploy | Move to Postgres on Neon, deploy backend to Render and frontend to Vercel. | To Do | Medium |
| CL-21 | Staff auth | Clerk login for staff pages; patient pages stay token-only. | To Do | Medium |
| CL-22 | Twilio integration | Real TwilioSmsSender with signature verification, sending only to a verified test number. | To Do | Medium |
| CL-23 | Background reminder worker | Replace the dev clock button with a scheduler that runs every minute in deployed environments. | To Do | Medium |

## Final

| ID | Title | Description | Status | Priority |
|---|---|---|---|---|
| CL-24 | Usability test | Timed walkthrough with 3 classmates acting as staff to measure review time per note. | To Do | High |
| CL-25 | Simulated two-week run | Script that drives the dev clock over 14 days and checks every incomplete item gets flagged. | To Do | Medium |
| CL-26 | Grounded patient Q&A | Stretch. Patient asks a question by SMS; answer only from the approved plan and escalate anything clinical. | To Do | Low |
| CL-27 | Spanish summaries | Stretch. Summary and reminder templates in Spanish. | To Do | Low |
| CL-28 | Caregiver access | Stretch. Second phone number per patient that receives the same reminders. | To Do | Low |
| CL-29 | Final demo and report | Recorded demo video and final writeup with real metrics. | To Do | High |

## Syncing to GitHub Projects

`scripts/create_issues.sh` should, using the `gh` CLI:

1. Create labels `priority:high`, `priority:medium`, `priority:low` and milestones Alpha, Beta, Final.
2. Create one issue per row above, titled `CL-NN Title`, with the description as the body, the priority label, the milestone, and assignee `zubincarvalho`. Skip issues that already exist by title.
3. Create a project board named `CareLoop Backlog` with a Status field of To Do, In Progress, Done, add every issue, and set Status from this file.
4. Close issues whose status is Done.

Run `gh auth refresh -s project` first so the CLI has project permissions.
