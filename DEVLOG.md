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
