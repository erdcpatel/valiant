# ValiantFlow

Developer-first Python workflow automation and orchestration with a FastAPI engine, Typer CLI, and live React dashboard.

[![PyPI version](https://img.shields.io/pypi/v/valiantflow.svg)](https://pypi.org/project/valiantflow/)
[![Python versions](https://img.shields.io/pypi/pyversions/valiantflow.svg)](https://pypi.org/project/valiantflow/)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](https://github.com/erdcpatel/valiant/blob/main/LICENSE)
[![CI](https://github.com/erdcpatel/valiant/actions/workflows/ci.yml/badge.svg)](https://github.com/erdcpatel/valiant/actions/workflows/ci.yml)

---

## Why ValiantFlow?

- **Minimal Python SDK** — Define pipelines with `@workflow`, `@step`, or fluent decorators; inject parameters automatically and return strings, dicts, or Polars DataFrames directly.
- **Full-Stack Out of the Box** — Ships a FastAPI REST/WebSocket engine, rich CLI (`valiant` / `valiantflow`), and an installable PWA React dashboard in a single `pip install`.
- **Safe Multi-Environment Ops** — Isolated SQLite databases per environment (`DEV`, `UAT`, `PROD`), human-in-the-loop approval gates, OS credential store integration, and automated secret masking.
- **First-Class Observability** — Real-time DAG streaming, bidirectional data lineage, side-by-side run comparison, dual-tier Polars Parquet artifacts, and offline multi-tab HTML audit reports.
- **Built-In Automation & DevOps Tools** — In-process cron scheduler, authenticated webhooks, cross-platform subprocess execution (`context.exec`), and Playwright browser automation helpers.

---

## Installation

```bash
pip install valiantflow
```

For building from source, Playwright browser setup, optional extras, headless API mode, and troubleshooting, see the [Installation Guide](https://github.com/erdcpatel/valiant/blob/main/docs/installation.md).

---

## Quickstart

```python
from valiantflow import workflow
import polars as pl

wf = workflow("telemetry_pipeline", description="Process system telemetry")

@wf.step("Ingest Records")
def ingest(batch_id: str = "BATCH-01", count: int = 50):
    return f"Ingested {count} records for {batch_id}"

@wf.step("Generate Report")
def report(count: int = 50):
    return pl.DataFrame({
        "device_id": [f"DEV-{i}" for i in range(count)],
        "status": ["healthy" if i % 4 != 0 else "degraded" for i in range(count)],
    })
```

Launch the dashboard and API (`http://localhost:8000`):

```bash
valiant serve
```

---

## Documentation

- **Installation Guide:** https://github.com/erdcpatel/valiant/blob/main/docs/installation.md
- **Usage Guide (CLI, Authoring, Skills & API):** https://github.com/erdcpatel/valiant/blob/main/docs/usage.md
- **Full Documentation Site:** https://erdcpatel.github.io/valiant/
- **Releases & Changelog:** https://github.com/erdcpatel/valiant/releases
- **Issue Tracker:** https://github.com/erdcpatel/valiant/issues

---

## License

Released under the **MIT License**.
