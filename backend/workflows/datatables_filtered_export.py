"""
DataTables Parallel Filtered CSV Export Workflow (Playwright Codegen Example)
=============================================================================
Demonstrates converting a recorded ``playwright codegen`` script into a
parallel Valiant workflow that accepts two filter inputs, launches two
isolated Playwright browser contexts concurrently via ``asyncio.gather``,
downloads both filtered CSVs into ``.valiant/artifacts/{env}/{run_id}/``,
and combines them with Polars for dual-tier UI table preview.

CLI Examples
------------
Run with default filters (``Tokyo`` and ``London``):
  ``valiant run datatables_filtered_export --env dev``

Run with custom filters and visible browsers:
  ``valiant run datatables_filtered_export --env dev --set search_query_1=Tokyo --set "search_query_2=San Francisco" --set headless=false``
"""
import asyncio
import re
from typing import Any, Dict, List

import polars as pl

from backend.valiant import (
    BrowserHelper,
    InputField,
    InputType,
    StepResult,
    Workflow,
    WorkflowContext,
    step,
    workflow,
)


def _safe_slug(value: str, fallback: str = "all") -> str:
    cleaned = re.sub(r"[^\w\-]+", "_", (value or "").strip()).strip("_")
    return cleaned.lower() or fallback


def _parse_bool(value: Any, default: bool = True) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in ("false", "0", "no", "off", ""):
            return False
        if lowered in ("true", "1", "yes", "on"):
            return True
    return bool(value)


@workflow(
    name="datatables_filtered_export",
    description=(
        "Filter a public DataTables report using two search queries in parallel, "
        "download both filtered CSVs into run artifacts, and combine them with Polars."
    ),
    tags=["browser", "playwright", "codegen", "csv", "polars", "parallel"],
)
class DataTablesFilteredExportWorkflow(Workflow):
    name = "DataTables Parallel Filtered CSV Export"
    description = (
        "Example workflow converted from `playwright codegen`: filters a web table by "
        "two search queries in parallel, exports 2 CSVs into run artifacts, and renders a combined Polars preview."
    )
    version = "1.1.0"
    tags = ["browser", "playwright", "codegen", "csv", "polars", "parallel"]
    is_default = True

    target_url: str = "https://datatables.net/examples/buttons/html5/simple.html"
    search_query_1: str = InputField(
        name="search_query_1",
        type=InputType.TEXT,
        required=True,
        default="Tokyo",
        label="Search Filter 1",
        help_text="First filter term applied and exported in parallel.",
    )
    search_query_2: str = InputField(
        name="search_query_2",
        type=InputType.TEXT,
        required=True,
        default="London",
        label="Search Filter 2",
        help_text="Second filter term applied and exported in parallel.",
    )
    headless: bool = True

    @step("Filter & Download 2 CSVs in Parallel", order=1, timeout=120.0, tags=["browser", "download", "parallel"])
    async def filter_and_download_parallel(self, context: WorkflowContext) -> StepResult:
        """Open two isolated browser contexts concurrently, filter each, and save distinct CSV files."""
        target_url = str(
            context.get("target_url")
            or "https://datatables.net/examples/buttons/html5/simple.html"
        )
        query_1 = str(context.get("search_query_1") or "").strip()
        query_2 = str(context.get("search_query_2") or "").strip()
        headless = _parse_bool(context.get("headless", True), default=True)

        if not query_1 or not query_2:
            return self.failure("Both 'search_query_1' and 'search_query_2' inputs are required.")

        artifacts_dir = BrowserHelper.get_artifacts_dir(context=context)

        async def _export_single(browser: Any, slot: int, query: str) -> Dict[str, Any]:
            browser_ctx = await BrowserHelper.new_context(browser, record_trace=True)
            try:
                page = await browser_ctx.new_page()
                page_check = await BrowserHelper.goto_and_check(
                    page,
                    target_url,
                    expect_selector="table.dataTable",
                    context=context,
                )
                if not page_check.get("ok"):
                    raise RuntimeError(
                        f"Target page returned HTTP {page_check['status']} at {page_check['url']}"
                    )

                context.log(f"[FILTER #{slot}] Applying search filter: '{query}'")
                search_box = page.get_by_role("searchbox", name="Search:")
                await search_box.click()
                await search_box.fill(query)
                await search_box.press("Enter")

                dest_path = artifacts_dir / f"export_{slot}_{_safe_slug(query)}.csv"
                download_meta = await BrowserHelper.wait_and_download(
                    page,
                    trigger=page.get_by_role("button", name="CSV"),
                    save_as=dest_path,
                    context=context,
                )
                return {
                    **download_meta,
                    "slot": slot,
                    "search_query": query,
                }
            finally:
                await browser_ctx.close()

        async with BrowserHelper.session(headless=headless) as browser:
            downloads: List[Dict[str, Any]] = list(
                await asyncio.gather(
                    _export_single(browser, 1, query_1),
                    _export_single(browser, 2, query_2),
                )
            )

        total_bytes = sum(int(d.get("size_bytes", 0)) for d in downloads)
        context["downloaded_files"] = downloads
        res = self.success(
            f"Downloaded {len(downloads)} filtered CSV files in parallel ({total_bytes} bytes total)",
            data={"files": downloads, "total_bytes": total_bytes},
        )
        res.add_metric("files_downloaded", len(downloads))
        res.add_metric("total_bytes", total_bytes)
        res.add_metric("search_query_1", query_1)
        res.add_metric("search_query_2", query_2)
        return res

    @step("Parse & Combine CSVs with Polars", order=2, timeout=30.0, tags=["polars", "tabular"])
    def parse_and_combine_csvs(self, context: WorkflowContext) -> StepResult:
        """Load both downloaded CSVs into Polars, strip footer headers, tag with filter query, and combine."""
        downloads: List[Dict[str, Any]] = context.get("downloaded_files") or []
        if len(downloads) != 2:
            return self.failure(f"Expected 2 downloaded CSV files in context, found {len(downloads)}.")

        frames: List[pl.DataFrame] = []
        for dl in downloads:
            csv_path = dl.get("path")
            query = str(dl.get("search_query") or "")
            if not csv_path:
                return self.failure(f"Missing path for download slot {dl.get('slot')}.")
            df = pl.read_csv(csv_path)
            # DataTables HTML5 CSV export appends the <tfoot> row repeating column headers
            if df.height > 0 and [str(v) for v in df.row(-1)] == list(df.columns):
                df = df.slice(0, df.height - 1)
            df = df.with_columns(pl.lit(query).alias("filter_query"))
            context.log(
                f"[POLARS] Loaded {df.height} row(s) x {df.width} col(s) for '{query}' from {csv_path}"
            )
            frames.append(df)

        combined_df = pl.concat(frames, how="vertical_relaxed")
        res = self.success(
            f"Parsed & combined {combined_df.height} total row(s) from {len(downloads)} CSV files",
            data=combined_df,
        )
        res.add_metric("total_rows", combined_df.height)
        res.add_metric("column_count", combined_df.width)
        return res
