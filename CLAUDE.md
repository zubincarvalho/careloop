# CareLoop

CareLoop turns a physician's visit note into a staff-approved care plan, sends the patient a plain-language summary and timed SMS reminders, and gives the clinic a dashboard of overdue items. This is Zubin Carvalho's CS146S Autumn 2026 final project. The course writeups are in `docs/writeups/`: proposal, technical spec and alpha release draft, as .tex and .pdf. Read the spec before making architectural decisions. The course guidelines for each writeup are in `docs/course/`. The UI target is in `docs/design/`: `mockups.html` and six rendered screens in `docs/design/screenshots/`. Match their layout, content and color scheme.

## Hard rules

1. **Synthetic data only.** Never read, request, generate from, or commit real patient data. All notes live in `fixtures/` and are invented. Fake phone numbers use the `+1555010xxxx` range only. Fake emails use `@example.com` only.
2. **Nothing reaches a patient without staff approval.** Any code path that sends or shows patient-facing text must check `plan.status == "approved"`. There is a test for this; never weaken it.
3. **Do not edit `fixtures/expected/`** to make the eval pass. If a label looks wrong, stop and tell Zubin.
4. **Reminder text is templated, never LLM-generated.** Reminders, escalation replies and every other fixed message are templates. The one exception is the SMS chatbot's answer to a routine question: Claude may word it, but only from the approved plan, and code checks it against the cited plan items before it is sent, falling back to quoted plan text. Serious texts never reach the chatbot. The LLM callers are extraction, summary, the visit agent, reply triage and the chatbot. Approved by Zubin on 2026-12-10.
5. Keep code simple and readable. No premature abstraction, no clever optimizations.
6. After finishing each task in `BACKLOG.md`, update its status there and append a short entry to `DEVLOG.md`.

## Repo layout

```
careloop/
  CLAUDE.md                 this file
  BACKLOG.md                task backlog, source of truth for status
  DEVLOG.md                 running log of what happened each session
  README.md                 setup and run instructions for humans
  Makefile                  dev, test, eval, lint, seed, phi-scan
  .env.example
  .github/workflows/ci.yml  lint, test, phi-scan, eval
  backend/
    pyproject.toml
    app/
      main.py               FastAPI app, CORS, router registration
      config.py             settings from env
      db.py                 SQLAlchemy engine and session
      models.py             ORM tables
      schemas.py            Pydantic request and response models
      routers/
        notes.py            POST /notes, POST /notes/{id}/extract
        items.py            PATCH /items/{id}
        plans.py            GET /plans/{id}, POST /plans/{id}/summary, POST /plans/{id}/approve
        patient.py          GET /p/{token}, POST /p/{token}/items/{id}/done
        sms.py              POST /webhooks/sms, GET /dev/outbox
        dashboard.py        GET /dashboard
        dev.py              POST /dev/run-reminders, POST /dev/reset
      services/
        llm.py              Anthropic client wrapper with real and mock modes
        extraction.py       note text to draft items
        summary.py          approved items to plain-language summary
        readability.py      Flesch-Kincaid grade
        reminders.py        build schedule, find due reminders
        sms.py              SmsSender interface, FakeSmsSender, TwilioSmsSender stub
      prompts/
        extraction.md
        summary.md
    tests/
  frontend/                 Next.js app router, TypeScript, Tailwind, shadcn/ui
    app/
      page.tsx              clinic dashboard
      notes/new/page.tsx    paste a note, pick a patient
      plans/[id]/page.tsx   review items, edit, generate summary, approve
      p/[token]/page.tsx    patient view, mobile width
      dev/phone/page.tsx    simulated phone showing outbox, reply box
    lib/api.ts
  fixtures/
    notes/                  001_ent_sinusitis.txt ...
    expected/               001_ent_sinusitis.json ...
  evals/
    run_eval.py
  scripts/
    phi_scan.py
    seed.py
    create_issues.sh
  docs/
    writeups/               proposal, spec, alpha_release as .tex and .pdf
    course/                 CS146S guideline PDFs
    design/                 mockups.html and screenshots/ of the six target screens
    screenshots/            real screenshots of the running app, made by Playwright
```

## Stack

- Backend: Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2, `anthropic` SDK, `textstat`, `rapidfuzz`, pytest, Ruff.
- Frontend: Next.js with app router, TypeScript, Tailwind, shadcn/ui, ESLint, Playwright.
- Database: SQLite file for the alpha via SQLAlchemy so switching to Postgres later is a connection string change.
- SMS: `FakeSmsSender` writes to a `message_log` table for the alpha. Twilio is a stub behind the same interface.
- Auth: none for the alpha. A hardcoded staff user `staff-demo`. Clerk is a backlog item.

## Data model

- `Patient`: id, display_name, phone
- `Note`: id, patient_id, text, created_at
- `CarePlan`: id, note_id, status `draft` or `approved`, summary_text, summary_grade, approved_by, approved_at, patient_token
- `Item`: id, plan_id, type, description, due_date, frequency, source_quote, status `pending` or `done`, completed_at
- `Reminder`: id, item_id, send_at, sent_at, body
- `MessageLog`: id, patient_id, direction `out` or `in`, body, created_at

