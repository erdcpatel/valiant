---
name: debugging-and-auditing
description: Diagnosing failed ValiantFlow runs, inspecting data lineage and context diffs, comparing environments, smart-resuming, and generating audit reports
---

# Debugging, Smart Resume & Auditing Guide

Use this skill when a ValiantFlow workflow fails, stalls, regresses across environments (`dev` → `uat` → `prod`), or needs an audit trail.

---

## 1. Triage a Failed or Stuck Run

```bash
# 1. Inspect recent runs in the target environment
valiant runs --env dev --limit 20

# 2. Stream or tail the untruncated per-run log file (.valiant/logs/{env}/{run_id}.log)
valiant logs <run_id> --env dev --tail 100
valiant logs <run_id> --env dev --follow

# 3. Generate a self-contained offline HTML audit report (5 tabs, @media print PDF-ready)
valiant report <run_id> --env dev --output report.html --open
```

- **REST API inspection:** `GET /api/runs/{run_id}?env=dev` returns per-step `status`, `error`, `time_taken`, `context_delta` (`added`, `modified`, `deleted`, `reads`), `lineage` (`upstream`, `downstream`), and `approval_history`.
- **Approval-paused runs (`waiting_approval`):** Approve or reject via UI or:
  - `POST /api/runs/{run_id}/steps/{step_name}/approve?env=dev`
  - `POST /api/runs/{run_id}/steps/{step_name}/reject?env=dev`

---

## 2. Smart Resume (Zero-Redundancy Recovery)

After fixing an external dependency or transient failure, resume from the exact failed step—reusing all previously succeeded steps and context without re-running them:

```bash
POST /api/runs/{run_id}/resume
Content-Type: application/json
X-Valiant-Env: dev

{
  "from_step": "Load Into SQLite Database",
  "async_mode": true
}
```

---

## 3. Cross-Environment Regression Comparison

Compare a baseline run against a target run (even across `dev`, `uat`, and `prod`):

```text
GET /api/runs/compare/diff?run_a=<baseline_id>&run_b=<target_id>&env_a=dev&env_b=uat
```

- Inspects step-by-step status regressions (`passed` → `failed`), latency drift (`time_delta`, `time_ratio`), and masked input/context differences.

---

## 4. Common Failure Patterns

- **Secret masking in outputs:** Keys containing `password`, `secret`, `token`, `key`, or marked via `context.mark_sensitive(...)` are automatically redacted (`********`) in DB records, reports, and API responses. Never bypass `mask_secrets=True`.
- **Production 401/400 errors:** `prod` operations require an authenticated `operator`/`admin` session (`VALIANT_AUTH_ENABLED=true`) and explicit `confirm_prod: true` / `X-Valiant-Confirm-Prod: true`.
- **Cross-platform paths/logs:** All logs and reports use UTF-8 (`encoding="utf-8"`) and POSIX path formatting (`Path.as_posix()`).
