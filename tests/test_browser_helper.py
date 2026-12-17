"""
Unit and integration tests for BrowserHelper (backend/valiant/tools/browser.py)
and the portal_log_download workflow.
"""
import asyncio
import functools
import http.server
import socketserver
import threading
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from backend.valiant.core.context import WorkflowContext
from backend.valiant.core.models import InputType
from backend.valiant.core.registry import WorkflowRegistry
from backend.valiant.tools.browser import BrowserDependencyError, BrowserHelper


def _playwright_chromium_ready() -> bool:
    if not BrowserHelper.is_playwright_available():
        return False
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw:
            exe = Path(pw.chromium.executable_path)
            return exe.exists()
    except Exception:
        return False


def _make_mock_page(url: str = "https://portal.example.com/dashboard", title: str = "Portal Dashboard"):
    tracing = MagicMock()
    tracing.start = AsyncMock()
    tracing.stop = AsyncMock()

    browser_ctx = MagicMock()
    browser_ctx.tracing = tracing
    browser_ctx._valiant_tracing_active = True
    browser_ctx.storage_state = AsyncMock()

    page = MagicMock()
    page.url = url
    page.context = browser_ctx
    page.goto = AsyncMock(return_value=SimpleNamespace(status=200))
    page.fill = AsyncMock()
    page.click = AsyncMock()
    page.wait_for_url = AsyncMock()
    page.wait_for_selector = AsyncMock()
    page.wait_for_load_state = AsyncMock()
    page.title = AsyncMock(return_value=title)
    page.screenshot = AsyncMock()
    return page, browser_ctx, tracing


@pytest.mark.anyio
async def test_launch_passes_headless_and_channel():
    mock_browser = MagicMock()
    mock_browser.close = AsyncMock()

    mock_chromium = MagicMock()
    mock_chromium.launch = AsyncMock(return_value=mock_browser)

    mock_pw = MagicMock()
    mock_pw.chromium = mock_chromium
    mock_pw.stop = AsyncMock()

    mock_factory = MagicMock()
    mock_factory.return_value.start = AsyncMock(return_value=mock_pw)

    with patch.object(BrowserHelper, "_import_async_playwright", return_value=mock_factory):
        browser = await BrowserHelper.launch(headless=False, channel="msedge")
        assert browser is mock_browser
        mock_chromium.launch.assert_awaited_once_with(headless=False, channel="msedge")

        await BrowserHelper.close(browser)
        mock_browser.close.assert_awaited_once()
        mock_pw.stop.assert_awaited_once()


@pytest.mark.anyio
async def test_launch_missing_playwright_raises_clear_error():
    with patch.dict("sys.modules", {"playwright": None, "playwright.async_api": None}):
        with pytest.raises(BrowserDependencyError) as exc_info:
            await BrowserHelper.launch()
        assert "pip install playwright && playwright install chromium" in str(exc_info.value)


@pytest.mark.anyio
async def test_launch_missing_browser_binary_raises_clear_error():
    mock_chromium = MagicMock()
    mock_chromium.launch = AsyncMock(
        side_effect=RuntimeError("Executable doesn't exist at /path/to/chromium")
    )
    mock_pw = MagicMock()
    mock_pw.chromium = mock_chromium
    mock_pw.stop = AsyncMock()

    mock_factory = MagicMock()
    mock_factory.return_value.start = AsyncMock(return_value=mock_pw)

    with patch.object(BrowserHelper, "_import_async_playwright", return_value=mock_factory):
        with pytest.raises(BrowserDependencyError) as exc_info:
            await BrowserHelper.launch()
        assert "playwright install chromium" in str(exc_info.value)
        mock_pw.stop.assert_awaited_once()


@pytest.mark.anyio
async def test_new_context_loads_existing_storage_state_and_starts_trace(tmp_path):
    state_file = tmp_path / "portal.json"
    state_file.write_text('{"cookies": [], "origins": []}', encoding="utf-8")

    mock_ctx = MagicMock()
    mock_ctx.tracing = MagicMock()
    mock_ctx.tracing.start = AsyncMock()

    mock_browser = MagicMock()
    mock_browser.new_context = AsyncMock(return_value=mock_ctx)

    ctx = await BrowserHelper.new_context(
        mock_browser,
        storage_state=state_file,
        record_trace=True,
    )
    assert ctx is mock_ctx
    mock_browser.new_context.assert_awaited_once_with(
        accept_downloads=True,
        storage_state=str(state_file),
    )
    mock_ctx.tracing.start.assert_awaited_once_with(
        screenshots=True,
        snapshots=True,
        sources=False,
    )


