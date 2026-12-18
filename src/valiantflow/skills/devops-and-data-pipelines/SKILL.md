---
name: devops-and-data-pipelines
description: Building cross-platform DevOps automations (Git, Maven, Docker, subprocesses, polling) and Polars tabular pipelines in ValiantFlow
---

# DevOps & Polars Data Pipelines Guide

Use this skill when building workflows that run local/CI CLI tools (`git`, `mvn`, `docker`, `npm`), poll async deployments, or transform tabular datasets.

---

## 1. Cross-Platform Subprocess Execution (`context.exec`)

Always use `await context.exec(...)` instead of `subprocess.run` or `os.system` so ValiantFlow handles:
- **Windows & POSIX binary resolution** (`shutil.which` resolves `mvn.cmd`, `npm.cmd`, etc. automatically)
- **Real-time WebSocket log streaming** + untruncated `.valiant/logs/{env}/{run_id}.log` capture
- **Clean process-tree cancellation** (`taskkill /F /T` on Windows, `os.killpg` on POSIX)

```python
from valiantflow import workflow

wf = workflow("build_and_test", description="Cross-platform build pipeline")

@wf.step("Run Tests")
async def run_tests(ctx):
    res = await ctx.exec(["pytest", "tests/", "-q"], timeout=120, stream_logs=True)
    if not res.success:
        raise RuntimeError(f"Tests failed (exit {res.exit_code}): {res.stderr}")
    return {"exit_code": res.exit_code, "duration": res.duration}
```

---

## 2. Non-Blocking Deployment Polling (`context.poll_until`)

Never block worker threads with `time.sleep(...)`. Use `await context.poll_until(...)`:

```python
@wf.step("Wait for Service Health")
async def wait_for_health(ctx, health_url: str = "http://127.0.0.1:8000/api/health"):
    ok = await ctx.poll_until(
        health_url,
        predicate=lambda status, body: status == 200,
        timeout=60.0,
        interval=2.0,
    )
    if not ok:
        raise TimeoutError(f"Service did not become healthy at {health_url}")
    return {"healthy": True}
```

---

## 3. Built-In DevOps Helpers (`GitHelper`, `MavenHelper`, `DockerHelper`)

```python
from valiantflow import GitHelper, MavenHelper, DockerHelper
```

- `GitHelper`: branch checkout, status, diff, commit, and tag helpers.
- `MavenHelper`: `pom.xml` version inspection/bumping and cross-platform Maven goals.
- `DockerHelper`: image build, tag, and base-image inspection helpers.

---

## 4. Tabular Data Engine (Polars Exclusively — Never Pandas)

Return a `polars.DataFrame` or `polars.LazyFrame` directly from any step. ValiantFlow automatically:
1. Embeds a compact 50-row preview in `StepResult.tabular_data` for instant UI rendering.
2. Writes the full dataset zero-copy to `.valiant/artifacts/{env}/{run_id}/{step_name}.parquet` for `<5ms` search/sort/pagination and `CSV`/`Parquet`/`JSON` export.

```python
import polars as pl
from valiantflow import workflow

wf = workflow("sales_etl", description="Aggregate orders with Polars")

@wf.step("Aggregate Orders")
def aggregate_orders(min_amount: float = 10.0) -> pl.DataFrame:
    df = pl.DataFrame({
        "region": ["us-east", "eu-west", "us-east"],
        "amount": [125.0, 8.5, 42.0],
    })
    return df.filter(pl.col("amount") >= min_amount).group_by("region").agg(
        pl.len().alias("order_count"),
        pl.col("amount").sum().alias("total_amount"),
    )
```
