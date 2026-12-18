"""
Regression tests for security, isolation, lifecycle, and API fixes from the full-stack audit.
"""
import asyncio
import pytest
from datetime import datetime, timezone, timedelta
from fastapi.testclient import TestClient

from valiantflow.api.app import app
from valiantflow.core.workflow import Workflow, step, workflow
from valiantflow.core.runner import WorkflowRunner, _ACTIVE_RUNNERS, _APPROVAL_EVENTS, _APPROVAL_DECISIONS
from valiantflow.persistence import database as db_mod
from valiantflow.persistence.database import (
    save_initial_run_record,
    get_run_by_id,
    prune_run_history,
    get_session,
    init_db,
)
from valiantflow.persistence.models import WorkflowRunRecord


@pytest.fixture(autouse=True)
def isolated_db(tmp_path, monkeypatch):
    """Isolate SQLite engines and data dir per test so workspace DBs are never touched."""
    monkeypatch.setenv("VALIANT_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(db_mod, "_ENGINES", {})
    monkeypatch.setattr(db_mod, "_SESSION_MAKERS", {})
    yield


def test_save_initial_run_record_masks_secrets(tmp_path, monkeypatch):
    """Verify save_initial_run_record scrubs sensitive input fields before SQLite persistence."""
    monkeypatch.setenv("VALIANT_DATA_DIR", str(tmp_path))
    run_id = "run_mask_init_001"
    save_initial_run_record(
        run_id=run_id,
        workflow_name="demo",
        inputs={
            "db_password": "super-secret-password",
            "api_token": "tok_live_12345",
            "user_name": "alice",
        },
        triggered_by="tester",
        initial_steps=[{"name": "step_1", "order": 1, "status": "pending"}],
        env="dev",
    )

    fetched = get_run_by_id(run_id, env="dev")
    assert fetched is not None
    assert fetched["inputs"]["db_password"] == "********"
    assert fetched["inputs"]["api_token"] == "********"
    assert fetched["inputs"]["user_name"] == "alice"


def test_get_run_by_id_enforces_env_isolation(tmp_path, monkeypatch):
    """Verify get_run_by_id with explicit env does not leak runs from other environments."""
    monkeypatch.setenv("VALIANT_DATA_DIR", str(tmp_path))
    run_id = "run_dev_only_002"
    save_initial_run_record(
        run_id=run_id,
        workflow_name="demo",
        inputs={"x": 1},
        triggered_by="tester",
        initial_steps=[],
        env="dev",
    )

    assert get_run_by_id(run_id, env="dev") is not None
    assert get_run_by_id(run_id, env="prod") is None
    assert get_run_by_id(run_id, env="uat") is None


def test_prune_run_history_respects_days_retention(tmp_path, monkeypatch):
    """Verify prune_run_history removes runs older than days_retention even under max_keep."""
    monkeypatch.setenv("VALIANT_DATA_DIR", str(tmp_path))
    init_db("dev")

    old_iso = (datetime.now(timezone.utc) - timedelta(days=10)).isoformat()
    recent_iso = datetime.now(timezone.utc).isoformat()

    with get_session("dev") as session:
        session.add(
            WorkflowRunRecord(
                id="run_old_10d",
                workflow_name="demo",
                status="completed",
                success=True,
                started_at=old_iso,
                environment="dev",
            )
        )
        session.add(
            WorkflowRunRecord(
                id="run_recent_0d",
                workflow_name="demo",
                status="completed",
                success=True,
                started_at=recent_iso,
                environment="dev",
            )
        )
        session.commit()

    deleted = prune_run_history(max_keep=50, days_retention=5, env="dev")
    assert deleted == 1
    assert get_run_by_id("run_old_10d", env="dev") is None
    assert get_run_by_id("run_recent_0d", env="dev") is not None


def test_runner_cleans_up_on_setup_failure(tmp_path, monkeypatch):
    """Verify WorkflowRunner.run() removes itself from _ACTIVE_RUNNERS even when setup() raises."""
    monkeypatch.setenv("VALIANT_DATA_DIR", str(tmp_path))

    @workflow("setup_fail_wf", description="Fails in setup")
    class SetupFailWorkflow(Workflow):
        def setup(self, context):
            raise RuntimeError("boom in setup")

        @step("Never Runs")
        def never_runs(self):
            return {"ok": True}

    runner = WorkflowRunner(workflow=SetupFailWorkflow(), run_id="run_setup_fail_003", environment="dev")
    result = asyncio.run(runner.run())

    assert result.success is False
    assert "boom in setup" in (result.error or "")
    assert "run_setup_fail_003" not in _ACTIVE_RUNNERS
    assert "run_setup_fail_003" not in _APPROVAL_EVENTS
    assert "run_setup_fail_003" not in _APPROVAL_DECISIONS


def test_reject_nonexistent_step_returns_404(tmp_path, monkeypatch):
    """Verify rejecting a missing run/step returns HTTP 404 instead of 200 OK."""
    monkeypatch.setenv("VALIANT_DATA_DIR", str(tmp_path))
    client = TestClient(app)
    res = client.post(
        "/api/runs/run_does_not_exist/steps/missing_step/reject?env=dev",
        json={"reason": "test"},
    )
    assert res.status_code == 404


def test_prod_guardrails_block_unauthenticated_destructive_and_automation_endpoints(tmp_path, monkeypatch):
    """Verify cleanup, clear_all, schedule creation, and webhook creation enforce prod auth guardrails."""
    monkeypatch.setenv("VALIANT_DATA_DIR", str(tmp_path))
    client = TestClient(app)

    res_cleanup = client.post("/api/runs/cleanup", json={"max_keep": 10, "environment": "prod"})
    assert res_cleanup.status_code == 401

    res_clear = client.delete("/api/runs?env=prod")
    assert res_clear.status_code == 401

    res_sched = client.post(
        "/api/schedules",
        headers={"X-Valiant-Env": "prod"},
        json={
            "name": "prod-cron",
            "workflow_name": "demo",
            "cron_expression": "0 * * * *",
            "environment": "prod",
        },
    )
    assert res_sched.status_code == 401

    res_hook = client.post(
        "/api/webhooks",
        headers={"X-Valiant-Env": "prod"},
        json={
            "name": "prod-hook",
            "workflow_name": "demo",
            "environment": "prod",
        },
    )
    assert res_hook.status_code == 401
