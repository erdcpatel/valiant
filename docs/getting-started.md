# Getting Started

This guide walks through installing ValiantFlow, initializing a workspace, authoring your first workflow, and launching the web dashboard.

## Prerequisites

- Python **3.10+** (3.11+ recommended)
- Optional for browser automation (`BrowserHelper`): run `playwright install chromium` once after installing `valiantflow`.

## 1. Install ValiantFlow

```bash
pip install valiantflow
```

This installs both the `valiantflow` Python package and the `valiant` (alias `valiantflow`) CLI.

Verify the installation:

```bash
valiant --help
```

## 2. Initialize a Project

Create a workspace directory and scaffold the standard project layout:

```bash
mkdir my-automations && cd my-automations
valiant init
```

`valiant init` creates:

```text
my-automations/
├── .env                          # Environment defaults (VALIANT_ENV, VALIANT_HOME, VALIANT_WORKFLOWS_DIR)
├── .gitignore                    # Ignores .valiant/, *.db, .env, __pycache__/
├── requirements.txt              # Client-side dependencies (valiantflow + workflow packages)
├── config/
│   ├── config.common.json        # Shared config across all environments
│   ├── config.dev.json           # DEV overrides
│   ├── config.uat.json           # UAT overrides
│   └── config.prod.json          # PROD overrides
├── shared/                       # Reusable Python helpers shared across workflows
│   ├── __init__.py
│   └── helpers.py                # Import via `from shared.helpers import ...`
├── workflows/
│   ├── starter_workflow.py       # Single-file workflow
│   └── complex_flow/             # Optional multi-file workflow package (`valiant new ... --style package`)
│       ├── __init__.py
│       ├── workflow.py           # Entrypoint discovered by ValiantFlow
│       └── helpers.py            # Relative import: `from .helpers import ...`
├── .agents/skills/               # Bundled AI agent SKILL.md files
└── .github/copilot-instructions.md
```

Pass `--style functional` to scaffold the starter workflow in functional style, or `--no-skills` to skip installing agent skills. For complex multi-file workflows, use `valiant new my_pipeline --style package`.

## 3. Author Your First Workflow

Scaffold a new workflow file in `./workflows/` (or a multi-file package with `--style package`):

```bash
valiant new release_check --style functional
# Or for multi-file workflows:
valiant new order_recon --style package
```

Or write `./workflows/release_check.py` directly using the public `valiantflow` API:

```python
from valiantflow import workflow

wf = workflow(
    "release_check",
    description="Verify service health and prepare a release summary",
    tags=["release", "ops"],
)

@wf.step("Check Parameters")
def check_params(service: str = "billing-api", version: str = "1.2.0"):
    return f"Validated release {service}@{version}"

@wf.approval("Release Sign-Off", prompt="Approve release promotion?")
def approve_release():
    pass

@wf.step("Record Release")
async def record_release(ctx, service: str = "billing-api", version: str = "1.2.0"):
    ctx.log(f"Recording {service}@{version} in run context")
    ctx["released"] = f"{service}@{version}"
    return {"service": service, "version": version, "status": "promoted"}
```

ValiantFlow automatically discovers `.py` files in `./workflows/` (or the path in `VALIANT_WORKFLOWS_DIR`).

Confirm discovery and run it from the terminal:

```bash
valiant list --no-defaults
valiant run release_check --env dev --set service=orders-api --set version=2.0.1
```

## 4. Launch the Dashboard & API

Start the embedded FastAPI server and React operations dashboard:

```bash
valiant serve
```

- **Web Dashboard**: `http://127.0.0.1:8000/`
- **Interactive OpenAPI Docs**: `http://127.0.0.1:8000/docs`

Useful flags for `valiant serve`:

| Flag | Purpose |
| :--- | :--- |
| `--host`, `--port` | Override bind address (auto-selects next free port unless `--strict-port` is set). |
| `--dir PATH` | Discover workflows from a specific directory or `.py` file. |
| `--no-defaults` | Hide built-in template workflows from the catalog. |
| `--api-only` | Run headless REST/WebSocket API without serving the web UI. |
| `--reload` | Enable auto-reload during workflow development. |

The workflow catalog also supports Grid/List layouts, pinned workflows, and last-run status. Pinned
workflows and the selected layout are remembered in browser storage.

## 5. Testing Client Workflows with Pytest

You can unit-test any custom workflow directly using `WorkflowRunner`:

```python
import asyncio
from workflows.release_check import wf  # or ReleaseCheckWorkflow()
from valiantflow import WorkflowRunner


def test_release_check():
    result = asyncio.run(WorkflowRunner(wf).run(inputs={"service": "orders-api"}))
    assert result.success is True
```

## Next Steps

- Learn both authoring styles, context helpers, and parallel execution in [Authoring Workflows](authoring.md).
- Configure cascading dropdowns and layered environment config in [Inputs & Config](inputs-and-config.md).
- Explore scheduling, webhooks, credentials, and artifacts in [Operating ValiantFlow](operating.md).
