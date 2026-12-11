# DEVLOG

## 2026-12-09 · CL-01 Repo scaffold

- `careloop/` was not its own git repo: the enclosing repo is rooted at the home directory. Ran `git init` inside `careloop/` so task commits stay in the project.
- Backend: FastAPI app with `/health`, settings from env, SQLAlchemy engine on SQLite. `uv` project at `backend/pyproject.toml`, Python 3.12.
- Frontend: Next.js 16.5 app router, TypeScript, Tailwind v4, ESLint. shadcn/ui-style `Button`, `Card` and `Badge` written by hand in `components/ui/` with `class-variance-authority`, since `shadcn init` is interactive. Colors are copied from `docs/design/mockups.html`. Removed the template's `cacheComponents` and `partialPrefetching` flags because every page reads live API data on the client.
- Makefile targets: setup, dev, seed, test, eval, lint, phi-scan, e2e, screenshots. Ports are overridable with `BACKEND_PORT` and `FRONTEND_PORT` because port 8000 was already taken on this machine.
- `scripts/create_issues.sh` written. Not run: the `gh` CLI is not installed and the repo has no GitHub remote yet.
- Checks: `pytest` 1 passed. `make dev BACKEND_PORT=8010 FRONTEND_PORT=3010` served `/health` and the dashboard page.

## 2026-12-09 · CL-02 Data model and seed

- `app/models.py` has the six tables from CLAUDE.md. Additions not in the CLAUDE.md data model, each needed by a mockup or the demo:
  - `CarePlan.title`, the visit reason shown as "Chronic sinusitis" on the dashboard.
  - `Item.edited`, so the review screen can tag an item "edited".
  - `MessageLog.needs_staff_reply`, which drives the "Needs reply" flag.
  - A one-row `DevClock` table. Every time-dependent path reads "now" from it, so the dev clock survives restarts.
- `make seed` resets the SQLite db and loads Maria Lopez, James Chen and Priya Shah with `+1555010xxxx` numbers. It sets the dev clock to Thu Nov 5 2026 9:00 AM to line up with the mockup dates. Seeded care plans for James and Priya are added once extraction and approval exist.
- Tests run against a temp SQLite file in mock mode. `pytest` 3 passed.

## 2026-12-09 · CL-03 Synthetic fixtures

- 12 invented note and label pairs in `fixtures/`. 001 is copied verbatim from CLAUDE.md.
  - ENT: 001 sinusitis, 002 hearing loss, 003 post-op tonsillectomy, 012 otitis externa.
  - Primary care: 004 hypertension, 005 type 2 diabetes, 006 viral URI with no follow-up.
  - Cardiology follow-up: 007 AFib, 008 heart failure.
  - Edge cases: 009 conflicting instructions where cetirizine is changed to loratadine in an addendum, 010 a medication being stopped, 011 vague timing like "in the next few weeks".
- Labeling choices Zubin may want to check:
  - Vague timing is labeled `due_in_days: null`, not a guess.
  - The superseded cetirizine in 009 is not an expected item.
  - "Stop HCTZ" in 010 is a medication item with `frequency: null`.
  - Non-item advice like "keep ear dry" in 012 and "daily weights" in 008 is left in the notes as hard negatives. Only the call-if threshold in 008 is labeled, as a warning sign.
- 50 expected items in total, counted by script. Notes contain no names, dates of birth or contact details.
- `tests/test_fixtures.py` checks every note has a well-formed label file. `pytest` 5 passed.

## 2026-12-09 · CL-04 LLM wrapper with mock mode

- `services/llm.py` has two entry points, `extract_items(note_text)` and `summarize(items)`, and reads `LLM_MODE` from env.
- Real mode calls Claude through the `anthropic` SDK. The model comes from `CARELOOP_MODEL`, default `claude-opus-5-5`.
  - Extraction uses a strict tool, `record_care_plan_items`, whose JSON schema matches `ExtractedItem`.
  - Current models reject forced `tool_choice`, so the call uses `auto` and the prompt names the tool.
  - Output is validated with Pydantic. If it fails, or no tool call comes back, the call retries once with the error, then raises `LLMError`.
  - Server-side refusal fallback is on: beta `server-side-fallback-2026-07-01` with `fallbacks="default"`.
  - Prompts live in `app/prompts/`.
- Real mode is untested: `ANTHROPIC_API_KEY` is not set on this machine.
- Mock mode finds the fixture by a whitespace-normalized SHA-256 of the note text and returns `fixtures/expected/`.
  - The expected JSON has no `source_quote`, and CLAUDE.md fixes its format, so mock mode builds the quote itself. It picks the note sentence that shares the most words with the label, after expanding shorthand like RTC and BID.
  - I checked all 50 mock quotes by eye. Each points at the right sentence and is an exact substring.
- Mock summary is a deterministic stand-in built from the items. Real summaries come from Claude.
- `pytest` 21 passed, `ruff` clean.

