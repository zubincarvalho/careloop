# DEVLOG

## 2026-12-09 · CL-01 Repo scaffold

- `careloop/` was not its own git repo: the enclosing repo is rooted at the home directory. Ran `git init` inside `careloop/` so task commits stay in the project.
- Backend: FastAPI app with `/health`, settings from env, SQLAlchemy engine on SQLite. `uv` project at `backend/pyproject.toml`, Python 3.12.
- Frontend: Next.js 16.5 app router, TypeScript, Tailwind v4, ESLint. shadcn/ui-style `Button`, `Card` and `Badge` written by hand in `components/ui/` with `class-variance-authority`, since `shadcn init` is interactive. Colors are copied from `docs/design/mockups.html`. Removed the template's `cacheComponents` and `partialPrefetching` flags because every page reads live API data on the client.
- Makefile targets: setup, dev, seed, test, eval, lint, phi-scan, e2e, screenshots. Ports are overridable with `BACKEND_PORT` and `FRONTEND_PORT` because port 8000 was already taken on this machine.
- `scripts/create_issues.sh` written. Not run: the `gh` CLI is not installed and the repo has no GitHub remote yet.
- Checks: `pytest` 1 passed. `make dev BACKEND_PORT=8010 FRONTEND_PORT=3010` served `/health` and the dashboard page.
