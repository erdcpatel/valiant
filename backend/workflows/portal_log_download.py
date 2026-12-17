"""
Portal Log Download & Browser Automation Sample Workflow
========================================================
Demonstrates deterministic (non-agentic) Playwright browser automation across all
four Valiant authentication modes, persisted session reuse, file downloads into
run artifacts, and parallel multi-site auditing.

Free Public Verification Target
-------------------------------
This workflow works out-of-the-box against ``https://the-internet.herokuapp.com``:

1. Public check + download (no login):
   ``valiant run portal_log_download --env dev``

2. Form-based login (manual credentials):
   ``valiant run portal_log_download --env dev --set auth_mode=form --set username=tomsmith --set password=SuperSecretPassword!``

3. Fully unattended Windows Credential Manager / OS keyring mode (zero password inputs):
   Seed the credential once:
   - Windows: ``cmdkey /generic:the-internet /user:tomsmith /pass:SuperSecretPassword!``
   - Cross-platform: ``valiant credentials set the-internet --username tomsmith`` (or via the **Credentials** modal in the Web UI)

   Then run unattended:
   ``valiant run portal_log_download --env dev --set auth_mode=credential_manager --set credential_target=the-internet``

4. Windows Integrated Auth (NTLM/Kerberos SSO):
   ``valiant run portal_log_download --env dev --set auth_mode=sso --set portal_url=https://intranet.corp.local/reports``

One-Time Setup
--------------
``pip install playwright keyring && playwright install chromium``
"""
import asyncio
import re
from pathlib import Path
from typing import Any, Dict, Literal, Optional
from urllib.parse import urlparse

