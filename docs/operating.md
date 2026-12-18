# Operating ValiantFlow

Operate ValiantFlow from the terminal (`valiant` / `valiantflow`), the web dashboard, or automated triggers.

## CLI Reference

| Command | Purpose | Key Options |
| :--- | :--- | :--- |
| `valiant init` | Scaffold `workflows/`, `config/`, `.env`, and bundled AI skills. | `--dir`, `--style compact\|functional`, `--skills/--no-skills` |
| `valiant serve` | Start the FastAPI backend and React dashboard. | `--host`, `--port`, `--strict-port`, `--dir`, `--no-defaults`, `--api-only`, `--reload` |
| `valiant list` | List discovered custom and built-in workflows. | `--dir`, `--defaults/--no-defaults` |
| `valiant run <id>` | Execute a workflow in the terminal and record the run. | `--env`, `--set key=value` (repeatable), `--output rich\|json`, `--non-interactive`, `--dir` |
| `valiant runs` | Show recent run history from the environment database. | `--env`, `--limit`, `--workflow` |
| `valiant logs <run_id>` | View or tail the raw execution log file. | `--env`, `--tail N`, `--follow` |
| `valiant report <run_id>` | Generate a self-contained 5-tab HTML audit report. | `--env`, `--output path.html`, `--open` |
| `valiant new <name>` | Scaffold a new workflow file in `workflows/`. | `--dir`, `--style compact\|functional\|standard` |
| `valiant skills <subcmd>` | List, inspect, or install bundled AI agent skills. | `list`, `show <name>`, `install [--global] [--claude] [--copilot] [--all-agents]` |
| `valiant upgrade` | Refresh bundled skills and `.github/copilot-instructions.md` without touching workflows or `.env`. | `--dir`, `--all-agents` |
| `valiant credentials <subcmd>` | Manage OS credential store entries. | `list`, `set <target> -u <user> [-p <pass>]`, `check <target>`, `delete <target>` |

### Common CLI Examples

```bash
# Run a workflow in UAT with JSON output for CI pipelines
valiant run release_check --env uat --set service=billing-api --non-interactive --output json

# Stream live raw logs for an active run
valiant logs run_abc123 --env dev --follow

# Export an offline HTML report and open it in the browser
valiant report run_abc123 --env prod --output release-audit.html --open
```

## Environments

ValiantFlow partitions state into isolated SQLite databases per environment (`dev`, `uat`, `prod` by default):

- `valiant_dev.db`, `valiant_uat.db`, `valiant_prod.db`
- Per-run logs: `.valiant/logs/{env}/{run_id}.log`
- Per-run artifacts: `.valiant/artifacts/{env}/{run_id}/`

Customize allowed environments with `VALIANT_ALLOWED_ENVS` (comma-separated, e.g. `dev,staging,prod`). Any environment containing `prod` enables production confirmation guardrails. See [Security](security.md#production-guardrails).

## Workflow Catalog

The dashboard catalog supports:

- **Grid/List layouts**: switch between compact cards and a table-style list.
- **Pinned workflows**: pin frequently used workflows for faster scanning.
- **Last-run status**: inspect the most recent run outcome without opening run history.
- **Default-template filtering**: hide built-in templates to focus on custom project workflows.

Catalog layout, pinned workflow IDs, and template-filter preference are stored in browser
`localStorage`; they do not affect workflow discovery or server state.

## Schedules & Webhooks

ValiantFlow runs an in-process `AsyncScheduler` alongside `valiant serve` — no external broker (Celery or Redis) is required.

- **Cron Schedules**: Create, toggle, validate (`POST /api/schedules/validate-cron`), and trigger 5-field UTC cron schedules from the **Automation** view or `/api/schedules`. The **Schedule Workflow** modal provides a human-first **Daily / Interval / Weekly / Custom Cron** cadence picker (converting local time to UTC cron), schema-driven `DynamicInputForm` inputs with an **Edit as JSON** toggle, and 1-click scheduling directly from **Run History**, **Run Details**, **Live Run**, or the **Workflow Launch** modal (with masked secrets automatically cleared).
- **Inbound Webhooks**: Register webhook endpoints with a unique path token, optional parameter mapping, and an optional shared secret (`X-Valiant-Secret`). Inbound calls to `POST /api/webhooks/{token}` verify the secret in constant time, return `202 Accepted` immediately, and dispatch the workflow asynchronously.

## Credentials

ValiantFlow integrates directly with your operating system's native credential store via `keyring` (Windows Credential Manager, macOS Keychain, or Linux Secret Service) so passwords never live in `.env` files or workflow source code.

Manage credentials through three surfaces:

1. **CLI**:
   ```bash
   valiant credentials set billing-portal --username svc-bot
   valiant credentials check billing-portal
   valiant credentials list
   valiant credentials delete billing-portal
   ```
2. **REST API**: `GET /api/credentials`, `POST /api/credentials`, `POST /api/credentials/{target}/check`, `DELETE /api/credentials/{target}`.
3. **Web UI**: Open the **Credentials** manager in the dashboard to add, verify, or remove targets.

Retrieve credentials inside a workflow with `CredentialHelper`:

```python
from valiantflow import CredentialHelper

username, password = CredentialHelper.get_credential("billing-portal")
ctx.set("portal_password", password, sensitive=True)
```

## Run Artifacts & HTML Reports

Any files written by a step (downloaded portal files, Playwright failure screenshots/traces, or Parquet datasets) are stored under `.valiant/artifacts/{env}/{run_id}/`.

- **Artifacts Viewer**: Inspect files and preview text/image outputs in the run's **Artifacts** tab in the dashboard.
- **Individual & ZIP Downloads**: Download a single file via `GET /api/runs/{run_id}/artifacts/file?path=...` or bundle the entire run directory as a ZIP archive via `GET /api/runs/{run_id}/artifacts/zip`.
- **Standalone HTML Reports**: Generate an offline, zero-CDN 5-tab report (Overview, Step Breakdown, Polars Tabular Datasets, Governance Audit Trail, Raw Logs & Masked Context) with `valiant report <run_id>` or `GET /api/runs/{run_id}/report/html`.

## Human-in-the-Loop Approvals

Steps declared with `@wf.approval(...)` or `@step(requires_approval=True, approval_prompt="...")` pause execution before running and transition the run to `waiting_approval`:

- Operators approve or reject directly in the Web UI or via `POST /api/runs/{run_id}/steps/{step_name}/approve` and `.../reject`.
- Both decisions record the operator identity, timestamp, and justification notes in the run's governance audit trail.
- Rejecting a step halts downstream execution and marks the step `rejected`.
