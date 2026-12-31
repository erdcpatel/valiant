# Usage Guide

This guide covers ValiantFlow's CLI, project layout, workflow authoring patterns, AI agent skills, security configuration, and REST API overview.

For deep dives on individual subsystems, see:
- [Authoring Workflows](authoring.md)
- [Dynamic Inputs & ConfigStore](inputs-and-config.md)
- [Operating ValiantFlow](operating.md)
- [API Reference](api.md)
- [AI Agents & Skills](ai-agents.md)
- [Security & Guardrails](security.md)

---

## Key Capabilities

- **Modern Unified Stack**: FastAPI backend, environment-partitioned SQLite audit persistence (`DEV`, `UAT`, `PROD`), and a React 19 + Tailwind CSS dashboard with PWA install support.
- **Parallel & Dependent Steps**: Run tasks concurrently (`parallel_group`), chain dependencies (`requires`), set timeouts, and configure auto-retries.
- **Live Data Lineage & Context Diff**: Step-level mutation tracking (added, modified, deleted, read) with upstream producers and downstream consumers.
- **Side-by-Side Run Comparator**: Compare baseline vs target runs across environments for latency drift, step regressions, and context diffs.
- **Scheduled Crons & Inbound Webhooks**: In-process `AsyncScheduler` (`croniter`) with Daily/Interval/Weekly/Custom cadences, edit/pause controls, 1-click scheduling from Run History, and authenticated HTTP webhooks (`X-Valiant-Secret`).
- **Human-in-the-Loop Breakpoints**: Pause sensitive runs before execution with approval/rejection audit trails.
- **Desktop Local DevOps Automation**: Async subprocess execution via `context.exec(...)` with live WebSocket log streaming, cross-platform binary resolution (`shutil.which`), process tree cancellation, and `context.poll_until(...)`.
- **Browser & Portal Automation**: Deterministic Playwright async (`BrowserHelper`) with OS-native credential retrieval (`CredentialHelper` via `keyring`), SSO support, session reuse, downloads, and automatic failure screenshots/traces.
- **First-Class Tabular Data (Polars Exclusively)**: Dual-tier architecture (compact UI preview + Parquet artifact caching), fast lazy search/sort/pagination, column selector, fullscreen viewer, and CSV/Parquet/JSON export.
- **Standalone Multi-Tab HTML Reports**: Offline-ready, self-contained HTML reports with 5 interactive tabs, dark/light mode, client-side search/sort, governance seal, raw logs, and print-to-PDF.
- **Dedicated Per-Run File Logging**: Untruncated raw logs at `.valiant/logs/{env}/{run_id}.log` accessible from CLI, API, and UI.
- **Built-in DevOps Helpers**: `GitHelper`, `MavenHelper`, `DockerHelper`, `BrowserHelper`, and `CredentialHelper`.
- **Workflow Catalog & Template Filtering**: Grid/List views, pin favorites, last-run status, and persistent Hide/Show Default Templates toggle.
- **Dynamic Inputs & Layered Config**: Searchable/cascading dropdowns (`options_source`, `options_resolver`, `depends_on`), collapsible `advanced=True` sections, browser `localStorage` input memory, and `ConfigStore` (`config/config.common.json` → `config/config.{env}.json` → `.valiant/config.{env}.json`).
- **Secret Masking**: Automated redaction of passwords, API tokens, and credentials in DB history, diffs, reports, and API responses.

---

## Terminal CLI Reference

```bash
# 1. Initialize a new project directory with workflows/, shared/, config/, and starter template
valiant init

# 2. List discovered workflows (optionally pointing to a custom dir or file)
valiant list
valiant list --dir ./my_workflows --no-defaults

# 3. Run a workflow with parameters in a specific environment
valiant run starter_workflow --env dev --set greeting_target="Engineering"
valiant run custom_flow --dir ./my_workflows/custom_flow.py

# 4. View persistent run history per environment
valiant runs --env dev --limit 10

# 5. Stream or tail dedicated per-run execution logs
valiant logs <run_id> --env dev --follow

# 6. Generate standalone self-contained HTML audit report
valiant report <run_id> --env dev --output report.html --open

# 7. Scaffold a new workflow (single file or multi-file package)
valiant new my_automation --style compact
valiant new customer_sync --style package

# 8. Manage OS Credential Store entries
valiant credentials list
valiant credentials set my_portal --user operator
valiant credentials delete my_portal

# 9. Manage bundled AI Agent Skills & upgrade client repos
valiant skills list
valiant skills install
valiant upgrade
```

---

## Project Structure & Workflow Discovery

Create a dedicated project folder and run `valiant init`:

```bash
mkdir my-automations && cd my-automations
valiant init
```

Generated structure:

```text
my-automations/
├── .env                       # Environment variables (VALIANT_ENV, secrets, etc.)
├── requirements.txt           # Project dependencies (valiantflow, polars, etc.)
├── shared/                    # Helpers shared across workflows
│   ├── __init__.py
│   └── helpers.py
├── config/                    # Shared and per-environment configuration
└── workflows/                 # Custom workflow files and packages
    ├── starter_workflow.py
    ├── order_fulfillment.py
    └── customer_sync/
        ├── __init__.py
        ├── workflow.py        # Entrypoint: valiant new customer_sync --style package
        └── helpers.py
```

### Discovery Search Priority

ValiantFlow automatically discovers workflows from:
1. `$VALIANT_WORKFLOWS_DIR` (if set)
2. `./workflows/*.py` and `./workflows/*/workflow.py` (recommended project standard)
3. `./src/valiantflow/templates/*.py` (built-in reference templates)
4. Specific directory or `.py` file passed via `--dir`

Point to a custom directory via environment variable:

