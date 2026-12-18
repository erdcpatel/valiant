"""
Tests for parallel step execution, per-step live event emission, and batch barriers.
"""
import asyncio
import time
from typing import List, Tuple

import pytest

from valiantflow.core.models import RunEventType
from valiantflow.core.runner import WorkflowRunner
from valiantflow.core.workflow import Workflow, step, workflow


@workflow(name="parallel_10_async_test", description="10 parallel async steps + barrier step")
class Parallel10AsyncWorkflow(Workflow):
    @step(name="Step 01 (0.35s)", order=1, parallel_group="workers")
    async def s1(self, context):
        await asyncio.sleep(0.35)
        return self.success("0.35s done")

    @step(name="Step 02 (0.15s)", order=2, parallel_group="workers")
    async def s2(self, context):
        await asyncio.sleep(0.15)
        return self.success("0.15s done")

    @step(name="Step 03 (0.05s)", order=3, parallel_group="workers")
    async def s3(self, context):
        await asyncio.sleep(0.05)
        return self.success("0.05s done")

    @step(name="Step 04 (0.05s)", order=4, parallel_group="workers")
    async def s4(self, context):
        await asyncio.sleep(0.05)
        return self.success("0.05s done")

    @step(name="Step 05 (0.15s)", order=5, parallel_group="workers")
    async def s5(self, context):
        await asyncio.sleep(0.15)
        return self.success("0.15s done")

    @step(name="Step 06 (0.05s)", order=6, parallel_group="workers")
    async def s6(self, context):
        await asyncio.sleep(0.05)
        return self.success("0.05s done")

    @step(name="Step 07 (0.25s)", order=7, parallel_group="workers")
    async def s7(self, context):
        await asyncio.sleep(0.25)
        return self.success("0.25s done")

    @step(name="Step 08 (0.05s)", order=8, parallel_group="workers")
    async def s8(self, context):
        await asyncio.sleep(0.05)
        return self.success("0.05s done")

    @step(name="Step 09 (0.15s)", order=9, parallel_group="workers")
    async def s9(self, context):
        await asyncio.sleep(0.15)
        return self.success("0.15s done")

    @step(name="Step 10 (0.05s)", order=10, parallel_group="workers")
    async def s10(self, context):
        await asyncio.sleep(0.05)
        return self.success("0.05s done")

    @step(name="Final Aggregate", order=11)
    async def aggregate(self, context):
        return self.success("All 10 parallel steps completed")


@workflow(name="parallel_10_sync_test", description="10 parallel sync steps")
class Parallel10SyncWorkflow(Workflow):
    @step(name="Sync 01", order=1, parallel_group="sync_pool")
    def s1(self, context):
        time.sleep(0.25)
        return self.success("done")

    @step(name="Sync 02", order=2, parallel_group="sync_pool")
    def s2(self, context):
        time.sleep(0.25)
        return self.success("done")

    @step(name="Sync 03", order=3, parallel_group="sync_pool")
    def s3(self, context):
        time.sleep(0.25)
        return self.success("done")

    @step(name="Sync 04", order=4, parallel_group="sync_pool")
    def s4(self, context):
        time.sleep(0.25)
        return self.success("done")

    @step(name="Sync 05", order=5, parallel_group="sync_pool")
    def s5(self, context):
        time.sleep(0.25)
        return self.success("done")

    @step(name="Sync 06", order=6, parallel_group="sync_pool")
    def s6(self, context):
        time.sleep(0.25)
        return self.success("done")

    @step(name="Sync 07", order=7, parallel_group="sync_pool")
    def s7(self, context):
        time.sleep(0.25)
        return self.success("done")

    @step(name="Sync 08", order=8, parallel_group="sync_pool")
    def s8(self, context):
        time.sleep(0.25)
        return self.success("done")

    @step(name="Sync 09", order=9, parallel_group="sync_pool")
    def s9(self, context):
        time.sleep(0.25)
        return self.success("done")

    @step(name="Sync 10", order=10, parallel_group="sync_pool")
    def s10(self, context):
        time.sleep(0.25)
        return self.success("done")


@pytest.mark.asyncio
async def test_10_parallel_async_steps_emit_nonblocking_statuses_and_barrier():
    events: List[Tuple[RunEventType, str | None]] = []

    async def on_event(ev):
        events.append((ev.event_type, ev.step_name))

    runner = WorkflowRunner(Parallel10AsyncWorkflow(), on_event=on_event)
    result = await runner.run(inputs={})

    assert result.success is True
    assert result.successful_steps == 11
    # Should complete near the slowest step (0.35s), far faster than sequential (~1.30s)
    assert result.total_time < 0.9

    started_names = [name for et, name in events if et == RunEventType.STEP_STARTED]
    finished_names = [name for et, name in events if et == RunEventType.STEP_FINISHED]

    assert len(started_names) == 11
    assert len(finished_names) == 11

    # Faster 0.05s step must emit STEP_FINISHED before slower 0.35s step finishes
    assert finished_names.index("Step 03 (0.05s)") < finished_names.index("Step 01 (0.35s)")
    assert finished_names.index("Step 02 (0.15s)") < finished_names.index("Step 01 (0.35s)")

    # Downstream 'Final Aggregate' must start ONLY AFTER the slowest step ('Step 01 (0.35s)') finishes
    slowest_finish_idx = events.index((RunEventType.STEP_FINISHED, "Step 01 (0.35s)"))
    agg_start_idx = events.index((RunEventType.STEP_STARTED, "Final Aggregate"))
    assert agg_start_idx > slowest_finish_idx


def test_websocket_streams_parallel_step_events_in_completion_order():
    """Verify /ws/runs/{run_id} delivers staggered parallel step_finished events without head-of-line blocking."""
    import json
    from fastapi.testclient import TestClient
    from valiantflow.api.app import create_valiant_app
    from valiantflow.api.routers.ws import ws_manager

    run_id = "run_ws_parallel_10"
    app = create_valiant_app(api_only=True)

    async def _on_event(ev):
        await ws_manager.broadcast(run_id, ev.model_dump())

    async def _run_and_broadcast():
        runner = WorkflowRunner(
            Parallel10AsyncWorkflow(),
            run_id=run_id,
            on_event=_on_event,
        )
        await runner.run(inputs={})

    asyncio.run(_run_and_broadcast())

    with TestClient(app) as client:
        with client.websocket_connect(f"/api/ws/runs/{run_id}") as ws:
            received = []
            while True:
                raw = ws.receive_text()
                ev = json.loads(raw)
                received.append((ev["event_type"], ev.get("step_name")))
                if ev["event_type"] == "run_finished":
                    break

    finished = [name for et, name in received if et == "step_finished"]
    assert len(finished) == 11
    assert finished.index("Step 03 (0.05s)") < finished.index("Step 01 (0.35s)")
    assert received.index(("step_started", "Final Aggregate")) > received.index(("step_finished", "Step 01 (0.35s)"))


@pytest.mark.asyncio
async def test_10_parallel_sync_steps_execute_concurrently_without_pool_queueing():
    runner = WorkflowRunner(Parallel10SyncWorkflow())
    result = await runner.run(inputs={})

    assert result.success is True
    assert result.successful_steps == 10
    # If thread pool had <10 workers, 10 x 0.25s sync sleeps would take >= 0.50s.
    # With max_workers=32, all 10 run concurrently in ~0.25s.
    assert result.total_time < 0.45