Item `type` is one of `medication`, `test`, `referral`, `follow_up`, `warning_sign`, `procedure`, `instruction`. Only the first four are tasks the patient marks done. A `procedure` is a booked surgery or procedure on its `due_date`. An `instruction` is a do or don't, with `due_date` as the day it ends or applies. Note extraction still uses only the first five types; the visit agent uses all seven.

## LLM services

`services/llm.py` reads `LLM_MODE` from env.

- `real`: calls the Anthropic API with `CARELOOP_MODEL`. Extraction uses tool calling with a JSON schema matching the `ExtractedItem` Pydantic model. Validate the output; on validation failure retry once, then return an error.
- `mock`: returns the matching file from `fixtures/expected/` by note filename or text hash. Tests and CI use mock mode so they run offline and free.

Every extracted item must include `source_quote`, an exact substring of the note. Drop items whose quote is not found in the note and log a warning.

Summary generation only receives approved items, never the raw note. Target grade 6 or lower; compute the grade with `textstat` and return it with the summary.

## Fixtures and eval

Each fixture is a pair: `fixtures/notes/NNN_slug.txt` and `fixtures/expected/NNN_slug.json`, where the JSON is a list of `{type, description, due_in_days, frequency}`.

Alpha target is 12 fixtures; final target is about 40. Cover ENT, primary care, cardiology follow-up, and edge cases: no follow-up at all, conflicting instructions, a medication being stopped, and vague timing like "in a few weeks".

`evals/run_eval.py` runs extraction on every fixture and matches predicted items to expected items. A match requires the same `type` and `rapidfuzz.fuzz.token_set_ratio` of at least 70 on description. It prints recall and precision overall and per type, writes `evals/results.json`, and exits nonzero if recall is below 0.95 or precision below 0.90. In mock mode it should score 1.0 as a harness check; real-mode results are what go in the writeup.

Example fixture pair:

```
fixtures/notes/001_ent_sinusitis.txt
Pt seen for chronic rhinosinusitis, sx x 4 months. Start fluticasone 50 mcg
2 sprays each nostril BID. Saline rinse daily. Order CT sinus without
contrast, to be completed within 2 weeks. RTC 6 weeks to review CT.
Return sooner or go to ED for fever over 102, vision changes, or severe
headache.
```

```json
[
  {"type": "medication", "description": "fluticasone 2 sprays each nostril twice daily", "due_in_days": 0, "frequency": "twice daily"},
  {"type": "medication", "description": "saline nasal rinse daily", "due_in_days": 0, "frequency": "daily"},
  {"type": "test", "description": "CT sinus without contrast", "due_in_days": 14, "frequency": null},
  {"type": "follow_up", "description": "return visit to review CT", "due_in_days": 42, "frequency": null},
  {"type": "warning_sign", "description": "fever over 102, vision changes, or severe headache", "due_in_days": null, "frequency": null}
]
```

## Reminders

On approve, create reminders from fixed templates:

- medication: daily at 9am for 7 days, "Reminder from your care team: {description}. Reply DONE when finished for today."
- test or referral: 2 days after approval, then 2 days before due date, "Time to schedule your {description}. Reply DONE once it is booked."
- follow_up: 7 days before due date.
- warning_sign: no reminder; shown in the summary only.
- medication with a later start, such as after surgery: daily reminders start on its `due_date`. A medication with no frequency but a date, such as "stop aspirin 7 days before surgery", gets one reminder that day.
- procedure: 7 days and 1 day before, "Reminder from your care team: your {description} is on {date}. Text us here if you have questions."
- instruction: the day after approval, then the day before its `due_date`, or 3 days after approval if it has none. "Reminder from your care team: {description}. Text us here if you have questions."

`POST /dev/run-reminders` takes an optional `now` timestamp, sends every reminder with `send_at <= now` through the SMS sender, and marks overdue items. This lets the demo fast-forward time.

Inbound SMS: `DONE` marks the oldest pending non-medication item done, or the latest medication reminder done. Other texts go through three levels, in `services/triage.py`:

1. **Emergency.** Warning-sign words, matched by code before any model. Fixed "call 911 or go to the ER, the clinic will call you" reply and a red dashboard alert.
2. **Needs a visit.** Words like "worse" or "infected", matched by code, or Claude's call in real mode. Fixed "call the office to schedule an appointment, or keep texting us" reply and an amber alert. Claude can raise a text to this level but never lower it.
3. **Routine.** Reschedule requests get a fixed reply and a staff flag. Questions go to the chatbot in `services/chatbot.py`, which answers only from the approved plan. If the plan doesn't answer it, the patient gets a fixed "passed to your care team" reply and the text is flagged. The patient can keep texting the chatbot after an escalation.

