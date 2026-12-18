---
name: operating-valiant
description: Operating, running, debugging, scheduling, and reporting ValiantFlow workflows via CLI and REST API
---

# Operating ValiantFlow Guide

Use this skill when running, inspecting, debugging, scheduling, or auditing workflows in a project powered by **ValiantFlow** (`valiant` / `valiantflow`).

---

## 1. CLI Quick Reference

```bash
# Discover workflows in ./workflows (use --no-defaults to hide built-in templates)
valiant list
valiant list --dir ./workflows --no-defaults

# Execute a workflow in an isolated environment (dev, uat, prod)
valiant run <workflow_id> --env dev --set batch_id=BATCH-42 --set dry_run=false

# Launch the FastAPI + React Operations Dashboard (auto-selects free port if 8000 is busy)
valiant serve --host 127.0.0.1 --port 8000

# Inspect run history, stream raw logs, or generate an offline HTML audit report
valiant runs --env dev --limit 10
valiant logs <run_id> --env dev --follow
valiant report <run_id> --env dev --output report.html --open

# Scaffold a new workflow (single-file or multi-file package) or manage AI agent skills
valiant new my_pipeline --style compact
valiant new complex_pipeline --style package
valiant skills list
valiant skills install
# Windows / global user-level skills install:
#   POSIX:   ~/.agents/skills/
#   Windows: %USERPROFILE%\.agents\skills\
valiant skills install --global
# Refresh bundled skills & .github/copilot-instructions.md after `pip install -U valiantflow`
valiant upgrade

# Manage OS-native credentials (Windows Credential Manager / macOS Keychain / Secret Service)
valiant credentials list
valiant credentials set <target> --username <user>
valiant credentials check <target>
valiant credentials delete <target>
```

> **Windows Compatibility:** ValiantFlow resolves binaries via `shutil.which` (e.g. `mvn.cmd`, `npm.cmd`), terminates process trees via `taskkill /F /T` on Windows (`os.killpg` on POSIX), and reads/writes all workflow logs, reports, and skills as UTF-8. In PowerShell, set environment variables with `$env:VALIANT_ENV="dev"`.

---

## 2. Environments, Auth & Production Guardrails

- **Isolated Databases & Base Home:** `dev`, `uat`, and `prod` persist separately in `.valiant/valiant_dev.db`, `.valiant/valiant_uat.db`, and `.valiant/valiant_prod.db` (base runtime directory configurable via `VALIANT_HOME`, or DB-only via `VALIANT_DATA_DIR`).
- **API Environment Header:** Pass `X-Valiant-Env: dev|uat|prod` on REST calls.
- **Production Guardrails:**
  - When `VALIANT_AUTH_ENABLED=true` (default), `prod` triggers, resumes, approvals, cancellations, deletions, schedules, and webhooks require an authenticated `operator` or `admin` session (`/api/auth/login` or `Authorization: Bearer <token>`).
  - Run triggers/resumes in `prod` also require explicit confirmation (`confirm_prod: true` or `X-Valiant-Confirm-Prod: true`).

---

## 3. Key REST Endpoints

| Action | Method & Path |
| :--- | :--- |
| List workflows | `GET /api/workflows?include_defaults=true` |
| Trigger run | `POST /api/runs` |
| List / inspect runs | `GET /api/runs?env=dev&limit=50`, `GET /api/runs/{run_id}?env=dev` |
| Approve / reject step | `POST /api/runs/{run_id}/steps/{step_name}/approve`, `.../reject` |
| Resume failed run | `POST /api/runs/{run_id}/resume` |
| Compare two runs | `GET /api/runs/compare/diff?run_a=...&run_b=...&env_a=dev&env_b=uat` |
| Standalone HTML report | `GET /api/runs/{run_id}/report/html?env=dev&download=false` |
| Query Polars artifact | `GET /api/runs/{run_id}/steps/{step_name}/tabular/data?env=dev` |
| Live WebSocket stream | `WS /api/ws/runs/{run_id}` |
| Schedules & Webhooks | `GET/POST /api/schedules`, `GET/POST /api/webhooks`, `POST /api/webhooks/{token}` |

> **UI Scheduling Tip:** Operators can schedule any workflow directly from **Run History**, **Run Details**, a finished **Live Run**, or the **Workflow Launch** modal (`Schedule...`), using the **Daily / Interval / Weekly / Custom Cron** cadence picker (local time → UTC cron) and schema-driven `DynamicInputForm` inputs.

## 4. Workflow Catalog

- Switch the dashboard catalog between **Grid** and **List** layouts.
- Pin frequently used workflows to keep them easy to find.
- Use the workflow card or row to inspect its latest run status.
- Hide built-in templates when focusing on custom project workflows.
- Layout, pins, and template-filter preferences are browser-local; workflow discovery and server state are unchanged.
