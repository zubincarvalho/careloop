# CareLoop

CareLoop turns a physician's visit note into a staff-approved care plan. It sends the patient a plain-language summary and timed reminders, and gives the clinic a dashboard of overdue items. This is a CS146S Autumn 2026 final project, built with synthetic data only.

## Start here

1. Create an empty GitHub repo called `careloop` and clone it.
2. Copy everything from this folder into the repo root and commit it.
3. Copy `.env.example` to `.env` once it exists, and add `ANTHROPIC_API_KEY`. Without a key the app runs in mock mode.
4. Run `gh auth refresh -s project` if you want the backlog synced to a GitHub Projects board.
5. Open the folder in VS Code, start Claude Code, and paste the contents of `KICKOFF_PROMPT.md`.

## What's in here

| Path | Purpose |
|---|---|
| `CLAUDE.md` | Project context, hard rules, architecture and milestones for Claude Code |
| `BACKLOG.md` | 29 tasks across Alpha, Beta and Final, the source of truth for status |
| `DEVLOG.md` | Running log Claude Code appends to after each task |
| `KICKOFF_PROMPT.md` | The first message to paste into Claude Code |
| `docs/writeups/` | Proposal, technical spec and alpha release, .tex and .pdf |
| `docs/course/` | CS146S guideline PDFs for each writeup |
| `docs/design/` | UI mockups as HTML and six rendered target screens |
