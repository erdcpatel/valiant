"""
Deterministic (non-agentic) browser automation utilities powered by Playwright async API.

Designed for unattended portal logins, filter/export workflows, public site checks,
parallel multi-site audits, and Windows Integrated Auth (NTLM/Kerberos SSO).
"""
import os
import re
import shutil
import sys
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator, Dict, Optional, Union
from uuid import uuid4


ARTIFACT_BASE_DIR = ".valiant/artifacts"


class BrowserDependencyError(RuntimeError):
    """Raised when Playwright or its browser binaries are missing."""


def _sanitize_segment(value: str, fallback: str = "item") -> str:
    cleaned = re.sub(r"[^\w\-_.]", "_", (value or "").strip()).strip("._")
    return cleaned or fallback


class BrowserHelper:
    """Async helper methods for deterministic Playwright browser automation."""

    @staticmethod
    def _import_async_playwright() -> Any:
        try:
            from playwright.async_api import async_playwright  # type: ignore[import-not-found]
            return async_playwright
        except ImportError as exc:
            raise BrowserDependencyError(
                "Playwright is not installed. Run:\n"
                "  pip install playwright && playwright install chromium"
            ) from exc

    @staticmethod
    def is_playwright_available() -> bool:
        """Return True if the ``playwright`` package is importable."""
        try:
            import playwright.async_api  # noqa: F401
            return True
        except ImportError:
            return False

    @staticmethod
    def get_artifacts_dir(
        env: Optional[str] = None,
        run_id: Optional[str] = None,
        context: Optional[Any] = None,
    ) -> Path:
        """Resolve and create the run-scoped artifacts directory ``.valiant/artifacts/{env}/{run_id}/``."""
        configured_dir = os.environ.get("VALIANT_ARTIFACT_DIR", "").strip()
        if configured_dir:
            base = Path(configured_dir)
        elif os.environ.get("VALIANT_HOME", "").strip():
            from ..core.environments import get_valiant_home
            base = get_valiant_home() / "artifacts"
        else:
            base = Path(ARTIFACT_BASE_DIR)
        resolved_env = env
        resolved_run_id = run_id

        if context is not None:
            parent = getattr(context, "_parent", context)
            if not resolved_env:
                resolved_env = getattr(parent, "_environment", None)
            if not resolved_run_id:
                resolved_run_id = getattr(parent, "_run_id", None)

        env_seg = _sanitize_segment((resolved_env or "dev").lower(), fallback="dev")
        run_seg = _sanitize_segment(resolved_run_id or "run_default", fallback="run_default")
        target = base / env_seg / run_seg
        target.mkdir(parents=True, exist_ok=True)
        return target

    @staticmethod
    def _log_safe(context: Optional[Any], message: str, stream: str = "stdout") -> None:
        if context is not None and hasattr(context, "log"):
            context.log(message, stream=stream)

    @staticmethod
    def _detect_native_browser_channel() -> Optional[str]:
        """
        Detect a system-installed Chrome or Edge browser so enterprise environments
        that disallow Playwright's bundled Chromium work out-of-the-box.
        """
        if sys.platform == "darwin":
            if Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome").exists():
                return "chrome"
            if Path("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge").exists():
                return "msedge"
            return None

        if sys.platform == "win32":
            edge_candidates = [
                shutil.which("msedge"),
                os.path.expandvars(r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"),
                os.path.expandvars(r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"),
            ]
            if any(p and Path(p).exists() for p in edge_candidates):
                return "msedge"
            chrome_candidates = [
                shutil.which("chrome"),
                os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
                os.path.expandvars(r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"),
            ]
            if any(p and Path(p).exists() for p in chrome_candidates):
                return "chrome"
            return None

        # Linux / POSIX
        if shutil.which("google-chrome") or shutil.which("google-chrome-stable"):
            return "chrome"
        if shutil.which("microsoft-edge") or shutil.which("microsoft-edge-stable"):
            return "msedge"
        return None

    @classmethod
    def resolve_launch_target(
        cls,
        channel: Optional[str] = None,
        executable_path: Optional[Union[str, Path]] = None,
    ) -> Dict[str, Any]:
        """
        Resolve browser ``channel`` or ``executable_path`` using:
        1. Explicit ``executable_path`` or ``VALIANT_BROWSER_EXECUTABLE`` (e.g. Island Browser)
        2. Explicit ``channel`` or ``VALIANT_BROWSER_CHANNEL`` (``chrome``, ``msedge``, or ``chromium``)
        3. Auto-detected system Chrome / Edge, falling back to bundled Chromium if none found.
        """
        resolved_exe = (
            str(executable_path).strip()
            if executable_path
            else os.environ.get("VALIANT_BROWSER_EXECUTABLE", "").strip()
        )
        if resolved_exe:
            return {"executable_path": resolved_exe}

        raw_channel = (
            channel.strip()
            if channel
            else os.environ.get("VALIANT_BROWSER_CHANNEL", "").strip()
        )
        if raw_channel:
            if raw_channel.lower() == "chromium":
                return {}
            return {"channel": raw_channel}

        detected = cls._detect_native_browser_channel()
        if detected:
            return {"channel": detected}
        return {}

    @classmethod
    async def launch(
        cls,
        headless: bool = True,
        channel: Optional[str] = None,
        executable_path: Optional[Union[str, Path]] = None,
        **launch_kwargs: Any,
    ) -> Any:
        """
        Launch a Playwright Chromium-family browser instance.

        Defaults to an installed native browser (``chrome`` or ``msedge``) when present,
        or respects global ``VALIANT_BROWSER_CHANNEL`` / ``VALIANT_BROWSER_EXECUTABLE``
        (e.g., Island Enterprise Browser). Pass ``channel="msedge"`` or ``"chrome"``
        for Windows Integrated Auth (NTLM/Kerberos SSO), or ``channel="chromium"`` for
        Playwright's bundled Chromium.
        """
        async_playwright = cls._import_async_playwright()
        pw = await async_playwright().start()

        target_opts = cls.resolve_launch_target(
            channel=channel,
            executable_path=executable_path,
        )
        kwargs: Dict[str, Any] = {"headless": headless, **target_opts, **launch_kwargs}

        try:
            browser = await pw.chromium.launch(**kwargs)
        except BaseException as exc:
            await pw.stop()
            if isinstance(exc, Exception):
                err_lower = str(exc).lower()
                if any(
                    hint in err_lower
                    for hint in (
                        "executable doesn't exist",
                        "playwright install",
                        "browsertype.launch",
                        "cannot find",
                        "not found",
                    )
                ):
                    raise BrowserDependencyError(
                        "Browser binary could not launch. Either install system Chrome/Edge, "
                        "set VALIANT_BROWSER_EXECUTABLE (e.g. for Island Browser) / "
                        "VALIANT_BROWSER_CHANNEL=msedge, or run:\n"
                        "  pip install playwright && playwright install chromium\n"
                        f"Details: {exc}"
                    ) from exc
            raise

        setattr(browser, "_valiant_playwright", pw)
        return browser

    @classmethod
    async def close(cls, browser: Any) -> None:
        """Close a browser launched via ``BrowserHelper.launch`` and stop Playwright."""
        pw = getattr(browser, "_valiant_playwright", None)
        try:
            if browser is not None:
                await browser.close()
        finally:
            if pw is not None:
                await pw.stop()

    @classmethod
    @asynccontextmanager
    async def session(
        cls,
        headless: bool = True,
        channel: Optional[str] = None,
        **launch_kwargs: Any,
    ) -> AsyncIterator[Any]:
        """Async context manager that launches and cleanly tears down a Playwright browser."""
        browser = await cls.launch(headless=headless, channel=channel, **launch_kwargs)
        try:
            yield browser
        finally:
            await cls.close(browser)

    @classmethod
    async def new_context(
        cls,
        browser: Any,
        storage_state: Optional[Union[str, Path, Dict[str, Any]]] = None,
        accept_downloads: bool = True,
        record_trace: bool = False,
        **context_kwargs: Any,
    ) -> Any:
        """
        Create an isolated browser context per task (safe for parallel ``asyncio.gather``).

        If ``storage_state`` is a file path that exists on disk (or a dict), it is loaded
        into the context so previously authenticated sessions skip login.
        If ``record_trace=True``, Playwright tracing is started immediately for failure capture.
        """
        kwargs: Dict[str, Any] = {
            "accept_downloads": accept_downloads,
            **context_kwargs,
        }
        if storage_state is not None:
            if isinstance(storage_state, (str, Path)):
                state_path = Path(storage_state)
                if state_path.exists():
                    kwargs["storage_state"] = str(state_path)
            else:
                kwargs["storage_state"] = storage_state

        browser_context = await browser.new_context(**kwargs)

        if record_trace and hasattr(browser_context, "tracing"):
            await browser_context.tracing.start(
                screenshots=True,
                snapshots=True,
                sources=False,
            )
            setattr(browser_context, "_valiant_tracing_active", True)

        return browser_context

    @classmethod
    async def save_auth_state(
        cls,
        browser_context: Any,
        path: Union[str, Path],
    ) -> Path:
        """Persist browser cookies and localStorage to ``path`` with private file permissions."""
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        await browser_context.storage_state(path=str(target))
        if os.name != "nt" and target.exists():
            os.chmod(target, 0o600)
        return target

    @classmethod
    async def capture_failure_artifacts(
        cls,
        page: Any,
        artifacts_dir: Optional[Union[str, Path]] = None,
        label: str = "failure",
        env: Optional[str] = None,
        run_id: Optional[str] = None,
        context: Optional[Any] = None,
    ) -> Dict[str, Optional[str]]:
        """
        Capture a full-page failure screenshot and Playwright trace (if active) into the
        run artifacts directory. Never raises so the original exception can propagate.
        """
        dest_dir = (
            Path(artifacts_dir)
            if artifacts_dir is not None
            else cls.get_artifacts_dir(env=env, run_id=run_id, context=context)
        )
        dest_dir.mkdir(parents=True, exist_ok=True)

        stamp = f"{int(time.time() * 1000)}_{uuid4().hex[:6]}"
        safe_label = _sanitize_segment(label, fallback="failure")
        screenshot_path = dest_dir / f"{safe_label}_{stamp}.png"
        trace_path = dest_dir / f"{safe_label}_{stamp}_trace.zip"

        captured: Dict[str, Optional[str]] = {"screenshot": None, "trace": None}

        try:
            await page.screenshot(path=str(screenshot_path), full_page=True)
            captured["screenshot"] = screenshot_path.as_posix()
            cls._log_safe(
                context,
                f"[BROWSER] Captured failure screenshot: {screenshot_path.as_posix()}",
                stream="stderr",
            )
        except Exception as exc:
            cls._log_safe(
                context,
                f"[BROWSER] Could not capture failure screenshot: {exc}",
                stream="stderr",
            )

        browser_context = getattr(page, "context", None)
        if browser_context is not None and hasattr(browser_context, "tracing"):
            tracing_active = getattr(browser_context, "_valiant_tracing_active", False)
            if tracing_active:
                try:
                    await browser_context.tracing.stop(path=str(trace_path))
                    setattr(browser_context, "_valiant_tracing_active", False)
                    captured["trace"] = trace_path.as_posix()
                    cls._log_safe(
                        context,
                        f"[BROWSER] Captured failure trace: {trace_path.as_posix()}",
                        stream="stderr",
                    )
                except Exception as exc:
                    cls._log_safe(
                        context,
                        f"[BROWSER] Could not capture failure trace: {exc}",
                        stream="stderr",
                    )

        return captured

    @classmethod
    async def login_form(
        cls,
        page: Any,
        url: str,
        username: str,
        password: str,
        selectors: Dict[str, str],
        timeout: float = 30000.0,
        artifacts_dir: Optional[Union[str, Path]] = None,
        env: Optional[str] = None,
        run_id: Optional[str] = None,
        context: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """
        Perform deterministic form-based login and wait for post-login confirmation.

        ``selectors`` keys:
        - ``username`` (required): CSS/Playwright selector for username input
        - ``password`` (required): CSS/Playwright selector for password input
        - ``submit`` (required): CSS/Playwright selector for submit button
        - ``post_login_selector`` (optional): selector expected after successful login
        - ``post_login_url`` (optional): URL glob/regex expected after successful login
        """
        for required_key in ("username", "password", "submit"):
            if not selectors.get(required_key):
                raise ValueError(f"selectors dict missing required key '{required_key}'")

        cls._log_safe(context, f"[BROWSER] Navigating to login form: {url}")
        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=timeout)
            await page.fill(selectors["username"], username, timeout=timeout)
            await page.fill(selectors["password"], password, timeout=timeout)
            await page.click(selectors["submit"], timeout=timeout)

            post_url = selectors.get("post_login_url")
            post_selector = selectors.get("post_login_selector")

            if post_url:
                await page.wait_for_url(post_url, timeout=timeout)
            if post_selector:
                await page.wait_for_selector(post_selector, timeout=timeout)
            if not post_url and not post_selector:
                await page.wait_for_load_state("networkidle", timeout=timeout)

            title = await page.title()
            cls._log_safe(context, f"[BROWSER] Form login succeeded (url: {page.url})")
            return {
                "url": page.url,
                "title": title,
                "authenticated": True,
            }
        except Exception as exc:
            await cls.capture_failure_artifacts(
                page,
                artifacts_dir=artifacts_dir,
                label="login_form_error",
                env=env,
                run_id=run_id,
                context=context,
            )
            if password and password in str(exc):
                sanitized = str(exc).replace(password, "********")
                raise type(exc)(sanitized) from None
            raise

    @classmethod
    async def wait_and_download(
        cls,
        page: Any,
        trigger: Any,
        save_as: Optional[Union[str, Path]] = None,
        artifacts_dir: Optional[Union[str, Path]] = None,
        env: Optional[str] = None,
        run_id: Optional[str] = None,
        timeout: float = 60000.0,
        context: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """
        Click ``trigger`` (CSS/Playwright selector string or Playwright ``Locator``)
        inside ``page.expect_download()`` and save the file to ``save_as``
        or the run artifacts directory (``.valiant/artifacts/{env}/{run_id}/``).
        """
        cls._log_safe(context, f"[BROWSER] Triggering download via '{trigger}'")
        try:
            async with page.expect_download(timeout=timeout) as download_info:
                if isinstance(trigger, str):
                    await page.click(trigger, timeout=timeout)
                else:
                    await trigger.first.click(timeout=timeout)

            download = await download_info.value
            suggested = getattr(download, "suggested_filename", None) or "download.bin"

            if save_as is not None:
                candidate = Path(save_as)
                if str(save_as).endswith(("/", "\\")) or (candidate.exists() and candidate.is_dir()):
                    candidate.mkdir(parents=True, exist_ok=True)
                    target_path = candidate / suggested
                else:
                    candidate.parent.mkdir(parents=True, exist_ok=True)
                    target_path = candidate
            else:
                dest_dir = (
                    Path(artifacts_dir)
                    if artifacts_dir is not None
                    else cls.get_artifacts_dir(env=env, run_id=run_id, context=context)
                )
                dest_dir.mkdir(parents=True, exist_ok=True)
                target_path = dest_dir / suggested

            await download.save_as(str(target_path))
            size_bytes = target_path.stat().st_size if target_path.exists() else 0
            cls._log_safe(
                context,
                f"[BROWSER] Saved download '{target_path.name}' ({size_bytes} bytes) -> {target_path.as_posix()}",
            )
            return {
                "path": target_path.as_posix(),
                "filename": target_path.name,
                "suggested_filename": suggested,
                "size_bytes": size_bytes,
            }
        except Exception:
            await cls.capture_failure_artifacts(
                page,
                artifacts_dir=artifacts_dir,
                label="download_error",
                env=env,
                run_id=run_id,
                context=context,
            )
            raise

    @classmethod
    async def goto_and_check(
        cls,
        page: Any,
        url: str,
        expect_selector: Optional[str] = None,
        timeout: float = 30000.0,
        artifacts_dir: Optional[Union[str, Path]] = None,
        env: Optional[str] = None,
        run_id: Optional[str] = None,
        context: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """
        Navigate to ``url``, optionally verify ``expect_selector`` is present,
        and return page title, HTTP status, and final URL.
        """
        cls._log_safe(context, f"[BROWSER] Checking site: {url}")
        try:
            response = await page.goto(url, wait_until="domcontentloaded", timeout=timeout)
            status = getattr(response, "status", None) if response is not None else None
            if expect_selector:
                await page.wait_for_selector(expect_selector, timeout=timeout)
            title = await page.title()
            ok = status is None or (200 <= int(status) < 400)
            cls._log_safe(
                context,
                f"[BROWSER] Checked {url} -> status={status}, title='{title}'",
            )
            return {
                "url": page.url,
                "requested_url": url,
                "status": status,
                "title": title,
                "ok": ok,
            }
        except Exception:
            await cls.capture_failure_artifacts(
                page,
                artifacts_dir=artifacts_dir,
                label="goto_check_error",
                env=env,
                run_id=run_id,
                context=context,
            )
            raise
