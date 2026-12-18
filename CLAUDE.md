# Claude Code Instructions

Claude Code must use [`AGENTS.md`](./AGENTS.md) as its primary context and master source of truth for all coding, architectural decisions, and repository standards.

👉 **Master Specification: [`AGENTS.md`](./AGENTS.md)**

### Quick Reference:
- **Project**: ValiantFlow Python Workflow Automation & Orchestration Platform (PyPI: `valiantflow`, release `0.1.0` pending)
- **Backend**: FastAPI, Typer, Rich, SQLAlchemy 2.0, Pydantic v2
- **Frontend**: React 19, TypeScript, Vite 8, Tailwind CSS 3.4
- **Databases**: Strict SQLite file isolation per environment (`valiant_{env}.db`)
- **Primary Commands**:
  - Run Server: `valiant serve --host 0.0.0.0 --port 8000` (or `valiantflow serve`)
  - CLI Run: `valiant run <workflow_name> --env dev` (or `valiantflow run ...`)
  - CLI Logs: `valiant logs <run_id> --env dev --follow`
  - Standalone Report: `valiant report <run_id> --env dev --output report.html --open` (Multi-tab self-contained HTML with dark/light mode, tabular search/sort, governance trail, and raw logs)
  - Tests: `pytest`
  - Frontend Build: `cd frontend && npm run build`
  - Frontend Lint: `cd frontend && npm run lint`
  - Scaffold Workflow: `valiant new <name> --style compact` (or `--style functional`)
- **Workflow Authoring**: Dual authoring modes supported:
  - **Modern Compact Class**: Type-annotated class attributes (Pydantic style), auto-inferred inputs, auto step ordering, and parameter injection.
  - **Functional Micro-Workflow**: Fluent syntax `wf = workflow("name")`, `@wf.step`, `@wf.approval` with auto result wrapping (Polars DataFrames, dicts, strings, booleans, None).
- **Dynamic Inputs & Shared Config**: `InputField` supports `searchable`, `options_source` (layered `ConfigStore`: `config/config.common.json` → `config/config.{env}.json` → `.valiant/config.{env}.json`, `/api/config`), `options_resolver`, `depends_on` cascading refresh, `advanced=True` collapsible sections, and `remember` (`localStorage`). `valiant init` scaffolds `config/` templates; `valiant upgrade` refreshes `.agents/skills/`, `.github/skills/`, and `.github/copilot-instructions.md` in client repos.
- **Run Artifacts**: Browse/preview individual files and download `.zip` bundles from `.valiant/artifacts/{env}/{run_id}/` via the **Artifacts** tab or `/api/runs/{run_id}/artifacts*`.
- **Desktop Automation**: Uses `context.exec` (streaming subprocess with Windows `shutil.which` support), `context.poll_until` (non-blocking async polling), per-run `.log` files at `.valiant/logs/{env}/{run_id}.log`, and built-in DevOps & portal tools (`GitHelper`, `MavenHelper`, `DockerHelper`, `BrowserHelper`, `CredentialHelper`).
- **Browser & Portal Automation**: Deterministic Playwright async helper (`src/valiantflow/tools/browser.py`) + OS credential store helper (`src/valiantflow/tools/credentials.py`, `keyring`). Supports 4 auth modes (`none`, `form`, `credential_manager` via `cmdkey /generic:<target> /user:<u> /pass:<p>` + `credential_target`, and `sso` via `channel="msedge"`/`"chrome"`), persisted `storage_state` session reuse (`.valiant/auth/{portal}.json`), downloads to `.valiant/artifacts/{env}/{run_id}/`, and automatic screenshot + trace capture on failure. Prerequisite: `playwright install chromium`. Reference templates: `portal_log_download` and `credential_setup`.
- **Reports & Governance**: Self-contained 5-tab HTML reports (`Overview`, `Step Breakdown`, `Tabular Datasets`, `Governance Trail`, `Logs & Context`) with zero external CDNs, theme toggle, and print-to-PDF.
- **PR-Only Contribution Policy**: Direct pushes to `main` are strictly prohibited. All go-forward changes must be committed on a feature/bugfix branch and submitted via GitHub Pull Request (`gh pr create`).
- **Safety & QA**: Adhere strictly to the **Mandatory Testing & Quality Assurance Checklist** and **Safety & Boundaries ("Never Do" List)** in [`AGENTS.md`](./AGENTS.md). All PRs/features require 100% test pass rate, clean builds, zero Pandas, and visual snapshot reviews.
