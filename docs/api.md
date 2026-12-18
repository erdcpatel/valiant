# API Reference

When running `valiant serve`, all REST and WebSocket routes are mounted under `/api`. Interactive OpenAPI documentation is available at `/docs`.

## Common Headers

| Header | Purpose |
| :--- | :--- |
| `X-Valiant-Env` | Target environment partition (`dev`, `uat`, `prod`). Defaults to `dev`. |
| `X-Valiant-Confirm-Prod` | Set to `true` when triggering or resuming runs in a production environment. |
| `X-Valiant-API-Key` | Required on `/api/*` (except `/api/health` and `/api/webhooks/*`) when `VALIANT_API_KEY` is configured. `Authorization: Bearer <key>` is also accepted. |
| `X-Valiant-Secret` | Shared secret verified on inbound `POST /api/webhooks/{token}` requests. |

## REST Endpoints

### Health & Environments

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Service health check and package version. |
| `GET` | `/api/environments` | List allowed environments and production guardrail metadata. |

### Authentication

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `POST` | `/api/auth/login` | Authenticate user credentials and set signed `valiant_token` cookie. |
| `POST` | `/api/auth/logout` | Clear session cookie. |
| `GET` | `/api/auth/me` | Return current authenticated user and role. |

### Workflows

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/workflows` | List registered workflows and input schemas (`?include_defaults=true\|false`). |
| `GET` | `/api/workflows/{workflow_id}` | Get detailed metadata, steps, and inputs for one workflow. |
| `GET` | `/api/workflows/{workflow_id}/inputs/{field_name}/options` | Resolve dynamic/cascading dropdown options (`q`, `depends_value`, `context_json`, `env`). |

### Runs, Approvals, Tabular Data, Logs & Artifacts

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `POST` | `/api/runs` | Trigger a workflow execution (`sync` or `async`). |
| `GET` | `/api/runs` | List run history for the active environment. |
| `DELETE` | `/api/runs` | Clear run history for the active environment. |
| `POST` | `/api/runs/cleanup` | Remove stale or old run records. |
| `GET` | `/api/runs/compare/diff` | Compare two runs side-by-side (status, latency, context diff). |
| `GET` | `/api/runs/{run_id}` | Inspect a run's full state, step results, lineage, and logs. |
| `DELETE` | `/api/runs/{run_id}` | Delete a single run record. |
| `POST` | `/api/runs/{run_id}/cancel` | Cancel an active in-flight run and terminate child processes. |
| `POST` | `/api/runs/{run_id}/resume` | Smart-resume a failed or stopped run from a specified step. |
| `POST` | `/api/runs/{run_id}/steps/{step_name}/approve` | Approve a paused human-in-the-loop step. |
| `POST` | `/api/runs/{run_id}/steps/{step_name}/reject` | Reject a paused step with operator justification. |
| `GET` | `/api/runs/{run_id}/steps/{step_name}/tabular/data` | Query, filter, sort, and paginate a step's Polars Parquet dataset. |
| `GET` | `/api/runs/{run_id}/steps/{step_name}/tabular/export` | Stream full tabular dataset as `csv`, `parquet`, or `json`. |
| `GET` | `/api/runs/{run_id}/report/html` | Render or download (`?download=true`) the standalone HTML report. |
| `GET` | `/api/runs/{run_id}/logs/file` | Read or download the raw `.log` file for a run. |
| `GET` | `/api/runs/{run_id}/artifacts` | List files in `.valiant/artifacts/{env}/{run_id}/`. |
| `GET` | `/api/runs/{run_id}/artifacts/file` | Preview or download a single run artifact (`?path=...`). |
| `GET` | `/api/runs/{run_id}/artifacts/zip` | Download all artifacts for a run as a `.zip` archive. |

### Config

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/config` | List merged `ConfigStore` entries for the active environment. |
| `GET` | `/api/config/{key}` | Retrieve a single merged config entry and its source layer. |
| `PUT` | `/api/config/{key}` | Upsert a config value in `scope` (`common`, `env`, or `local`). |
| `DELETE` | `/api/config/{key}` | Delete a config key (optionally scoped via `?scope=...`). |

### Credentials

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/credentials` | List registered OS credential targets and availability status. |
| `POST` | `/api/credentials` | Store or update a credential in the OS credential store. |
| `POST` | `/api/credentials/{target}/check` | Verify that a credential target resolves in the OS store. |
| `DELETE` | `/api/credentials/{target}` | Delete a stored credential target. |

### Schedules

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/schedules` | List configured cron schedules. |
| `POST` | `/api/schedules` | Create a new cron schedule. |
| `POST` | `/api/schedules/validate-cron` | Validate a 5-field UTC cron expression and preview next runs. |
| `GET` | `/api/schedules/{schedule_id}` | Get schedule details. |
| `PUT` | `/api/schedules/{schedule_id}` | Update a schedule. |
| `POST` | `/api/schedules/{schedule_id}/toggle` | Enable or disable a schedule. |
| `POST` | `/api/schedules/{schedule_id}/run` | Trigger a scheduled workflow immediately. |
| `DELETE` | `/api/schedules/{schedule_id}` | Delete a schedule. |

### Webhooks

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `POST` | `/api/webhooks/{token}` | Inbound trigger endpoint (`202 Accepted`, optional `X-Valiant-Secret`). |
| `GET` | `/api/webhooks` | List configured webhooks. |
| `POST` | `/api/webhooks` | Create a webhook configuration. |
| `GET` | `/api/webhooks/config/{webhook_id}` | Get webhook configuration details. |
| `PUT` | `/api/webhooks/config/{webhook_id}` | Update a webhook configuration. |
| `POST` | `/api/webhooks/config/{webhook_id}/toggle` | Enable or disable a webhook. |
| `POST` | `/api/webhooks/config/{webhook_id}/test` | Send a test trigger against a webhook configuration. |
| `DELETE` | `/api/webhooks/config/{webhook_id}` | Delete a webhook configuration. |

## WebSocket Streaming

| Protocol | Endpoint | Events |
| :--- | :--- | :--- |
| `WS` | `/api/ws/runs/{run_id}` | Real-time JSON `RunEvent` frames: `run_started`, `step_started`, `step_log`, `step_finished`, `step_waiting_approval`, `step_approved`, `step_rejected`, `run_finished`, `run_cancelled`. |

## Embedding in an Existing FastAPI App

You can embed ValiantFlow directly into an existing FastAPI application using the public helpers from `valiantflow`:

```python
from fastapi import FastAPI
from valiantflow import create_valiant_app, mount_valiant

# Option 1: Standalone headless API app
api_app = create_valiant_app(api_only=True)

# Option 2: Mount into your existing FastAPI service
app = FastAPI()
mount_valiant(app, prefix="/valiant")
```
