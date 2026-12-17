"""
DataTables Filtered CSV Export Workflow (Playwright Codegen Example)
====================================================================
Demonstrates converting a recorded ``playwright codegen`` script into a
production Valiant workflow:

1. Navigate to a public filterable DataTable (no login required)
2. Apply a parameterized search filter (``search_query``)
3. Export and download the filtered rows as CSV into ``.valiant/artifacts/{env}/{run_id}/``
4. Parse the downloaded CSV with Polars for dual-tier UI table preview and Parquet export

CLI Examples
------------
Run with default filter (``Tokyo``):
  ``valiant run datatables_filtered_export --env dev``

Run with custom filter and visible browser:
  ``valiant run datatables_filtered_export --env dev --set search_query=London --set headless=false``
"""
from typing import Any, Dict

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
        "Filter a public DataTables report using a parameterized search query, "
        "download the filtered CSV into run artifacts, and preview it with Polars."
    ),
    tags=["browser", "playwright", "codegen", "csv", "polars"],
)
class DataTablesFilteredExportWorkflow(Workflow):
    name = "DataTables Filtered CSV Export"
    description = (
        "Example workflow converted from `playwright codegen`: filters a web table by "
        "search_query, exports CSV into run artifacts, and renders a Polars table preview."
    )
    version = "1.0.0"
    tags = ["browser", "playwright", "codegen", "csv", "polars"]
    is_default = True

    target_url: str = "https://datatables.net/examples/buttons/html5/simple.html"
    search_query: str = InputField(
        name="search_query",
        type=InputType.TEXT,
        required=False,
        default="Tokyo",
        label="Search Filter",
        help_text="Filter term typed into the DataTables Search box before CSV export.",
    )
    headless: bool = True

    @step("Filter Table & Download CSV", order=1, timeout=90.0, tags=["browser", "download"])
    async def filter_and_download_csv(self, context: WorkflowContext) -> StepResult:
        """Apply the recorded search filter and download the filtered CSV via BrowserHelper."""
        target_url = str(
            context.get("target_url")
            or "https://datatables.net/examples/buttons/html5/simple.html"
        )
        search_query = str(context.get("search_query") or "").strip()
        headless = _parse_bool(context.get("headless", True), default=True)

        async with BrowserHelper.session(headless=headless) as browser:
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
                    return self.failure(
                        f"Target page returned HTTP {page_check['status']} at {page_check['url']}",
                        data=page_check,
                    )

                if search_query:
                    context.log(f"[FILTER] Applying search filter: '{search_query}'")
                    search_box = page.get_by_role("searchbox", name="Search:")
                    await search_box.click()
                    await search_box.fill(search_query)
                    await search_box.press("Enter")

                download_meta: Dict[str, Any] = await BrowserHelper.wait_and_download(
                    page,
                    trigger=page.get_by_role("button", name="CSV"),
                    context=context,
                )
            finally:
                await browser_ctx.close()

        context["downloaded_file"] = download_meta
        res = self.success(
            f"Downloaded '{download_meta['filename']}' ({download_meta['size_bytes']} bytes)",
            data=download_meta,
        )
        res.add_metric("filename", download_meta["filename"])
        res.add_metric("size_bytes", download_meta["size_bytes"])
        res.add_metric("search_query", search_query or "(none)")
        return res

    @step("Parse CSV with Polars", order=2, timeout=30.0, tags=["polars", "tabular"])
    def parse_csv_with_polars(self, context: WorkflowContext) -> StepResult:
        """Load the downloaded CSV into a Polars DataFrame for dual-tier UI preview & Parquet."""
        download_meta = context.get("downloaded_file") or {}
        csv_path = download_meta.get("path")
        if not csv_path:
            return self.failure("No downloaded CSV path found in workflow context.")

        df = pl.read_csv(csv_path)
        # DataTables HTML5 CSV export appends the <tfoot> row repeating column headers
        if df.height > 0 and [str(v) for v in df.row(-1)] == list(df.columns):
            df = df.slice(0, df.height - 1)
        context.log(
            f"[POLARS] Loaded {df.height} row(s) x {df.width} column(s) from {csv_path}"
        )

        res = self.success(
            f"Parsed {df.height} filtered row(s) from '{download_meta.get('filename')}'",
            data=df,
        )
        res.add_metric("row_count", df.height)
        res.add_metric("column_count", df.width)
        return res
