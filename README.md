# CareLoop

CareLoop turns a physician's visit note into a staff-approved care plan. It sends the patient a plain-language summary and timed reminders, and gives the clinic a dashboard of overdue items. CS146S Autumn 2026 final project. Synthetic data only.

## Setup

Needs Python 3.12 with `uv`, and Node 20 or newer.

```
cp .env.example .env      # add ANTHROPIC_API_KEY and set LLM_MODE=real to use Claude
make setup                # backend and frontend deps, Playwright browser, git hooks
make seed                 # reset the SQLite db and load 3 demo patients
make dev                  # soapnote on :8020, backend on :8010, frontend on :3010
```

Ports can be changed, for example `make dev BACKEND_PORT=8011 FRONTEND_PORT=3011`. The visit demo is at `/visits/new`; see `docs/DEMO.md`.

## Commands

| Command | What it does |
|---|---|
| `make test` | pytest in mock mode, offline |
| `make eval` | extraction eval over `fixtures/`, mode from `LLM_MODE` |
| `make lint` | Ruff and ESLint |
| `make phi-scan` | fails on phone numbers, emails, DOBs or SSNs outside the synthetic allowlist |
| `make e2e` | Playwright run of the 8-step alpha demo flow |
| `make screenshots` | Playwright screenshots into `docs/screenshots/` |

## Demo flow

1. Open the dashboard, go to **New note**, pick Maria Lopez and load the sinusitis sample note.
2. Review the extracted items and their source quotes, edit one, then **Generate summary**.
3. **Approve and send**. Open the patient link.
4. On the dashboard, **Advance 2 days**. The CT reminder shows up on **Messages**, the simulated phone.
5. Reply `DONE` from the phone. Keep advancing the clock until an overdue flag appears.

## Repo map

See `CLAUDE.md` for the layout, data model and rules, `BACKLOG.md` for task status and `DEVLOG.md` for what happened each session.