@pytest.mark.anyio
async def test_save_auth_state_creates_parent_and_persists(tmp_path):
    import os
    import stat

    target = tmp_path / "nested" / "auth" / "portal.json"

    async def fake_storage_state(path: str):
        Path(path).write_text('{"cookies": []}', encoding="utf-8")

    mock_ctx = MagicMock()
    mock_ctx.storage_state = AsyncMock(side_effect=fake_storage_state)

    saved = await BrowserHelper.save_auth_state(mock_ctx, target)
    assert saved == target
    assert target.parent.exists()
    mock_ctx.storage_state.assert_awaited_once_with(path=str(target))
    if os.name != "nt":
        assert stat.S_IMODE(target.stat().st_mode) == 0o600


@pytest.mark.anyio
async def test_launch_cancellation_stops_playwright():
    mock_chromium = MagicMock()
    mock_chromium.launch = AsyncMock(side_effect=asyncio.CancelledError())
    mock_pw = MagicMock()
    mock_pw.chromium = mock_chromium
    mock_pw.stop = AsyncMock()

    mock_factory = MagicMock()
    mock_factory.return_value.start = AsyncMock(return_value=mock_pw)

    with patch.object(BrowserHelper, "_import_async_playwright", return_value=mock_factory):
        with pytest.raises(asyncio.CancelledError):
            await BrowserHelper.launch()
        mock_pw.stop.assert_awaited_once()


@pytest.mark.anyio
async def test_login_form_redacts_password_from_playwright_error(tmp_path):
    page, _, _ = _make_mock_page()
    secret = "TopSecretPortalPass#99"
    page.fill = AsyncMock(
        side_effect=[None, RuntimeError(f"Locator.fill failed for value '{secret}'")]
    )
    selectors = {
        "username": "#username",
        "password": "#password",
        "submit": "button[type='submit']",
    }

    with pytest.raises(RuntimeError) as exc_info:
        await BrowserHelper.login_form(
            page,
            url="https://portal.example.com/login",
            username="alice",
            password=secret,
            selectors=selectors,
            artifacts_dir=tmp_path,
        )
    assert secret not in str(exc_info.value)
    assert "********" in str(exc_info.value)


@pytest.mark.anyio
async def test_login_form_success():
    page, _, _ = _make_mock_page(url="https://portal.example.com/secure", title="Secure Area")
    selectors = {
        "username": "#username",
        "password": "#password",
        "submit": "button[type='submit']",
        "post_login_url": "**/secure",
        "post_login_selector": ".flash.success",
    }

    result = await BrowserHelper.login_form(
        page,
        url="https://portal.example.com/login",
        username="tomsmith",
        password="SuperSecretPassword!",
        selectors=selectors,
    )

    assert result["authenticated"] is True
    assert result["url"] == "https://portal.example.com/secure"
    assert result["title"] == "Secure Area"
    page.goto.assert_awaited_once()
    page.fill.assert_any_await("#username", "tomsmith", timeout=30000.0)
    page.fill.assert_any_await("#password", "SuperSecretPassword!", timeout=30000.0)
    page.click.assert_awaited_once_with("button[type='submit']", timeout=30000.0)
    page.wait_for_url.assert_awaited_once_with("**/secure", timeout=30000.0)
    page.wait_for_selector.assert_awaited_once_with(".flash.success", timeout=30000.0)


@pytest.mark.anyio
async def test_login_form_captures_screenshot_and_trace_on_error(tmp_path):
    page, _, tracing = _make_mock_page()
    page.wait_for_selector = AsyncMock(side_effect=TimeoutError("Timed out waiting for post-login"))

    selectors = {
        "username": "#username",
        "password": "#password",
        "submit": "button[type='submit']",
        "post_login_selector": ".dashboard",
    }

    with pytest.raises(TimeoutError):
        await BrowserHelper.login_form(
            page,
            url="https://portal.example.com/login",
            username="alice",
            password="wrong",
            selectors=selectors,
            artifacts_dir=tmp_path,
        )

    page.screenshot.assert_awaited_once()
    tracing.stop.assert_awaited_once()
    screenshot_arg = page.screenshot.call_args.kwargs["path"]
    trace_arg = tracing.stop.call_args.kwargs["path"]
    assert str(tmp_path) in screenshot_arg and screenshot_arg.endswith(".png")
    assert str(tmp_path) in trace_arg and trace_arg.endswith("_trace.zip")