```bash
export VALIANT_WORKFLOWS_DIR=/path/to/my/custom/workflows
valiant list
valiant serve
```

---

## Authoring Workflows

Import directly from `valiantflow`:

### Option A: Functional Micro-Workflow (Minimal Code)

```python
from valiantflow import workflow
import polars as pl

wf = workflow("telemetry_pipeline", description="Process and verify system telemetry")

@wf.step("Ingest Records")
def ingest(batch_id: str = "BATCH-01", count: int = 50):
    # Parameters are auto-injected from inputs. Return strings, dicts, or DataFrames directly.
    return f"Ingested {count} records for batch {batch_id}"

@wf.approval("Operator Gate", prompt="Review telemetry before publishing?")
def signoff():
    pass

@wf.step("Generate Polars Report")
def report(count: int = 50):
    # Polars DataFrames are auto-captured as dual-tier interactive tables & Parquet artifacts.
    return pl.DataFrame({
        "device_id": [f"DEV-{i}" for i in range(count)],
        "status": ["healthy" if i % 4 != 0 else "degraded" for i in range(count)],
    })
```

### Option B: Modern Compact Class (Type-Annotated Inputs)

```python
from typing import Literal
from valiantflow import Workflow, step, workflow

@workflow(name="customer_onboarding", description="Onboard new customer and setup workspace")
class CustomerOnboardingWorkflow(Workflow):
    name = "Customer Onboarding"
    tags = ["customers", "onboarding"]

    # Type-annotated class attributes automatically generate UI forms and validation schemas:
    customer_name: str
    admin_email: str
    tier: Literal["standard", "enterprise"] = "standard"
    send_welcome: bool = True

    @step("Validate Customer")
    def validate_customer(self, customer_name: str):
        return f"Customer '{customer_name}' verified"

    @step("Create Workspace")
    def create_workspace(self, ctx):
        ctx["workspace_id"] = "ws_84920"
        return "Workspace provisioned on AWS"

    @step("Send Welcome Email", condition="send_welcome")
    def send_welcome_email(self, admin_email: str):
        return f"Welcome kit sent to {admin_email}"
```

---

## AI Agent Skills

ValiantFlow bundles standard `SKILL.md` skills (`authoring-workflows`, `operating-valiant`, `debugging-and-auditing`, `devops-and-data-pipelines`, and `code-review`) inside the package so AI assistants (Antigravity, GitHub Copilot, Devin, Codex, Claude Code, Cursor, Gemini CLI) know how to author, run, debug, and review workflows.

- **Automatic on init**: `valiant init` installs skills into `./.agents/skills/` (pass `--no-skills` to skip).
- **Install or refresh in an existing repo**:

```bash
valiant skills install               # ./.agents/skills/ (Antigravity, Codex, Devin)
valiant skills install --global      # ~/.agents/skills/ (%USERPROFILE%\.agents\skills\ on Windows)
valiant skills install --claude      # ./.claude/skills/ (Claude Code)
valiant skills install --copilot     # ./.github/skills/ (GitHub Copilot)
valiant skills install --all-agents  # All supported agent folders
valiant skills show operating-valiant
valiant upgrade                      # Refresh bundled skills & .github/copilot-instructions.md
```

---

## Security, Auth & Production Guardrails

| Setting / Header | Default | Purpose |
| :--- | :--- | :--- |
| `VALIANT_AUTH_ENABLED` | `true` | Enforces authenticated `operator`/`admin` sessions for `prod` triggers, resumes, approvals, cancellations, deletions, schedules, and webhooks. |
| `VALIANT_AUTH_SECRET` | dev fallback | HMAC-SHA256 signing key for session cookies (`valiant_token`). Override in production. |
| `VALIANT_API_KEY` | unset | Optional API key guard for headless `/api/*` deployments (`X-Valiant-API-Key` or Bearer token). |
| `X-Valiant-Confirm-Prod` | `false` | Explicit confirmation header (or `confirm_prod: true` payload) required for `prod` workflow triggers/resumes. |
| `X-Valiant-Secret` | optional | Constant-time (`hmac.compare_digest`) secret header verified on inbound webhook calls. |

---

## Architecture Overview

```text
valiant/
├── pyproject.toml              # Python packaging and CLI entry points
├── src/
│   └── valiantflow/
│       ├── core/               # Workflow, runner, context, registry, and config
│       ├── persistence/        # Environment-partitioned SQLite persistence
│       ├── scheduling/         # Cron scheduler and webhook dispatch
│       ├── reporting/          # Polars, comparators, and HTML reports
│       ├── api/                # FastAPI routes and WebSocket streaming
│       ├── cli/                # `valiant` / `valiantflow` commands
│       ├── tools/              # Git, Maven, Docker, browser, and credential helpers
│       ├── templates/          # Built-in reference workflows
│       ├── skills/             # Bundled AI agent SKILL.md files
│       └── web/                # Bundled React production assets
└── frontend/                   # React 19 + TypeScript dashboard source
```

---

## REST API Endpoints (Summary)

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/workflows` | List available workflows and input schemas |
| `GET` | `/api/workflows/{id}` | Get workflow metadata and step definitions |
| `POST` | `/api/runs` | Trigger a workflow execution (`sync` or `async`) |
| `GET` | `/api/runs` | Query execution history with pagination |
| `GET` | `/api/runs/{id}` | Inspect a specific run with step outputs & logs |
| `POST` | `/api/runs/{id}/cancel` | Cancel an active in-flight run |
| `WS` | `/api/ws/runs/{id}` | WebSocket stream for live step events & logs |

See the full [API Reference](api.md) for approvals, schedules, webhooks, credentials, config, tabular queries, artifacts, comparator, and HTML reports.