Outbound messages record their `author`: `template`, `bot_rules` for plan text quoted by code, or `bot_claude` for a Claude reply that passed the grounding check.

## Commands

```
make setup      install backend and frontend deps
make dev        run backend on :8000 and frontend on :3000
make seed       reset the SQLite db and load 3 demo patients from fixtures
make test       pytest in mock mode
make eval       run evals/run_eval.py, LLM_MODE from env
make lint       ruff and eslint
make phi-scan   scripts/phi_scan.py over the repo
```

## CI

`.github/workflows/ci.yml` runs on every push and PR: `make lint`, `make test`, `make phi-scan`, and `make eval` in mock mode. A second job runs `make eval` in real mode when the `ANTHROPIC_API_KEY` secret is present and posts the score as a job summary.

`scripts/phi_scan.py` fails if it finds phone numbers outside `+1555010xxxx`, emails outside `example.com`, or anything shaped like a date of birth or SSN outside `fixtures/` allowlisted values.

## Milestones

Build in the order of `BACKLOG.md`: Alpha CL-01 to CL-16, then Beta CL-17 to CL-23, then Final CL-24 to CL-29. Do not start a milestone until every High priority task in the previous one is Done and `make test` passes.

**Alpha is done when this demo flow works end to end** after `make seed`:

1. Staff pastes the sinusitis note.
2. Extraction returns items with source quotes.
3. Staff edits one item and approves.
4. The summary shows with its reading grade.
5. The patient view loads from the token link.
6. The dev clock advances 2 days and the CT reminder appears on the simulated phone.
7. The patient replies DONE and the dashboard updates.
8. The clock advances past a due date and an overdue flag appears.

Write a Playwright test, `frontend/e2e/demo_flow.spec.ts`, that runs this flow, and keep it passing from then on.

**Screenshots.** When the alpha flow works, capture real screenshots with Playwright into `docs/screenshots/`, using the same six file names as `docs/design/screenshots/`. Compare each screen against its mockup and fix obvious layout gaps.

**Writeups.** `docs/writeups/alpha_release.tex` currently shows the design mockups. Once real screenshots exist, update it:

- point the figure at the real screenshots
- mark each feature Functional, Placeholder or Not Started based on what actually works
- add real eval numbers, or say none were run
- keep the reflection section for Zubin to write, drafting only from `DEVLOG.md` if asked

Compile with pdflatex and check the PDF visually. Do the same for any later writeup Zubin asks for.

## Integration: soapnote service and visit agent

CareLoop also takes a visit conversation instead of a finished note. The pipeline is: synthetic transcript, then the soapnote service, then the visit agent, then a draft plan with an agent trace, then staff approval, then reminders as before.

- **soapnote service.** It lives in the separate `~/soapnotegenerator` repo, Zubin's CS221 project. It routes each transcript line to S, O, A or P and can draft SOAP text with FLAN-T5. CareLoop reaches it over HTTP only, at `SOAPNOTE_URL`, default `http://localhost:8020`, and never imports its code or torch. The schema is in `docs/soapnote_api.md`. In that repo, only add files: never change `src/`, routing, evaluation, `results/` or saved metrics, because the CS221 report cites them.
- **soap_client.** `backend/app/services/soap_client.py`. `SOAP_MODE=mock`, the default and what tests and CI use, returns saved responses from `fixtures/soap_responses/`. Those files were recorded once from the real service with `scripts/record_soap_responses.py`. `SOAP_MODE=real` calls the service. If the service is down, it falls back to a saved response for the same request and marks it `saved`.
- **Visit agent.** `backend/app/services/agent.py` runs a Claude tool-use loop capped at 10 tool calls. The tools are plain functions in `agent_tools.py`: get_soap_draft, extract_items, verify_quotes, check_conflicts, score_readability, rewrite_summary, propose_schedule and ask_staff. Claude only picks the next tool and proposes items. The checks are code.
  - Quotes are always verified before a draft is saved, even if the agent skips the step.
  - Every tool call is saved to `AgentStep` and streamed at `GET /visits/{id}/events`.
  - With `LLM_MODE=mock`, the agent replays `fixtures/agent_runs/`. A file with `"source": "scripted"` is a fixed sequence built from the expected items, not Claude output. Replace it with `scripts/record_agent_run.py --real` once an API key is available.
- **The agent only drafts.** Plans it writes stay `draft`. Its questions go to `StaffQuestion`, and approval is refused until every question is answered. The approval guard test still applies.
- **LLM callers.** The visit agent, reply triage and the SMS chatbot call Claude, alongside extraction and summary. Only the chatbot writes SMS text, under the limits in rule 4. Every other outbound message is a fixed template, plus text from the approved plan.
- **Transcripts.** `fixtures/transcripts/NNN_slug.txt` uses `Doctor:` and `Patient:` lines. Each has a `NNN_slug.expected.json` in the same format as `fixtures/expected/`.

## Writing style for docs

Concise and direct. No em dashes. Avoid parentheses in prose. No filler. Undergraduate-natural tone.
