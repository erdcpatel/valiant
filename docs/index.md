# ValiantFlow

**ValiantFlow** is a developer-first Python workflow automation and orchestration platform (`pip install valiantflow`). It turns fragile, ad-hoc operational scripts into governed, auditable, UI-driven workflows with zero external infrastructure.

## Why ValiantFlow?

Engineering and operations teams rely on dozens of Python scripts for deployments, data exports, portal downloads, and environment checks. Those scripts work until someone else needs to run them:

- Parameters live in undocumented CLI flags or hardcoded constants.
- Credentials end up in `.env` files or shell history.
- Production runs have no approval gate, no audit trail, and no easy way to inspect what changed.
- Non-authors cannot trigger or monitor runs without SSH access or terminal setup.

ValiantFlow solves this by pairing a minimal Python SDK with an embedded FastAPI backend, isolated per-environment SQLite persistence, a real-time React operations dashboard, and a Typer CLI — all in a single package.

## Key Capabilities

- **Dual-style Python SDK**: Author pipelines with fluent functional decorators (`wf = workflow(...)`, `@wf.step`, `@wf.approval`) or compact type-annotated `Workflow` classes. See [Authoring Workflows](authoring.md).
- **Dynamic & cascading inputs**: Populate searchable dropdowns from layered per-environment config (`ConfigStore`) or live Python resolvers, with `depends_on` cascading refreshes and collapsible `advanced=True` sections. See [Inputs & Config](inputs-and-config.md).
- **Parallel execution & resilience**: Group concurrent steps with `parallel_group`, declare dependencies with `requires`, guard steps with `condition`, and configure `retries` and `timeout`.
- **Environment isolation & governance**: Partition `dev`, `uat`, and `prod` into separate SQLite databases with production confirmation guardrails and human-in-the-loop approval gates. See [Security](security.md).
- **Native credentials & artifacts**: Store secrets in your OS credential store (`keyring`) via CLI, REST, or UI; inspect per-run files and download ZIP bundles from the Run Artifacts viewer. See [Operating ValiantFlow](operating.md).
- **First-class Polars tabular data & reports**: Return a `polars.DataFrame` from any step for instant UI table search/sort, Parquet caching, and standalone 5-tab offline HTML audit reports.
- **Built-in AI agent skills**: Ship standard `SKILL.md` guides and `.github/copilot-instructions.md` into your repo with `valiant init` and keep them current with `valiant upgrade`. See [AI Agents & Skills](ai-agents.md).

## 60-Second Quickstart

```bash
pip install valiantflow
mkdir my-automations && cd my-automations
valiant init
valiant run starter_workflow --env dev --set greeting_target="Platform Team"
valiant serve
```

Open `http://localhost:8000` for the web dashboard or `http://localhost:8000/docs` for the interactive OpenAPI reference.

Next: follow [Getting Started](getting-started.md) to build and run your first custom workflow.
