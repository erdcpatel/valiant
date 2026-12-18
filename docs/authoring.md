# Authoring Workflows

ValiantFlow supports two authoring styles — **functional micro-workflows** for concise pipelines and **class-based workflows** for larger automations with custom resolvers or lifecycle hooks. Both import strictly from `valiantflow`.

## Functional Style

Create a workflow instance with `workflow(...)` and attach steps with `@wf.step` and `@wf.approval`:

```python
import polars as pl
from valiantflow import workflow

wf = workflow(
    "telemetry_pipeline",
    description="Process and audit device telemetry",
    tags=["data", "telemetry"],
)

@wf.step("Ingest Batch")
def ingest(batch_id: str = "BATCH-01", count: int = 50):
    return f"Ingested {count} records for {batch_id}"

@wf.approval("Operator Gate", prompt="Review batch before generating report?")
def signoff():
    pass

@wf.step("Build Report")
def build_report(count: int = 50):
    return pl.DataFrame({
        "device_id": [f"DEV-{i}" for i in range(count)],
        "status": ["healthy" if i % 4 else "degraded" for i in range(count)],
    })
```

You can also chain `.input(...)` and `.profile(...)` on `wf` when you want explicit `InputField` metadata or environment preset values.

## Class-Based Style

Subclass `Workflow` and decorate it with `@workflow(...)`. Type-annotated class attributes automatically become validated inputs and UI form fields:

```python
from typing import Literal
from valiantflow import Workflow, step, workflow

@workflow(name="customer_onboarding", description="Provision a new customer workspace")
class CustomerOnboarding(Workflow):
    name = "Customer Onboarding"
    tags = ["customers", "onboarding"]

    customer_name: str
    admin_email: str
    tier: Literal["standard", "enterprise"] = "standard"
    send_welcome: bool = True

    @step("Validate Customer")
    def validate_customer(self, customer_name: str):
        return f"Verified {customer_name}"

    @step("Provision Workspace")
    async def provision_workspace(self, ctx, tier: str):
        ctx["workspace_id"] = "ws_84920"
        ctx.log(f"Provisioned {tier} workspace")
        return {"workspace_id": "ws_84920"}

    @step("Send Welcome Email", condition="send_welcome")
    def send_welcome_email(self, admin_email: str):
        return f"Welcome email sent to {admin_email}"
```

For advanced input features (cascading dropdowns, shared config, `advanced=True`), override `inputs(self) -> list[InputField]` as shown in [Inputs & Config](inputs-and-config.md).

Class-based workflows also support optional `setup(self, context)` and `teardown(self, context)` hooks, plus explicit result helpers: `self.success(...)`, `self.failure(...)`, and `self.skip(...)`.

## Parameter Injection & Return Values

Step functions can be synchronous (`def`) or asynchronous (`async def`). The runner automatically injects:

- `ctx` or `context`: the step-scoped `WorkflowContext`.
- Any named parameter matching a workflow input or a key written to `ctx` by an earlier step.

Return values are wrapped automatically into a `StepResult`:

| Return Type | Behavior |
| :--- | :--- |
| `StepResult` | Used directly (`self.success()`, `self.failure()`, `self.skip()`). |
| `polars.DataFrame` | Stored as a dual-tier interactive preview + Parquet artifact. |
| `dict` / `list` | Stored as structured step `data`. |
| `str` | Stored as the step `message`. |
| `bool` | `True` succeeds; `False` marks the step failed. |
| `None` | Marks the step succeeded with a default message. |

## Working with `WorkflowContext`

Every step receives a scoped view of `WorkflowContext` that tracks reads, writes, and deletes for live data lineage:

```python
@wf.step("Run Build")
async def run_build(ctx, repo_dir: str):
    ctx.log("Starting Maven build")
    result = await ctx.exec(["mvn", "test"], cwd=repo_dir, timeout=300)
    if not result.success:
        raise RuntimeError(result.stderr)

    # Mark sensitive values so they are redacted in logs, DB, and reports
    ctx.set("deploy_token", "secret-value", sensitive=True)
    return {"exit_code": result.exit_code, "duration": result.duration}
```

Key context methods:

- `ctx[key]`, `ctx.get(key, default)`, `ctx.set(key, value, sensitive=False)`, `ctx.mark_sensitive(key)`
- `ctx.log(message)` — writes to the per-run `.log` file and streams over WebSockets.
- `await ctx.exec(command, cwd=None, env=None, timeout=None, stream_logs=True)` — cross-platform async subprocess execution with live streaming and process-tree cancellation.
- `await ctx.poll_until(check_target, predicate=None, timeout=600.0, interval=10.0, description="Polling...")` — polls a callable or HTTP URL until `predicate` returns `True`.

## Parallel Execution

Steps with the same `parallel_group` name that appear consecutively in step order run concurrently via `asyncio.gather`:

```python
@step("Check API", order=10, parallel_group="health")
async def check_api(self, ctx):
    return "API healthy"

@step("Check Database", order=20, parallel_group="health")
async def check_db(self, ctx):
    return "DB healthy"

@step("Publish Summary", order=30, requires=["Check API", "Check Database"])
def publish_summary(self, ctx):
    return "All checks passed"
```

Because each step receives a scoped context, concurrent reads and writes retain accurate per-step lineage.

## Dependencies, Conditions, Retries & Timeouts

Configure execution controls directly on `@step(...)` or `@wf.step(...)`:

| Parameter | Default | Behavior |
| :--- | :--- | :--- |
| `order` | auto (`10, 20, ...`) | Explicit integer order for step sequencing. |
| `requires` | `[]` | List of upstream step names that must succeed; otherwise the step is skipped. |
| `condition` | `None` | Context or input key name; if `ctx.get(condition)` is falsy, the step is skipped. |
| `retries` | `0` | Number of retry attempts after an initial failure (`retries + 1` total attempts). |
| `timeout` | `60.0` | Per-attempt timeout in seconds before failing the attempt. |
| `parallel_group` | `None` | Group name for concurrent execution of adjacent steps. |
| `requires_approval` | `False` | Pauses execution before running the step until an operator approves or rejects. |
| `approval_prompt` | `None` | Message displayed to the approving operator. |
| `approval_roles` | `[]` | Optional role labels stored as step metadata (runtime `prod` approvals enforce `operator` or `admin` sessions). |

```python
@step("Sync Inventory", timeout=120.0, retries=2, requires=["Authenticate"])
async def sync_inventory(self, ctx):
    ...
```

## Built-in Tool Helpers

Import reusable DevOps and portal automation helpers lazily from `valiantflow`:

```python
from valiantflow import GitHelper, MavenHelper, DockerHelper, BrowserHelper, CredentialHelper
```

- `GitHelper`, `MavenHelper`, `DockerHelper`: cross-platform local DevOps helpers built on `ctx.exec`.
- `BrowserHelper`: deterministic Playwright automation with session reuse, artifact downloads, and automatic failure screenshots/traces.
- `CredentialHelper`: OS-native credential retrieval via `keyring`. See [Operating ValiantFlow](operating.md#credentials).
