"""
In-process asynchronous background scheduler for periodic cron workflows.
Runs self-contained within FastAPI async lifecycle with zero external broker dependencies.
"""
import asyncio
import logging
from datetime import datetime, timezone
from typing import Optional, Dict, Any, List, Set

from ..core.registry import registry
from ..core.runner import WorkflowRunner
from .cron_utils import compute_next_run_iso, validate_cron_expression
from ..persistence.database import (
    get_due_schedules,
    get_schedule,
    update_schedule_after_run,
    update_schedule,
    save_initial_run_record,
    save_run_result,
    normalize_environment,
    get_allowed_environment_ids,
)

logger = logging.getLogger("valiant.scheduler")


class AsyncScheduler:
    """
    Lightweight, partition-aware async scheduler that periodically evaluates
    registered schedules across DEV, UAT, and PROD databases.
    """

    def __init__(self, check_interval_seconds: int = 15):
        self.check_interval_seconds = check_interval_seconds
        self._running = False
        self._task: Optional[asyncio.Task] = None
        self._active_run_tasks: Set[asyncio.Task] = set()

    def start(self):
        """Start the background scheduler loop."""
        if self._running:
            return
        self._running = True
        self._task = asyncio.create_task(self._scheduler_loop())
        logger.info("Valiant AsyncScheduler started (interval: %ss)", self.check_interval_seconds)

    async def stop(self):
        """Gracefully stop the background scheduler loop."""
        self._running = False
        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        for t in list(self._active_run_tasks):
            if not t.done():
                t.cancel()
        logger.info("Valiant AsyncScheduler stopped")

    async def _scheduler_loop(self):
        """Main periodic polling loop."""
        # Initial brief wait on server startup to allow full DB initialization
        await asyncio.sleep(2)

        while self._running:
            try:
                await self._evaluate_due_schedules()
            except Exception as e:
                logger.error("Error during scheduler loop tick: %s", e, exc_info=True)

            try:
                await asyncio.sleep(self.check_interval_seconds)
            except asyncio.CancelledError:
                break

    async def _evaluate_due_schedules(self):
        """Scan active schedules across allowed environments and fire due tasks."""
        envs = get_allowed_environment_ids()
        now_iso = datetime.now(timezone.utc).isoformat()

        for env in envs:
            try:
                due_list = get_due_schedules(env=env, now_iso=now_iso)
                for sched in due_list:
                    # Double-check enabled status
                    if not sched.get("enabled"):
                        continue

                    try:
                        # Compute next execution time immediately to avoid double-firing
                        cron_expr = sched.get("cron_expression", "")
                        next_run_iso = compute_next_run_iso(cron_expr)
                        update_schedule(sched["id"], {"next_run_at": next_run_iso}, env=env)

                        # Trigger workflow asynchronously
                        task = asyncio.create_task(self._execute_scheduled_workflow(sched, env))
                        self._active_run_tasks.add(task)
                        task.add_done_callback(self._active_run_tasks.discard)
                    except Exception as sched_err:
                        logger.error("Failed to evaluate schedule '%s' in env '%s': %s", sched.get("id"), env, sched_err)
            except Exception as env_err:
                logger.error("Failed to check due schedules for env '%s': %s", env, env_err)

    async def _execute_scheduled_workflow(
        self,
        schedule: Dict[str, Any],
        env: str,
        run_in_background: bool = False,
    ) -> Optional[str]:
        """Instantiate workflow, execute via WorkflowRunner, and persist result."""
        sched_id = schedule["id"]
        sched_name = schedule["name"]
        wf_name = schedule["workflow_name"]
        inputs = schedule.get("inputs") or {}

        workflow_instance = registry.get_instance(wf_name)
        if not workflow_instance:
            registry.discover()
            workflow_instance = registry.get_instance(wf_name)
        if not workflow_instance:
            logger.warning("Scheduled workflow '%s' not found in registry (schedule: %s)", wf_name, sched_id)
            update_schedule_after_run(sched_id, "unknown", "failed", None, env=env)
            return None

        from ..core.runner import _ACTIVE_RUNNERS
        from ..api.routers.ws import ws_manager

        async def _on_event(event):
            await ws_manager.broadcast(runner.run_id, event.model_dump())

        runner = WorkflowRunner(
            workflow=workflow_instance,
            on_event=_on_event,
            environment=env,
            profile=env,
            stop_on_failure=True
        )

        triggered_by = f"cron: {sched_name}"
        logger.info("Triggering scheduled run %s for '%s' in %s", runner.run_id, wf_name, env)

        initial_steps = []
        for cfg, _ in workflow_instance.get_steps():
            initial_steps.append({
                "name": cfg.name,
                "order": cfg.order,
                "tags": cfg.tags,
                "parallel_group": cfg.parallel_group,
                "requires": list(cfg.requires),
                "condition": cfg.condition,
                "status": "pending",
                "requires_approval": getattr(cfg, "requires_approval", False),
                "approval_prompt": getattr(cfg, "approval_prompt", None),
                "success": False,
                "reused": False,
                "skipped": False,
                "time_taken": 0.0,
                "message": "Approval required before execution" if getattr(cfg, "requires_approval", False) else "Waiting in queue",
            })
        runner.initial_steps = initial_steps
        save_initial_run_record(
            run_id=runner.run_id,
            workflow_name=wf_name,
            inputs=inputs,
            triggered_by=triggered_by,
            initial_steps=initial_steps,
            env=env,
            profile=env,
        )
        _ACTIVE_RUNNERS[runner.run_id] = runner

        async def _run_and_finalize() -> Optional[str]:
            try:
                result = await runner.run(inputs)
                save_run_result(result, inputs, triggered_by=triggered_by, env=env)
                status = "completed" if result.success else "failed"
                update_schedule_after_run(sched_id, runner.run_id, status, None, env=env)
                return runner.run_id
            except Exception as e:
                logger.error("Execution error in scheduled run %s: %s", runner.run_id, e, exc_info=True)
                update_schedule_after_run(sched_id, runner.run_id, "failed", None, env=env)
                return runner.run_id
            finally:
                _ACTIVE_RUNNERS.pop(runner.run_id, None)

        if run_in_background:
            task = asyncio.create_task(_run_and_finalize())
            self._active_run_tasks.add(task)
            task.add_done_callback(self._active_run_tasks.discard)
            return runner.run_id

        return await _run_and_finalize()

    async def trigger_now(
        self,
        schedule_id: str,
        env: str = "dev",
        run_in_background: bool = False,
    ) -> Optional[str]:
        """Manually trigger a schedule immediately out-of-band."""
        sched = get_schedule(schedule_id, env=env)
        if not sched:
            return None
        return await self._execute_scheduled_workflow(
            sched,
            env=env,
            run_in_background=run_in_background,
        )


# Global singleton scheduler instance
scheduler = AsyncScheduler(check_interval_seconds=15)