from backend.valiant import (
    BrowserHelper,
    CredentialHelper,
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


def _portal_slug(url: str) -> str:
    parsed = urlparse(url)
    raw = parsed.netloc or parsed.path or "portal"
    cleaned = re.sub(r"[^\w\-.]", "_", raw).strip("._")
    return cleaned or "portal"


def _looks_like_login_redirect(current_url: str) -> bool:
    lowered = (current_url or "").lower()
    return any(token in lowered for token in ("/login", "/signin", "/sign-in", "/sso", "/auth"))


@workflow(
    name="portal_log_download",
    description=(
        "Deterministic Playwright portal automation covering public health checks, "
        "form/Credential Manager/SSO login with session reuse, filtered file download "
        "to run artifacts, and parallel multi-site auditing."
    ),
    tags=["browser", "playwright", "portal", "automation", "credentials"],
)
class PortalLogDownloadWorkflow(Workflow):
    name = "Portal Log Download & Site Audit"
    description = (
        "Log into web portals with no API (public, form, Windows Credential Manager, or SSO), "
        "apply filters, download files into .valiant/artifacts/{env}/{run_id}/, and audit sites in parallel."
    )
    version = "1.0.0"
    tags = ["browser", "playwright", "portal", "automation", "credentials"]
    is_default = True

    portal_url: str = InputField(
        name="portal_url",
        type=InputType.TEXT,
        required=False,
        default="https://the-internet.herokuapp.com/login",
        label="Portal URL",
        help_text="Target portal login or landing URL.",
        advanced=True,
    )
    auth_mode: Literal["none", "form", "credential_manager", "sso"] = "none"
    credential_target: str = InputField(
        name="credential_target",
        type=InputType.TEXT,
        required=False,
        default="the-internet",
        label="Credential Target",
        help_text=(
            "OS Credential Store / Windows Credential Manager target name "
            "(e.g. 'portal.example.com' or 'the-internet'). Used when auth_mode='credential_manager'."
        ),
    )
    username: Optional[str] = ""
    password: Optional[str] = ""
    filter_query: Optional[str] = ""
    export_selector: str = InputField(
        name="export_selector",
        type=InputType.TEXT,
        required=False,
        default="a[href^='download/']",
        label="Export Selector",
        help_text="CSS selector for the download trigger button or link.",
        advanced=True,
    )
    headless: bool = InputField(
        name="headless",
        type=InputType.CHECKBOX,
        required=False,
        default=True,
        label="Headless",
        help_text="Run browser without a visible window.",
        advanced=True,
    )

    def setup(self, context: WorkflowContext) -> None:
        auth_mode = str(context.get("auth_mode") or "none").strip().lower()
        context["requires_portal_login"] = auth_mode != "none"

    @step("Check Public Site", order=1, timeout=60.0, tags=["browser", "health"])
    async def check_public_site(self, context: WorkflowContext) -> StepResult:
        """Verify Playwright Chromium is functional against a public URL."""
        public_url = str(context.get("public_check_url") or "https://example.com")
        headless = _parse_bool(context.get("headless", True), default=True)

        async with BrowserHelper.session(headless=headless) as browser:
            browser_ctx = await BrowserHelper.new_context(browser, record_trace=True)
            try:
                page = await browser_ctx.new_page()
                check = await BrowserHelper.goto_and_check(
                    page,
                    public_url,
                    expect_selector=context.get("public_expect_selector") or "body",
                    context=context,
                )
            finally:
                await browser_ctx.close()

        context["public_site_check"] = check
        if not check.get("ok"):
            return self.failure(
                f"Public site returned HTTP {check['status']} for {public_url}",
                data=check,
            )

        res = self.success(
            f"Public site reachable: {check['title']} (HTTP {check['status']})",
            data=check,
        )
        res.add_metric("status_code", check["status"])
        res.add_metric("title", check["title"])
        return res

    @step(
        "Login to Portal",
        order=2,
        timeout=90.0,
        condition="requires_portal_login",
        tags=["browser", "auth"],
    )
    async def login_to_portal(self, context: WorkflowContext) -> StepResult:
        """
        Authenticate against the target portal using the selected auth_mode:
        - credential_manager: retrieve (username, password) from OS keyring / Windows Credential Manager
        - form: use manual username/password inputs
        - sso: launch Edge/Chrome channel for Windows Integrated Auth (NTLM/Kerberos)

        Reuses persisted storage_state at ``.valiant/auth/{portal}.json`` when still valid
        and automatically re-authenticates if a session-expiry redirect is detected.
        """
        portal_url = str(context.get("portal_url") or "https://the-internet.herokuapp.com/login")
        auth_mode = str(context.get("auth_mode") or "none").strip().lower()
        headless = _parse_bool(context.get("headless", True), default=True)

        slug = _portal_slug(portal_url)
        auth_state_path = Path(".valiant/auth") / f"{slug}.json"
        channel: Optional[str] = None
        if auth_mode == "sso":
            channel = str(context.get("sso_channel") or "msedge")

        # Determine protected check URL for session reuse validation
        parsed = urlparse(portal_url)
        if portal_url.rstrip("/").endswith("/login") and "the-internet.herokuapp.com" in parsed.netloc:
            session_check_url = portal_url.rstrip("/")[:-6] + "/secure"
        else:
            session_check_url = portal_url

        selectors: Dict[str, str] = {
            "username": str(context.get("username_selector") or "#username"),
            "password": str(context.get("password_selector") or "#password"),
            "submit": str(context.get("submit_selector") or "button[type='submit']"),
            "post_login_selector": str(context.get("post_login_selector") or ".flash.success, a[href='/logout']"),
        }

        async with BrowserHelper.session(headless=headless, channel=channel) as browser:
            # 1. Attempt to reuse an existing storage_state session if present
            if auth_state_path.exists():
                context.log(f"[AUTH] Checking existing storage_state: {auth_state_path.as_posix()}")
                reuse_ctx = await BrowserHelper.new_context(
                    browser,
                    storage_state=auth_state_path,
                    record_trace=True,
                )
                try:
                    page = await reuse_ctx.new_page()
                    resp = await page.goto(session_check_url, wait_until="domcontentloaded", timeout=30000)
                    status = getattr(resp, "status", None) if resp is not None else None
                    http_ok = status is None or (200 <= int(status) < 400)
                    if http_ok and not _looks_like_login_redirect(page.url):
                        context["auth_state_path"] = auth_state_path.as_posix()
                        context["auth_session_reused"] = True
                        context.log(f"[AUTH] Reused active session for '{slug}' (url: {page.url})")
                        res = self.success(
                            f"Reused persisted session for {slug}",
                            data={"portal": slug, "auth_mode": auth_mode, "session_reused": True},
                        )
                        res.add_metric("session_reused", True)
                        return res
                    context.log(
                        f"[AUTH] Persisted session invalid/expired (status={status}, url={page.url}); re-authenticating."
                    )
                finally:
                    await reuse_ctx.close()

            # 2. Fresh login according to auth_mode (disable tracing during password entry so traces never capture secrets)
            browser_ctx = await BrowserHelper.new_context(browser, record_trace=False)
            try:
                page = await browser_ctx.new_page()
                if auth_mode == "credential_manager":
                    target = str(context.get("credential_target") or "").strip()
                    if not target:
                        return self.failure(
                            "credential_target input is required when auth_mode='credential_manager'."
                        )
                    optional_user = str(context.get("username") or "").strip() or None
                    resolved_user, resolved_pass = await asyncio.to_thread(
                        CredentialHelper.get_credential,
                        target,
                        optional_user,
                        context,
                        "portal_password",
                    )
                    login_info = await BrowserHelper.login_form(
                        page,
                        url=portal_url,
                        username=resolved_user,
                        password=resolved_pass,
                        selectors=selectors,
                        context=context,
                    )
                elif auth_mode == "form":
                    manual_user = str(context.get("username") or "").strip()
                    manual_pass = str(context.get("password") or "")
                    if not manual_user or not manual_pass:
                        return self.failure(
                            "username and password inputs are required when auth_mode='form'."
                        )
                    context.mark_sensitive("password")
                    login_info = await BrowserHelper.login_form(
                        page,
                        url=portal_url,
                        username=manual_user,
                        password=manual_pass,
                        selectors=selectors,
                        context=context,
                    )
                elif auth_mode == "sso":
                    check = await BrowserHelper.goto_and_check(
                        page,
                        portal_url,
                        context=context,
                    )
                    if not check.get("ok"):
                        return self.failure(
                            f"SSO portal authentication failed with HTTP {check['status']} at {check['url']}",
                            data=check,
                        )
                    login_info = {
                        "url": check["url"],
                        "title": check["title"],
                        "authenticated": True,
                        "channel": channel,
                    }
                else:
                    return self.failure(f"Unsupported auth_mode: '{auth_mode}'")

                saved_path = await BrowserHelper.save_auth_state(browser_ctx, auth_state_path)
            finally:
                await browser_ctx.close()

        context["auth_state_path"] = saved_path.as_posix()
        context["auth_session_reused"] = False

        res = self.success(
            f"Authenticated to {slug} via '{auth_mode}' and saved session state",
            data={
                "portal": slug,
                "auth_mode": auth_mode,
                "session_reused": False,
                "auth_state_path": saved_path.as_posix(),
                "final_url": login_info.get("url"),
            },
        )
        res.add_metric("auth_mode", auth_mode)
        res.add_metric("session_reused", False)
        return res

    @step("Apply Filter & Export", order=3, timeout=90.0, tags=["browser", "download", "artifacts"])
    async def apply_filter_and_export(self, context: WorkflowContext) -> StepResult:
        """
        Navigate to the portal export page (reusing saved storage_state if available),
        optionally apply a filter query, trigger download via ``wait_and_download``,
        and persist the file under ``.valiant/artifacts/{env}/{run_id}/``.
        """
        portal_url = str(context.get("portal_url") or "https://the-internet.herokuapp.com/login")
        auth_mode = str(context.get("auth_mode") or "none").strip().lower()
        filter_query = str(context.get("filter_query") or "").strip()
        export_selector = str(context.get("export_selector") or "a[href^='download/']").strip()
        headless = _parse_bool(context.get("headless", True), default=True)
        auth_state_path = context.get("auth_state_path")
        channel: Optional[str] = (
            str(context.get("sso_channel") or "msedge") if auth_mode == "sso" else None
        )

        # Derive download page URL when using the public demo login URL
        download_url = str(context.get("download_url") or "").strip()
        if not download_url:
            if portal_url.rstrip("/").endswith("/login"):
                download_url = portal_url.rstrip("/")[:-6] + "/download"
            else:
                download_url = portal_url

        async with BrowserHelper.session(headless=headless, channel=channel) as browser:
            browser_ctx = await BrowserHelper.new_context(
                browser,
                storage_state=auth_state_path,
                record_trace=True,
            )
            try:
                page = await browser_ctx.new_page()
                page_check = await BrowserHelper.goto_and_check(page, download_url, context=context)
                if not page_check.get("ok"):
                    return self.failure(
                        f"Export page returned HTTP {page_check['status']} at {page_check['url']}",
                        data=page_check,
                    )

                filter_selector = str(context.get("filter_selector") or "").strip()
                download_trigger: Any = export_selector
                if filter_query and filter_selector:
                    context.log(f"[FILTER] Applying filter query via '{filter_selector}'")
                    await page.fill(filter_selector, filter_query)
                elif filter_query:
                    # Narrow export trigger via Playwright Locator so comma-separated selectors and special characters work safely
                    context.log(f"[FILTER] Matching export trigger containing '{filter_query}'")
                    download_trigger = page.locator(export_selector).filter(has_text=filter_query)

                download_meta = await BrowserHelper.wait_and_download(
                    page,
                    trigger=download_trigger,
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
        return res

    @step("Parallel Site Audit", order=4, timeout=90.0, tags=["browser", "parallel"])
    async def parallel_site_audit(self, context: WorkflowContext) -> StepResult:
        """
        Audit two independent sites concurrently using two isolated Playwright
        browser contexts via ``asyncio.gather``.
        """
        headless = _parse_bool(context.get("headless", True), default=True)
        site_a = str(context.get("audit_url_a") or "https://example.com")
        site_b = str(context.get("audit_url_b") or "https://www.iana.org/domains/reserved")

        async def _audit_single(browser: Any, target_url: str) -> Dict[str, Any]:
            browser_ctx = await BrowserHelper.new_context(browser, record_trace=True)
            try:
                page = await browser_ctx.new_page()
                return await BrowserHelper.goto_and_check(page, target_url, context=context)
            finally:
                await browser_ctx.close()

        async with BrowserHelper.session(headless=headless) as browser:
            results = await asyncio.gather(
                _audit_single(browser, site_a),
                _audit_single(browser, site_b),
            )

        all_ok = all(r.get("ok") for r in results)
        context["parallel_audit_results"] = results

        if not all_ok:
            return self.failure(
                "One or more audited sites failed health check",
                data={"results": results},
            )

        res = self.success(
            f"Parallel audit succeeded for {len(results)} sites",
            data={"results": results},
        )
        res.add_metric("sites_checked", len(results))
        res.add_metric("all_healthy", all_ok)
        return res