## 2026-12-09 · CL-05 Extraction endpoint

- `POST /notes` stores a note for a patient, stamped with the dev clock time, and returns `note_id`.
- `POST /notes/{id}/extract` runs `services/extraction.py`, saves a draft `CarePlan` with its items, and returns `plan_id`, the items and a `dropped` count. It takes an optional `title`, the visit reason.
- Each `source_quote` must be an exact substring of the note. The check ignores line wrapping and repeated spaces because the fixture notes are hard-wrapped. Items that fail it are dropped with a logged warning.
- `due_date` is the note date plus `due_in_days`. Vague timing stays null.
- An `LLMError` becomes a 502.
- Tests cover a fixture extraction with 5 items and 0 dropped, a fake LLM result where 1 of 2 items has an invented quote and is dropped, 404s, and the 502.
- `pytest` 26 passed.

## 2026-12-09 · CL-06 Staff review page

- Backend endpoints:
  - `GET /plans/{id}` returns the note text, patient, items and reminders.
  - `PATCH /items/{id}` saves staff edits and sets `edited`.
  - `POST /plans/{id}/items` and `DELETE /items/{id}` are not in the spec's API table. They were added because CL-06 asks for add and delete.
  - `GET /plans`, `GET /patients` and `GET /dev/sample-notes` feed the frontend.
  - Edits are only allowed on draft plans; an approved plan returns 409. Any edit clears a generated summary so it has to be regenerated from the current items.
- Frontend:
  - `/notes/new` has a patient picker, a visit reason field, a "Load sample note" picker over the fixtures, and the note textarea. It posts the note, runs extraction and redirects to the plan.
  - `/plans/[id]` in draft shows the review layout from the mockup: the visit note with each source quote highlighted, item cards with type chip, timing, description and italic quote, and click-to-edit with delete. "+ Add item" opens an inline form. Edited items get the teal outline. Staff-added items say "Added by staff, no source quote".
- Turned off the Next.js dev indicator so it does not appear in screenshots. Added a small `useLoad` hook because React's `set-state-in-effect` lint rule rejects the usual fetch-in-effect pattern.
- Compared a 1200x700 screenshot of the review page against `docs/design/screenshots/review.png`. Layout, colors and content match. One difference: mock-mode quotes are whole sentences, so the warning sign highlight starts at "Return sooner" where the mockup starts at "fever".
- `pytest` 31 passed. `tsc` and ESLint clean.

## 2026-12-09 · CL-07 Summary and approval

