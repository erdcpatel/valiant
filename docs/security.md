# Security

ValiantFlow includes built-in authentication, API key protection, production confirmation guardrails, and automatic secret masking.

## Authentication Environment Variables

| Environment Variable | Default | Purpose |
| :--- | :--- | :--- |
| `VALIANT_AUTH_ENABLED` | `true` | Enforces authenticated `operator`/`admin` sessions on protected actions (`prod` triggers, resumes, approvals, cancellations, deletions, schedules, webhooks). |
| `VALIANT_AUTH_SECRET` | dev fallback | HMAC-SHA256 signing key for `valiant_token` session cookies (7-day expiry). **Always override in production.** |
| `VALIANT_ADMIN_PASSWORD` | `admin123` | Password for the built-in `admin` account. Override before exposing the server. |
| `VALIANT_OPERATOR_PASSWORD` | `operator123` | Password for the built-in `operator` account. Override before exposing the server. |
| `VALIANT_VIEWER_PASSWORD` | `viewer123` | Password for the read-only `viewer` account. |
| `VALIANT_API_KEY` | unset | When set, requires `X-Valiant-API-Key` (or `Authorization: Bearer <key>`) on all `/api/*` routes except `/api/health` and `/api/webhooks/*`, checked in constant time (`hmac.compare_digest`). |
| `VALIANT_CORS_ORIGINS` | localhost `5173`/`8000` | Comma-separated list of allowed CORS origins. |

### Roles

- **`admin`**: Full access to all environments, runs, approvals, schedules, webhooks, and administrative operations.
- **`operator`**: Can trigger, approve/reject, cancel, and resume runs across environments, including `prod`.
- **`viewer`**: Read-only access to workflows, run history, logs, and reports.

## Production Guardrails

Any environment whose ID contains `prod` (such as `prod`) enforces extra protections:

1. **Isolated persistence**: Production runs, logs, and artifacts are stored in `valiant_prod.db`, `.valiant/logs/prod/`, and `.valiant/artifacts/prod/`, completely separate from `dev` and `uat`.
2. **Explicit confirmation**: Triggering or resuming a production run requires the `X-Valiant-Confirm-Prod: true` header (or `confirm_prod: true` in the request body).
3. **Role enforcement**: When `VALIANT_AUTH_ENABLED=true`, production triggers, approvals, cancellations, and automation changes require an authenticated `operator` or `admin` session.
4. **Human-in-the-loop gates**: Add `@wf.approval(...)` or `@step(requires_approval=True, approval_prompt="...")` before destructive steps to require explicit `operator` or `admin` sign-off with recorded audit notes.
5. **Webhook verification**: Inbound webhooks support an optional shared secret sent via `X-Valiant-Secret` and verified using constant-time comparison.

## Secret Masking

ValiantFlow redacts sensitive values (`********`) before persisting run inputs, step context snapshots, lineage diffs, API responses, and HTML audit reports:

- **Automatic detection**: Input fields with `InputType.PASSWORD` or attribute names containing `password`, `token`, `secret`, `api_key`, or `credential` are automatically marked `sensitive=True`.
- **Explicit marking in steps**: Whenever a step loads a secret dynamically (for example from `CredentialHelper` or an external vault), store it with `sensitive=True` or call `ctx.mark_sensitive(key)`:

```python
from valiantflow import CredentialHelper

username, password = CredentialHelper.get_credential("erp-portal")
ctx.set("erp_password", password, sensitive=True)
```

- **Avoid logging secrets**: Never pass raw tokens or passwords to `ctx.log(...)` or return them in step messages/data.
- **OS Credential Store**: Prefer `valiant credentials set` + `CredentialHelper` over storing passwords in `.env` files or passing them on the command line. See [Operating ValiantFlow](operating.md#credentials).

## Production Readiness Checklist

Before exposing ValiantFlow outside a trusted development network:

- [ ] Set unique `VALIANT_AUTH_SECRET`, `VALIANT_ADMIN_PASSWORD`, `VALIANT_OPERATOR_PASSWORD`, and `VALIANT_VIEWER_PASSWORD` values.
- [ ] Enable `VALIANT_AUTH_ENABLED=true` and configure an explicit `VALIANT_ALLOWED_ENVS` allowlist.
- [ ] Set `VALIANT_API_KEY` for API-only or reverse-proxy deployments.
- [ ] Restrict `VALIANT_CORS_ORIGINS` to trusted HTTPS origins.
- [ ] Use `X-Valiant-Confirm-Prod: true` and authenticated operator/admin sessions for production triggers.
- [ ] Add approval gates to destructive infrastructure, migration, release, or data-mutation steps.
- [ ] Store passwords with `valiant credentials set` and `CredentialHelper`, never in workflow source or logs.
- [ ] Keep `dev`, `uat`, and `prod` databases and artifact directories isolated under the configured `VALIANT_HOME`.