@pytest.mark.anyio
async def test_wait_and_download_saves_to_default_artifacts_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("VALIANT_ARTIFACT_DIR", str(tmp_path / "artifacts"))
    page, _, _ = _make_mock_page()

    async def fake_save_as(dest: str):
        Path(dest).write_text("col1,col2\n1,2\n", encoding="utf-8")

    mock_download = MagicMock()
    mock_download.suggested_filename = "daily_report.csv"
    mock_download.save_as = AsyncMock(side_effect=fake_save_as)

    download_future: asyncio.Future = asyncio.get_running_loop().create_future()
    download_future.set_result(mock_download)

    @asynccontextmanager
    async def fake_expect_download(timeout=60000.0):
        yield SimpleNamespace(value=download_future)

    page.expect_download = fake_expect_download

    ctx = WorkflowContext()
    ctx._environment = "dev"
    ctx._run_id = "run_dl_42"

    meta = await BrowserHelper.wait_and_download(
        page,
        trigger="#export-csv",
        context=ctx,
    )

    saved_path = Path(meta["path"])
    assert saved_path.exists()
    assert saved_path.name == "daily_report.csv"
    assert "dev/run_dl_42/daily_report.csv" in meta["path"]
    assert meta["size_bytes"] == len("col1,col2\n1,2\n")
    page.click.assert_awaited_once_with("#export-csv", timeout=60000.0)


@pytest.mark.anyio
async def test_wait_and_download_saves_to_explicit_path(tmp_path):
    page, _, _ = _make_mock_page()
    explicit_dest = tmp_path / "custom" / "audit.log"

    async def fake_save_as(dest: str):
        Path(dest).write_text("audit ok", encoding="utf-8")

    mock_download = MagicMock()
    mock_download.suggested_filename = "server.log"
    mock_download.save_as = AsyncMock(side_effect=fake_save_as)

    download_future: asyncio.Future = asyncio.get_running_loop().create_future()
    download_future.set_result(mock_download)

    @asynccontextmanager
    async def fake_expect_download(timeout=60000.0):
        yield SimpleNamespace(value=download_future)

    page.expect_download = fake_expect_download

    meta = await BrowserHelper.wait_and_download(
        page,
        trigger="#dl",
        save_as=explicit_dest,
    )

    assert Path(meta["path"]) == explicit_dest
    assert explicit_dest.read_text(encoding="utf-8") == "audit ok"
    assert meta["size_bytes"] == 8


@pytest.mark.anyio
async def test_goto_and_check_returns_title_and_status():
    page, _, _ = _make_mock_page(url="https://example.com/", title="Example Domain")
    result = await BrowserHelper.goto_and_check(
        page,
        "https://example.com",
        expect_selector="h1",
    )

    assert result["ok"] is True
    assert result["status"] == 200
    assert result["title"] == "Example Domain"
    page.wait_for_selector.assert_awaited_once_with("h1", timeout=30000.0)


def test_portal_log_download_workflow_discovery_and_inputs():
    reg = WorkflowRegistry()
    reg.discover()
    all_wfs = reg.list_workflows(include_defaults=True)

    assert "portal_log_download" in all_wfs
    meta = all_wfs["portal_log_download"]
    assert meta["is_default"] is True

    wf_cls = reg.get("portal_log_download")
    instance = wf_cls()
    inputs_by_name = {f.name: f for f in instance.inputs()}

    assert inputs_by_name["portal_url"].type == InputType.TEXT
    assert inputs_by_name["auth_mode"].type == InputType.SELECT
    assert set(inputs_by_name["auth_mode"].options or []) == {
        "none",
        "form",
        "credential_manager",
        "sso",
    }
    assert inputs_by_name["credential_target"].type == InputType.TEXT
    assert inputs_by_name["password"].type == InputType.PASSWORD
    assert inputs_by_name["password"].sensitive is True
    assert inputs_by_name["headless"].type == InputType.CHECKBOX
    assert inputs_by_name["headless"].default is True