- `services/summary.py` builds the summary from the plan's staff-reviewed items. Only type, description, due date and frequency are sent: never the note, quotes or patient details. A test checks the fields the LLM receives.
- `services/readability.py` computes the Flesch-Kincaid grade with `textstat`. In real mode, a summary above grade 6 is retried once with the score as feedback, and the lower-grade version is kept.
- Approval flow, matching the spec's "staff approve items and summary":
  - "Generate summary" shows a draft preview with the reading grade and planned reminder timing.
  - "Approve and send" locks the plan. It records `approved_by` (default `staff-demo`, as the spec's `approver_id`) and `approved_at` from the dev clock, creates a random `patient_token`, and schedules reminders.
  - Approval requires a summary, so the patient never gets a plan without one. Editing an item clears the summary.
- Reminders come from the CLAUDE.md templates at 9:00 AM:
  - medication: daily for 7 days, starting the next 9:00 AM after approval
  - test and referral: approval + 2 days and due date - 2 days
  - follow_up: due date - 7 days
  - warning_sign: none
- Two choices CLAUDE.md does not cover:
  - Medications with no frequency, like "stop HCTZ", get no daily reminder, since "Reply DONE when finished for today" would be wrong for a stop.
  - CLAUDE.md gives no follow-up template, so I used "Reminder from your care team: {description}, around {date}. Reply DONE once it is booked."
- Measured for the sinusitis demo plan approved on Nov 5 at 9:00 AM: 17 reminders. That is 7 + 7 medication, CT on Nov 7 and Nov 17, and follow-up on Dec 10, which matches the dates in the summary mockup.
- Mock-mode summary grades over the 12 fixtures, from `test_mock_summaries_and_grades_for_all_fixtures`: 1.5 to 6.3. 11 of 12 are at or below 6. 006 URI scored 6.3. These are mock stand-in summaries. Real-mode summary grades are pending until an API key is available.
- `pytest` 37 passed.

## 2026-12-09 · CL-08 Approval guard test

- Every patient-facing send goes through one function, `services/sms.send_plan_message`. It raises `UnapprovedPlanError` unless `plan.status == "approved"`.
- `SmsSender` is a protocol with `FakeSmsSender`, which writes to `MessageLog`, and a `TwilioSmsSender` stub. Both are built here because the guard has to sit on the real send path; CL-10 adds the phone UI on top.
- `services/reminders.send_due(db, now)` sends due reminders. It also filters to approved plans in SQL, a second layer under the guard.
- `GET /p/{token}` returns 404 for unknown tokens and for any non-approved plan.
- `tests/test_approval_guard.py` has 5 tests. Each draft-plan test gives the draft a token, a summary and a due reminder, so approval is the only thing missing.
  - Direct send on a draft raises and logs nothing.
  - The reminder runner sends nothing for a draft.
  - The patient view and mark-done return 404 for a draft.
  - Control: an approved plan does send all 17 reminders.
  - Every outbound message belongs to a patient with an approved plan.
- Mutation check: removing the guard in `send_plan_message` and the status check in the patient router made 2 of the 5 tests fail. Guard restored afterwards.
- `pytest` 42 passed.

## 2026-12-09 · CL-09 Patient view

- `GET /p/{token}` returns only what the patient page needs: clinic name, approval date, dev clock "now", summary, checklist tasks and warning signs. No phone numbers, note text or source quotes; a test checks this. Non-approved plans return 404, from CL-08.
- `POST /p/{token}/items/{id}/done` marks a task done, stamped with the dev clock. It returns 404 for another plan's item or a warning sign.
- Medication "done" means done for today. When the next day's reminder goes out, `send_due` reopens the medication, matching "Reply DONE when finished for today".
- `/p/[token]` is a 390px mobile page laid out like the patient mockup:
  - header "Your care plan · From Sample ENT Clinic · Nov 5"
  - the summary's opening line plus "Check off each step when you finish it."
  - tap-to-check tasks with "Done today", "By Nov 19" and "Around Dec 17"
  - the red "Go to the ER if you have" box
  - a collapsible full summary
- Differences from the mockup:
  - The checklist uses the staff-approved item text, like "Schedule CT scan of sinuses, no contrast", not rewritten patient wording like "Book your CT scan". Rewriting it would need unreviewed LLM text.
  - There is no fake "9:41 · 5G" status bar, since this is a real mobile web page.
- `pytest` 46 passed.

## 2026-12-09 · CL-10 Fake SMS and phone simulator

- `POST /webhooks/sms` takes Twilio-style form fields `From` and `Body` and returns TwiML.
- Path difference: the spec's API table has `POST /webhooks/twilio`. CLAUDE.md has `POST /webhooks/sms`. Following CLAUDE.md as instructed.
- Inbound handling:
  - Every inbound text is logged. Any text other than `DONE` is flagged `needs_staff_reply`.
  - On `DONE`, if the latest reminder sent was a medication reminder, that medication is marked done for today. Otherwise the oldest pending test, referral or follow-up is marked done, ordered by due date.
  - The confirmation is templated, "Thanks, we marked {item} as done.", and goes through `send_plan_message`, so it also needs an approved plan.
  - A patient with no approved plan gets no reply, and the text is flagged for staff.
- Added a templated welcome text, sent at approval through the guard: "Sample ENT Clinic: your care plan is ready. View it here: {link}". CLAUDE.md does not list one, but without it the patient has no way to get the token link. The mockup puts the link inside the CT reminder instead.
- `GET /dev/outbox?patient_id=` returns the thread.
- `/dev/phone` is a 390px simulated phone laid out like the mockup:
  - clinic header with "+1 555-010-0100 · simulated" and a patient picker
  - clinic texts in gray on the left with time stamps, patient replies in blue on the right
  - a reply box that posts to the webhook
  - polls every 3 s
- Signature verification is deferred to CL-22 with Twilio.
- The guard control test now expects 18 outbound messages: 17 reminders plus the welcome text.
- `pytest` 51 passed.

## 2026-12-09 · CL-11 Reminder runner with dev clock

- `POST /dev/run-reminders?now=` moves the dev clock to `now`, sends every unsent reminder with `send_at <= now` through the guarded sender, and returns the count sent plus the overdue items. With no `now` it runs at the current clock.
- `GET /dev/clock` returns the clock. `POST /dev/reset` drops the db and reloads the seed.
- Overdue means a pending test, referral or follow-up whose due date is before the clock's date. It is computed from the dev clock on read instead of stored as a flag, so it cannot go stale when an item is marked done.
- Dashboard header now has "Dev clock: Thu Nov 5, 9:00 AM" and the "Advance 2 days ▸" button from the mockup. The rest of the dashboard comes in CL-12.
- The CL-08 guard test now requires `/dev/run-reminders` to return 200 with 0 sent for a draft plan. While the endpoint did not exist it tolerated a 404.
- Measured: advancing the approved sinusitis plan from Nov 5 to Nov 7 sends 5 reminders, 2 medications on each of Nov 6 and Nov 7 plus the CT reminder. The CT item is not overdue on Nov 19, its due date, and is overdue on Nov 21.
- `pytest` 55 passed.

## 2026-12-09 · CL-12 Clinic dashboard

- `GET /dashboard` returns the dev clock, totals and one row per patient.
  - Totals: active plans, open items, completed this week, overdue items, replies needing staff.
  - Each row: plan title and status, progress as done of total non-warning items, next due test, referral or follow-up, overdue items, and the needs-reply flag.
  - Optional `?flag=overdue|needs_reply` filter, standing in for the spec's "filters".
- The dashboard page matches the two mockup states. Normally it shows "Completed this week" and a "Next due" column. Once anything is overdue, it switches to the "Overdue items" stat in red, an "Overdue" column, a tinted row and a "N overdue · call" chip.
  - Other flags: "Needs reply", "On track", "Draft · needs approval", and "No plan" with an "Add visit note" link.
- The demo seed now matches the dashboard mockup more closely:
  - James Chen has an approved hearing loss plan and Priya Shah an approved post-op tonsillectomy plan, both dated Mon Nov 2. Maria Lopez has no plan, because the demo creates it.
  - The seed runs reminders to Nov 5. Priya replies DONE and James texts a question, so one patient shows "Needs reply".
  - The seed uses the fixture-backed mock path directly, so it never calls the real LLM.
- Approval logic moved into `services/approval.py` so the endpoint and the seed share one path. Unit tests seed bare patients with `with_demo_plans=False`.
- Added a simple `/plans` list behind the "Care plans" nav link.
- Measured on the seed: 2 active plans, 5 open items, 1 completed this week, 1 reply needing staff. After advancing to Nov 11, James's audiogram, due Nov 9, is the 1 overdue item.
- `pytest` 57 passed.

## 2026-12-09 · CL-13 Extraction eval script

- `evals/run_eval.py` runs the app's extraction path on every fixture: `llm.extract_items` plus the source-quote filter. It scores against `fixtures/expected/`.
  - A match needs the same type and `rapidfuzz.fuzz.token_set_ratio` of at least 70 on lowercased descriptions.
  - Matching is one-to-one, highest score first.
  - It prints recall and precision per type and overall, plus the count dropped for missing quotes, and writes `evals/results.json` with per-fixture misses and false positives.
  - Exit code 1 if recall < 0.95 or precision < 0.90, 2 if any fixture errors.
- Mock mode, `LLM_MODE=mock make eval`: recall 1.00, precision 1.00, 50 TP, 0 FP, 0 FN over 12 fixtures. This only checks the harness.
- Real mode: not run. `ANTHROPIC_API_KEY` is not set here. Real-mode recall and precision are pending.
- `tests/test_eval.py` checks the harness with a deliberately worse extractor that drops one item, adds one false positive and one bad-quote item per fixture. It measured recall 0.76 and precision 0.76, 38 of 50, with 12 dropped for quotes and exit code 1. It also checks the matching rule and the mock-mode pass.
- `pytest` 60 passed.

## 2026-12-09 · CL-14 CI workflow

- `.github/workflows/ci.yml` has three jobs:
  - `checks` runs `make lint`, `make test`, `make phi-scan` and `make eval` in mock mode.
  - `e2e` runs the Playwright demo flow, `make e2e`. The test itself is written after CL-15.
  - `eval-real` runs `make eval` with `LLM_MODE=real` only when the `ANTHROPIC_API_KEY` secret is set. It writes recall, precision and the per-type table to the job summary.
- Verified locally: the YAML parses, and `make lint`, `make test` (60 passed) and `make eval` (mock, PASS) all succeed. `make phi-scan` lands in CL-15.
- Not done: the workflow has never run on GitHub, and making these jobs required checks on `main` is a branch protection setting. This repo has no GitHub remote yet and the `gh` CLI is not installed. Once it is pushed, mark `checks` and `e2e` as required in Settings, Branches.

## 2026-12-09 · CL-15 PHI scan

- `scripts/phi_scan.py` scans every git-tracked and untracked, non-ignored text file. With `--staged` it scans only files staged for commit.
  - It flags phone numbers outside `+1555010xxxx`, emails outside `example.com`, SSN-shaped values, and DOB-shaped dates: labeled DOB or date of birth, and any MM/DD/YYYY.
  - Exact strings in `scripts/phi_allowlist.txt` are allowed. That file is empty for now.
  - Binary files and lock files are skipped.
- `.githooks/pre-commit` runs the staged scan. `make setup` enables it with `git config core.hooksPath .githooks`, and I enabled it in this clone.
- Probe: staging a file with a non-555 phone number made the hook exit 1 and name the file and line. The probe file was removed.
- On its first full run the scan caught a DOB-shaped sample in its own test file. The test now builds all bad samples at runtime.
- `make phi-scan`: passed, 129 files checked. `pytest` 65 passed. This includes 5 scanner tests: synthetic values pass, real-shaped phone, email, SSN and DOB fail, the allowlist works, file and line reporting works, and the repo is clean.

## 2026-12-09 · Alpha demo flow e2e test and real screenshots

- `frontend/e2e/demo_flow.spec.ts` runs the 8-step alpha demo flow from CLAUDE.md. `make e2e` passes. Playwright starts its own backend on :8100 with `backend/e2e.db` in mock mode and its own frontend on :3100, so it never touches the dev database. The steps live in `e2e/flow.ts`:
  1. Reset to the demo seed and paste the sinusitis note for Maria Lopez.
  2. Extraction returns 5 items. Quotes are shown and highlighted in the note.
  3. Staff edit the CT item to "Schedule CT scan of sinuses, no contrast", see "Due Nov 19 · edited", generate the summary and approve: "Approved by staff-demo on Nov 5 at 9:00 AM · 17 reminders scheduled".
  4. The summary shows reading grade 4.1, which the test checks is at most 6.
  5. The patient view loads from the token link with 4 tasks and the ER box.
  6. "Advance 2 days" moves the clock to Sat Nov 7, and the CT reminder appears on `/dev/phone`.
  7. The patient replies DONE and gets "Thanks, we marked CT scan of sinuses, no contrast as done." The dashboard shows Maria at 1 of 4 with next due "Return visit to review CT · Dec 17".
  8. Advancing to Wed Nov 11 shows "1 overdue · call" for James Chen, whose audiogram was due Nov 9.
- Bugs the e2e run found and I fixed:
  - Saving an item edit silently failed. The editor sent the whole item, and the backend rejected the extra fields with a 422. The editor now sends only the four editable fields and shows save errors.
  - With a staff edit that starts with a verb, the reminder read "Time to schedule your schedule CT scan". Templates now drop a leading "schedule", "book" or "get" from the description. The text is still fully templated.
  - The phone's reply bubbles stretched to 78% width; they now fit their text.
- `frontend/e2e/screenshots.spec.ts` runs the same flow and saves the six screens to `docs/screenshots/` with the mockup file names, at 2x scale. All six match the mockup pixel sizes exactly: 2400x1400 desktop and 780x1120 phone.
- CL-16 stays To Do: the screenshots are part of it, but updating `alpha_release.tex` waits for Zubin's go-ahead.
- Checks: `make lint` clean, `make test` 66 passed, `make phi-scan` passed on 139 files, `make eval` in mock mode PASS with recall 1.00 and precision 1.00, `make e2e` 1 passed, `make screenshots` 1 passed.

## 2026-12-09 · Staff can clear "Needs reply" flags

- Before this, a "Needs reply" flag on the dashboard could never be cleared. Clicking the badge now opens the patient's text, with their phone number and a "Mark handled" button. The button calls the new `POST /messages/{id}/resolve` endpoint, which clears the flag.
- Staff can't type a reply in the app. They call the patient from the clinic line, so no free text goes out by SMS. This keeps rule 4: every outbound SMS is still templated.
- Each dashboard row now includes a `replies` list with that patient's flagged texts.
- Tests: 2 new backend tests, 68 passed. The e2e demo flow gained a step after step 8 that opens James's reply and marks it handled; `make e2e` passes. Screenshots are unchanged.

## 2026-12-09 · CL-16: alpha screenshots and writeup

- `docs/writeups/alpha_release.tex` now shows the six real screenshots from `docs/screenshots/` instead of the design mockups. The intro and demo flow describe the working build.
- The scope table's status column now reads Functional, Placeholder or Not Started. Six features are Functional, two Placeholder, three Not Started. Notes say plainly that extraction and summaries were tested in mock mode only and that CI has not run on GitHub.
- New "Eval results" paragraph with measured numbers only: mock recall 1.00 and precision 1.00 on 50 items, the degraded-extractor check at 0.76, and real-mode results marked pending.
- The writeup's input files `backlog_table.tex` and `backlog_summary.tex` were missing, along with `build_backlog.py`, which renders them. I wrote `scripts/build_backlog.py`: it reads BACKLOG.md and writes the first sentence of each description. The Assignee column is gone to fit the page limit, since every task is Zubin's and the text says so.
- The reflection section is left for Zubin. It still says the build hasn't started, so a red marker at the top of the section asks for an update from this log.
- No pdflatex on this machine. I installed tectonic, a self-contained TeX engine, with Homebrew. The new `make writeup` target uses pdflatex if present and tectonic otherwise. The PDF is 2 pages, which I checked visually.
- Checks: `make lint` clean, `make test` 68 passed, `make phi-scan` passed on 142 files.

## 2026-12-09 · Reflection draft in the alpha writeup

- Drafted the reflection in `alpha_release.tex` from this log, at Zubin's request, and removed the red marker. "Planning and specs" and "Turning feedback into guardrails" are kept word for word. "Tools used", "Building the alpha" and "Takeaways" are rewritten to cover the build. They use only facts from this log: the guard mutation check, logged judgment calls like the welcome text, the three bugs the e2e run found, and real mode still untested.
- The PDF is still 2 pages, checked visually.

## 2026-12-10 · Visit agent, phases 1 and 2: soapnote service and agent loop

- Zubin asked to combine CareLoop with the CS221 SOAP note generator: a visit transcript goes through the soapnote service and a Claude visit agent to a draft plan, then staff approval as before. Backlog tasks CL-30 to CL-40 were added under a new "Visit agent" milestone. Beta stays on hold.
- **CL-30, soapnotegenerator repo, commit "service: ...".** Added `service/app.py`, a FastAPI app with `GET /health` and `POST /v1/soap`. It reuses `example_probs`, `route` and `assemble_sections` with the tuned `CONFIG` values, α 0.5 and μ 2.0, and loads the models once at startup. With `generate: false`, FLAN-T5 is skipped and `sections` holds the routed text.
  - Added 14 stub-model tests, a `Makefile` with `make serve` on port 8020, `service/requirements.txt` pinning fastapi 0.166.0 and uvicorn 0.56.0, and `docs/API.md`.
  - Only new files. Nothing in `src/`, `results/`, `requirements.txt`, TASKS.md or DEVLOG.md changed. pytest: 111 passed.
- **CL-31.** `backend/app/services/soap_client.py` reaches the service over HTTP only. `scripts/record_soap_responses.py` called the real service once per transcript: Viterbi with generation, plus routing only for Viterbi, greedy and vote. That saved 20 responses in `fixtures/soap_responses/`. Mock mode returns these, matched by a hash of the request. In real mode, a service failure falls back to a saved response marked `saved`.
- What the real router did on the 5 transcripts, from those recordings:
  - Viterbi split sinusitis into S for lines 0 to 7 and P for lines 8 to 15. It put diabetes all in A and the other three all in S.
  - Greedy put 2 sinusitis lines in P and 1 diabetes line in A, and everything else in S.
  - This matches the CS221 finding that routing is S-dominated.
  - FLAN-T5's sinusitis S section invented "a 74-year-old male". So the agent extracts only from transcript quotes, and the SOAP draft is for staff reference only.
- **CL-32.** `agent.py` runs a manual Claude tool loop, capped at 10 tool calls. The eight tools in `agent_tools.py` are plain functions.
  - `check_conflicts` is rule based: a drug started then stopped in the doctor's lines, duplicate drugs, missing dates and missing frequencies.
  - `rewrite_summary` reuses the summary service on item fields only, with up to 3 tries.
  - `propose_schedule` previews the reminder templates through the new `reminders.preview_schedule` and saves nothing.
  - Each call is saved to `AgentStep` as `running`, then updated with its status, summaries and duration. `GET /visits/{id}/events` streams the steps as server-sent events.
  - If the agent skips `verify_quotes`, the loop runs it anyway before saving.
  - The plan stays draft. Questions from `ask_staff` go to the new `StaffQuestion` table, and `approve_plan` now refuses while any question is unanswered. This only adds a check; the approval guard tests are unchanged and pass.
- **Mock replay is scripted, not recorded.** There is no `ANTHROPIC_API_KEY` on this machine, so no real Claude run exists yet. `scripts/record_agent_run.py --scripted` builds each file in `fixtures/agent_runs/` from the expected items, labeled `"source": "scripted"`. `--real` records real runs once a key is set. That is CL-40.
- **CL-36, started.** There are 5 synthetic transcripts in `fixtures/transcripts/` with `.expected.json` files: sinusitis with an undated follow-up, hearing loss, post-op tonsillectomy, diabetes labs, and conflicting instructions about cetirizine and ibuprofen.
- I ran the agent end to end on sinusitis with the live soapnote service, mock LLM and a scratch database:
  - The trace had 7 steps, and get_soap_draft took 4740 ms with FLAN-T5. All 5 quotes verified.
  - check_conflicts flagged the undated follow-up, and ask_staff left a question.
  - The summary reached grade 4.7 on the first try, and 16 reminders were previewed. The plan stayed draft.
- Checks:
  - `make test`: 107 passed, 39 of them new.
  - `make lint` is clean, `make phi-scan` passed on 189 files, and `make eval` in mock mode passed with 1.00 and 1.00.
  - `make e2e`: the alpha flow passed. I stopped the dev demo on 3010 first, because Next refuses a second dev server in the same folder.

## 2026-12-10 · Visit agent, phase 3: Visit page, review additions, reply triage

- **CL-33, Visit page** at `/visits/new`, with "New visit" in the nav.
  - Staff pick a patient, then either paste a transcript or click "Replay sample visit". Replay shows the sample line by line under a red "RECORDING" label, 380 ms per line, then starts the agent.
  - Each transcript line gets an S, O, A or P chip from the soapnote response.
  - "Compare Greedy vs Viterbi" adds a greedy column from the new `GET /visits/{id}/routing`. A ring marks each chip where Viterbi disagrees. On the sinusitis sample, 6 of 16 lines differ, from the saved responses.
  - The agent trace panel listens to the SSE stream. Each step shows its status, duration, input and result. It says whether the run is Claude live or a scripted replay.
- **CL-34, review page.** For plans made by the agent:
  - The left column shows the routed transcript with quoted lines highlighted, then the SOAP draft card. The card says the FLAN-T5 text may contain errors and that items come only from transcript quotes.
  - Each item has a "Line N" link that scrolls to and highlights its source line.
  - The agent's questions show on the review and summary pages with an answer box. "Approve and send" stays disabled until every question is answered, matching the server check.
- **CL-35, reply triage** in `services/triage.py`, wired into `POST /webhooks/sms`. Every non-DONE text is sorted into done, question, reschedule, warning_sign or other.
  - Warning signs are matched by a fixed word list before any model runs. Examples: fever, vision, headache, bleeding, dizzy, can't drink. A match creates a `StaffAlert`, flags the message and sends a fixed reply: the clinic will call, and call 911 in an emergency. No advice is sent. I dropped "blood" from the list so "blood test" does not raise an alert.
  - Questions get an answer only when they ask about timing and match an approved item. The answer is the item's own description, frequency and due date in a template. Any other question gets a fixed "we passed it to your care team" reply and stays flagged.
  - Reschedule requests are flagged and get a fixed reply.
  - In real mode, Claude sorts the categories other than warning signs. If the call fails, the rules decide.
  - Replies go through `send_plan_message`, so a patient with no approved plan gets no reply. The alert is still raised.
- The dashboard shows a red banner for each open alert, with the patient's text and a "Mark called" button that calls `POST /alerts/{id}/resolve`. The patient's row shows "⚠ Warning sign · call".
- Two older tests expected no reply to non-DONE texts. They now expect the fixed acknowledgement and still check that the message is flagged. James's seeded question now gets that acknowledgement too.
- `MessageLog` gained a `triage` column. Existing dev databases need `make seed`.
- **CL-37.** `frontend/e2e/visit_flow.spec.ts` passes. It replays the visit and the agent finishes with 7 steps. Staff answer the question, which enables approval. The clock advances 2 days, and the CT reminder appears on the phone. Then "I have a fever" gives the fixed reply and a red alert on the dashboard.
- The screenshots showed the trace card overflowing the page and the wrong nav item highlighted on agent plans. Both are fixed. The ask_staff step now reports "question 1 saved for staff about ..." instead of repeating the question.
- Checks: `make lint` clean, `make test` 124 passed, `make phi-scan` passed on 204 files, alpha `make e2e` passed, and the visit flow e2e passed.

## 2026-12-10 · Visit agent, phases 4 and 5: transcript eval, three-service dev, demo kit

- **CL-36.** `evals/run_transcript_eval.py` runs the visit agent on each of the 5 transcripts, using a throwaway SQLite file. It scores the drafted items with the same matching rule and targets as `run_eval.py`. `make eval-transcripts` runs it, and CI runs it in mock mode.
  - Mock mode run on 2026-12-10, with replay agent and saved soapnote responses: recall 1.00 and precision 1.00 on 22 items. 2 questions were raised, on sinusitis and the conflicting-instructions transcript, and every plan stayed draft.
  - This is a harness check only, because the scripted replays were built from the expected items.
  - Real mode: **pending**. No API key on this machine. Run `LLM_MODE=real make eval-transcripts` and log the numbers here. That is CL-40.
  - Added a test that the harness passes in mock mode and leaves every plan as a draft. `make test`: 125 passed.
- **CL-38.** `make dev` now starts soapnote from `SOAPNOTE_DIR`, default `~/soapnotegenerator`, on 8020. It starts the API on 8010 with `SOAP_MODE=real` and the app on 3010. Then `make health` waits for each `/health`, and for soapnote it also requires `"ok":true`, because that service answers 200 while models load. Checked: all three printed ok.
  - The default ports moved from 8000/3000 to 8010/3010. Port 8000 is used by another process on this machine. README and `.env.example` are updated.
  - New targets: `soapnote`, `health`, `eval-transcripts`, `e2e-visit`, `soap-record`. CI also runs the visit e2e test.
- **CL-39.** `docs/DEMO.md` has a 3-minute click-by-click script with lines to say, and a fallback table for a missing key, a down or slow soapnote service, port clashes and messy state. The five `visit_*.png` screenshots in `docs/screenshots/` come from the Playwright run, and I checked each one visually.
- Still open: CL-40, real recorded agent runs and real-mode eval numbers, needs `ANTHROPIC_API_KEY`.

## 2026-12-10 · Deploy prep: Postgres support and agent runs inside the request

- Zubin asked for two code changes before any Vercel deploy. Nothing was deployed.
- **Postgres.** `DATABASE_URL` may now point at Postgres:
  - `app/db.py` rewrites `postgres://` and `postgresql://` URLs to the psycopg 3 driver, which is now a dependency. It turns on `pool_pre_ping`, because hosted Postgres drops idle connections. SQLite stays the local default.
  - `Item.frequency`, `CarePlan.title` and `AgentStep.tool` are now `Text`. Postgres enforces `VARCHAR` lengths and SQLite never did, and these hold free text from Claude or staff.
  - `TEST_DATABASE_URL` runs the test suite against a Postgres database.
  - **Not yet run against a real Postgres.** The Docker daemon is off, and starting a local Postgres from a pip package was blocked by the permission check. Still to do: run `TEST_DATABASE_URL=postgresql://... make test` against a Neon branch or a local container.
- **Agent runs inside a request.** `POST /visits/transcript` now only queues the visit, with status `queued`. The first `GET /visits/{id}/events` claims the visit with one atomic `UPDATE ... WHERE status = 'queued'`, runs the agent in a worker thread and streams the steps until it finishes. Later streams on the same visit only watch.
  - This replaces the FastAPI background task, which a serverless host may stop after the response is sent.
  - The stream gives up after `AGENT_STREAM_TIMEOUT_S`, default 280 s, to stay under Vercel's 300 s function limit.
  - Known gap: if the browser disconnects mid-run on a serverless host, the visit can stay `running`. The page then asks staff to start the visit again.
- Tests: new checks that a visit stays queued until its stream opens, that only one caller can claim it, and that a second stream doesn't rerun it. `make test` 127 passed, `make lint` clean, `make eval-transcripts` PASS, and both e2e flows passed.

## 2026-12-10 · Procedures, do and don't items, and the SMS chatbot

- Tried the first real Claude run: the key works, but the account has no credits, and the API returned "credit balance is too low". The agent stopped cleanly and no fixture was overwritten. The demo is back in mock mode, and real runs stay pending.
- **CL-41, new item types.**
  - `procedure` is a booked surgery on its date, with reminders 7 days and 1 day before.
  - `instruction` is a do or don't, with reminders the day after approval and the day before it ends.
  - Neither counts as a task. The patient page shows them in "Your procedure" and "Do and don't".
  - A medicine that starts after surgery is now reminded from its start date. A stop instruction with a date gets one reminder that day.
  - Only the visit agent uses the new types. The note-extraction prompt is unchanged, because `fixtures/expected/012_ent_otitis_externa.json` leaves out "Keep ear dry, no swimming x 1 week". That label is for Zubin to decide.
  - New fixture `006_ent_septoplasty_preop` has 9 expected items, soapnote responses recorded from the live service and a scripted replay. The CS221 router put all 15 lines in S.
  - `make eval-transcripts` in mock mode: recall 1.00 and precision 1.00 on 31 items. This is a harness check only.
- **CL-42, chatbot.** `services/chatbot.py` with three levels in `services/triage.py`:
  - **Emergency:** warning words, matched by code, get a fixed "call 911 or go to the ER" reply and a red alert.
  - **Needs a visit:** words like "worse", matched by code, or Claude in real mode, get a fixed "call to schedule" reply and an amber alert. Claude can raise a text to this level, never lower it.
  - **Routine:** questions are answered from the approved plan.
  - In real mode Claude words the reply. Before sending, code checks that numbers, months and drug-like words come from the cited items, that words like "double", "stop" or "normal" appear only if the plan says them, and that the reply restates the items. A reply that fails falls back to quoted plan text. Mock mode uses only the quoting bot.
  - Outbound messages now record an `author`, and the simulated phone labels bot replies.
  - CLAUDE.md rule 4 now allows this one exception, approved by Zubin today.
  - A test caught "Can I fly next week?" matching "no swimming for 1 week" on the word "week". Time words are now ignored when matching.
- Checks: `make test` 155 passed, both e2e flows pass, and the visit flow now covers the chatbot and the amber alert. New screenshot `visit_phone_chat.png`; I checked it and `visit_alert.png` visually, plus a surgery patient page.
- Not yet tested against real Claude: the chatbot's real-mode replies and the agent extracting the new types. That is CL-43 and CL-40, both waiting on API credits.

## 2026-12-10 · CL-29: final report

- `docs/writeups/final_report.tex` and `.pdf` cover Part 1, business context, requirements, architecture, demo and agentic setup, and Part 2, the reflection.
- Marked Done at Zubin's request, with two parts of the task description not met:
  - No demo video was recorded. The report says so and points to `docs/DEMO.md` and the two Playwright flows.
  - Real-mode metrics are still pending, because the API account has no credits. Every real-mode row in the report says pending.
- The "Was it worth it?" paragraph was drafted from this log for Zubin to check and reword.
- The CI paragraph now says the repo was pushed to GitHub only at the end. No GitHub Actions run had happened when this was written.
