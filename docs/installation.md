# Installation Guide

This guide covers standard PyPI installation, building ValiantFlow from source, system dependencies, optional extras, and common troubleshooting.

---

## Install from PyPI (Recommended)

Requires **Python 3.11+**.

```bash
pip install valiantflow
```

Upgrade to the latest release:

```bash
pip install --upgrade valiantflow
```

This installs both CLI entry points (`valiant` and `valiantflow`), the FastAPI backend, Polars tabular engine, scheduler, and the pre-bundled React web dashboard.

---

## Launch the Platform

```bash
# Start FastAPI backend + Web Dashboard
valiant serve

# Or using the full alias
valiantflow serve
```

- **Web Dashboard**: `http://localhost:8000/`
- **Swagger REST API & Docs**: `http://localhost:8000/docs`
- **Desktop App (PWA)**: Open the dashboard in Chrome or Edge and click **Install App** in the top navigation bar (or browser address bar) to launch ValiantFlow as a standalone window.

---

## One-Time Browser Automation Setup

If your workflows use `BrowserHelper` (Playwright portal automation), install the Chromium binary once:

```bash
playwright install chromium
```

`CredentialHelper` uses `keyring` (included with `valiantflow`) to access Windows Credential Manager, macOS Keychain, or Linux Secret Service.

---

## Optional Extras

| Extra | Purpose | Install Command |
| :--- | :--- | :--- |
| `docs` | Build the Zensical documentation site locally | `pip install "valiantflow[docs]"` |

---

## Building from Source (Local Development)

Clone the repository and install in editable mode:

```bash
git clone https://github.com/erdcpatel/valiant.git
cd valiant

# Create and activate a virtual environment (Python 3.11+)
python3 -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate

# Install backend package in editable mode
pip install -e .
```

### Build & Bundle the Frontend Dashboard

Requires **Node.js 20+**.

```bash
cd frontend
npm ci
npm run build
cd ..

# Copy built SPA assets into src/valiantflow/web/
python scripts/bundle_assets.py
```

For active frontend development with hot reload:

```bash
# Terminal 1: FastAPI backend
valiant serve --port 8000

# Terminal 2: Vite dev server (proxies /api to :8000)
cd frontend && npm run dev
```

### Verify Your Local Installation

```bash
# Backend test suite
pytest tests/ -v

# Frontend lint, unit tests, and build
cd frontend && npm run lint && npm test && npm run build
```

---

## Headless / API-Only Mode

Run ValiantFlow without serving the bundled web UI (for embedding behind an existing frontend or API gateway):

```bash
VALIANT_API_ONLY=1 VALIANT_API_KEY="your-secret-key" valiant serve
```

Or pass `--api-only` directly:

```bash
valiant serve --api-only --port 8000
```

---

## Troubleshooting

### `ModuleNotFoundError: No module named 'valiant'`
Starting with `0.1.0`, the package uses a standard `src/valiantflow/` layout. Always import from `valiantflow`:

```python
from valiantflow import Workflow, step, workflow
```

### `playwright` browser executable missing
Run `playwright install chromium` inside the same virtual environment where `valiantflow` is installed.

### Database location / custom app home directory
By default, isolated per-environment SQLite databases (`valiant_dev.db`, `valiant_uat.db`, `valiant_prod.db`), logs, and artifacts are stored under `.valiant/`. Override the root directory with:

```bash
export VALIANT_HOME=/path/to/custom/valiant-home
```

### Linux keyring backend errors
On headless Linux servers without a desktop secret service, install `keyrings.alt` or pass secrets via environment variables instead of OS Credential Manager.

---

## Next Steps

- [Usage Guide](usage.md) — CLI commands, project structure, authoring workflows, skills, and REST API overview.
- [Getting Started](getting-started.md) — End-to-end walkthrough for your first project.
- [Security & Guardrails](security.md) — Authentication, secret masking, and production controls.