@pytest.mark.skipif(
    not _playwright_chromium_ready(),
    reason="Playwright or Chromium browser binaries are not installed",
)
@pytest.mark.anyio
async def test_integration_goto_and_check_local_http_server(tmp_path):
    """Real Playwright Chromium integration test against a local http.server."""
    html_file = tmp_path / "index.html"
    html_file.write_text(
        "<!doctype html><html><head><title>Valiant Test Portal</title></head>"
        "<body><h1>Portal Ready</h1><a id='dl' href='/sample.txt' download>Download</a></body></html>",
        encoding="utf-8",
    )
    (tmp_path / "sample.txt").write_text("log line 1\nlog line 2\n", encoding="utf-8")

    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(tmp_path))

    class QuietHandler(http.server.SimpleHTTPRequestHandler):
        def log_message(self, format, *args):
            pass

    quiet_handler = functools.partial(QuietHandler, directory=str(tmp_path))

    with socketserver.TCPServer(("127.0.0.1", 0), quiet_handler) as httpd:
        port = httpd.server_address[1]
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        try:
            async with BrowserHelper.session(headless=True) as browser:
                browser_ctx = await BrowserHelper.new_context(browser, record_trace=True)
                try:
                    page = await browser_ctx.new_page()
                    check = await BrowserHelper.goto_and_check(
                        page,
                        f"http://127.0.0.1:{port}/index.html",
                        expect_selector="h1",
                    )
                    assert check["ok"] is True
                    assert check["status"] == 200
                    assert check["title"] == "Valiant Test Portal"

                    dl = await BrowserHelper.wait_and_download(
                        page,
                        trigger="#dl",
                        artifacts_dir=tmp_path / "out",
                    )
                    assert Path(dl["path"]).exists()
                    assert dl["filename"] == "sample.txt"
                    assert dl["size_bytes"] > 0
                finally:
                    await browser_ctx.close()
        finally:
            httpd.shutdown()


@pytest.mark.anyio
async def test_capture_failure_artifacts_unique_filenames(tmp_path):
    """Concurrent or rapid calls to capture_failure_artifacts must not overwrite each other."""

    class _FakePage:
        context = None

        async def screenshot(self, path: str, full_page: bool = True) -> None:
            Path(path).write_bytes(b"png")

    first = await BrowserHelper.capture_failure_artifacts(
        _FakePage(),
        artifacts_dir=tmp_path,
        label="goto_check_error",
    )
    second = await BrowserHelper.capture_failure_artifacts(
        _FakePage(),
        artifacts_dir=tmp_path,
        label="goto_check_error",
    )
    assert first["screenshot"] is not None
    assert second["screenshot"] is not None
    assert first["screenshot"] != second["screenshot"]
    assert Path(first["screenshot"]).exists()
    assert Path(second["screenshot"]).exists()


def test_resolve_launch_target_global_env_and_native_fallback(monkeypatch):
    """Verify VALIANT_BROWSER_EXECUTABLE (e.g. Island), VALIANT_BROWSER_CHANNEL, and native fallback."""
    monkeypatch.delenv("VALIANT_BROWSER_EXECUTABLE", raising=False)
    monkeypatch.delenv("VALIANT_BROWSER_CHANNEL", raising=False)

    # 1. Explicit executable_path or VALIANT_BROWSER_EXECUTABLE takes top priority
    monkeypatch.setenv("VALIANT_BROWSER_EXECUTABLE", "/Applications/Island.app/Contents/MacOS/Island")
    assert BrowserHelper.resolve_launch_target() == {
        "executable_path": "/Applications/Island.app/Contents/MacOS/Island"
    }
    assert BrowserHelper.resolve_launch_target(executable_path="/custom/browser") == {
        "executable_path": "/custom/browser"
    }

    # 2. VALIANT_BROWSER_CHANNEL sets channel globally, while 'chromium' forces bundled Chromium
    monkeypatch.delenv("VALIANT_BROWSER_EXECUTABLE")
    monkeypatch.setenv("VALIANT_BROWSER_CHANNEL", "msedge")
    assert BrowserHelper.resolve_launch_target() == {"channel": "msedge"}
    assert BrowserHelper.resolve_launch_target(channel="chrome") == {"channel": "chrome"}
    assert BrowserHelper.resolve_launch_target(channel="chromium") == {}

    monkeypatch.setenv("VALIANT_BROWSER_CHANNEL", "chromium")
    assert BrowserHelper.resolve_launch_target() == {}

    # 3. Auto-detection defaults to system Chrome/Edge when present, or {} when absent
    monkeypatch.delenv("VALIANT_BROWSER_CHANNEL")
    monkeypatch.setattr(BrowserHelper, "_detect_native_browser_channel", staticmethod(lambda: "chrome"))
    assert BrowserHelper.resolve_launch_target() == {"channel": "chrome"}

    monkeypatch.setattr(BrowserHelper, "_detect_native_browser_channel", staticmethod(lambda: None))
    assert BrowserHelper.resolve_launch_target() == {}
