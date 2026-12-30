"""
FastAPI application entry point.
"""
import hmac
import mimetypes
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import List, Optional

mimetypes.add_type("application/manifest+json", ".webmanifest")

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from .routers.auth import router as auth_router
from .routers.workflows import router as workflows_router
from .routers.runs import router as runs_router
from .routers.ws import router as ws_router
from .routers.environments import router as environments_router
from .routers.schedules import router as schedules_router
from .routers.webhooks import router as webhooks_router
from .routers.credentials import router as credentials_router
from .routers.config import router as config_router
from ..core.registry import registry
from ..scheduling.scheduler import scheduler
from ..persistence.database import init_db
from .. import __version__


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifecycle manager: initialize DB, discover workflows, launch and shutdown scheduler."""
    init_db()
    registry.discover()
    scheduler.start()
    yield
    await scheduler.stop()


def _is_truthy(val: Optional[str]) -> bool:
    return (val or "").strip().lower() in ("1", "true", "yes", "on")


def _register_api_routers(target_app: FastAPI, api_prefix: str = "/api") -> None:
    """Attach all Valiant REST and WebSocket routers under ``api_prefix``."""
    target_app.include_router(auth_router, prefix=api_prefix)
    target_app.include_router(environments_router, prefix=api_prefix)
    target_app.include_router(workflows_router, prefix=api_prefix)
    target_app.include_router(runs_router, prefix=api_prefix)
    target_app.include_router(schedules_router, prefix=api_prefix)
    target_app.include_router(webhooks_router, prefix=api_prefix)
    target_app.include_router(credentials_router, prefix=api_prefix)
    target_app.include_router(config_router, prefix=api_prefix)
    target_app.include_router(ws_router, prefix=api_prefix)

    @target_app.get(f"{api_prefix}/health")
    def health_check():
        return {
            "status": "healthy",
            "service": "valiantflow-api",
            "version": __version__,
        }


def _attach_api_key_middleware(target_app: FastAPI, api_prefix: str = "/api") -> None:
    """Enforce ``VALIANT_API_KEY`` on ``api_prefix`` routes when configured."""

    @target_app.middleware("http")
    async def api_key_guard(request: Request, call_next):
        configured_key = os.getenv("VALIANT_API_KEY", "").strip()
        path = request.url.path
        if (
            configured_key
            and path.startswith(api_prefix)
            and path != f"{api_prefix}/health"
            and not path.startswith(f"{api_prefix}/webhooks/")
        ):
            provided = request.headers.get("X-Valiant-API-Key", "").strip()
            if not provided:
                auth_header = request.headers.get("Authorization", "").strip()
                if auth_header.lower().startswith("bearer "):
                    provided = auth_header[7:].strip()
            if not provided or not hmac.compare_digest(provided, configured_key):
                return JSONResponse(
                    {"detail": "Invalid or missing API key"},
                    status_code=401,
                )
        return await call_next(request)


PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
FRONTEND_DIST = PROJECT_ROOT / "frontend" / "dist"
BUNDLED_WEB = Path(__file__).resolve().parent.parent / "web"


def create_valiant_app(
    api_only: Optional[bool] = None,
    cors_origins: Optional[List[str]] = None,
) -> FastAPI:
    """Build a standalone ValiantFlow FastAPI application (full UI or headless ``api_only``)."""
    resolved_api_only = (
        api_only if api_only is not None else _is_truthy(os.getenv("VALIANT_API_ONLY"))
    )

    valiant_app = FastAPI(
        title="ValiantFlow Workflow Platform",
        description="Developer-first Workflow Automation & Orchestration Platform",
        version=__version__,
        lifespan=lifespan,
    )

    if cors_origins is not None:
        allowed_origins = cors_origins
    else:
        _cors_env = os.getenv(
            "VALIANT_CORS_ORIGINS",
            "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8000,http://127.0.0.1:8000",
        )
        allowed_origins = [o.strip() for o in _cors_env.split(",") if o.strip()]

    valiant_app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    _attach_api_key_middleware(valiant_app, api_prefix="/api")
    _register_api_routers(valiant_app, api_prefix="/api")

    static_dir = None
    if not resolved_api_only:
        if FRONTEND_DIST.exists() and (FRONTEND_DIST / "index.html").exists():
            static_dir = FRONTEND_DIST
        elif BUNDLED_WEB.exists() and (BUNDLED_WEB / "index.html").exists():
            static_dir = BUNDLED_WEB

    if static_dir:
        valiant_app.mount("/assets", StaticFiles(directory=str(static_dir / "assets")), name="assets")

        @valiant_app.get("/{full_path:path}")
        async def serve_spa(full_path: str, request: Request):
            # Don't hijack /api, /docs, /openapi.json, or /redoc
            if (
                full_path == "api"
                or full_path.startswith("api/")
                or full_path == "docs"
                or full_path.startswith("docs/")
                or full_path == "openapi.json"
                or full_path.startswith("redoc")
            ):
                return JSONResponse({"error": "Not found"}, status_code=404)

            static_root = static_dir.resolve()
            target_file = (static_dir / full_path).resolve()
            if target_file.is_relative_to(static_root) and target_file.exists() and target_file.is_file():
                headers = {}
                if target_file.name in ("sw.js", "manifest.webmanifest"):
                    headers["Cache-Control"] = "no-cache"
                media_type = (
                    "application/manifest+json"
                    if target_file.suffix == ".webmanifest"
                    else None
                )
                return FileResponse(target_file, media_type=media_type, headers=headers or None)
            return FileResponse(static_dir / "index.html")
    else:
        @valiant_app.get("/")
        def index():
            return {
                "message": (
                    "ValiantFlow Workflow Platform API is running (API-only mode)."
                    if resolved_api_only
                    else "ValiantFlow Workflow Platform API is running."
                ),
                "api_only": resolved_api_only,
                "docs_url": "/docs",
            }

    return valiant_app


def mount_valiant(host_app: FastAPI, prefix: str = "/valiant") -> FastAPI:
    """
    Embed ValiantFlow headless API routers and lifecycle into an existing FastAPI app.

    Example::

        from fastapi import FastAPI
        from valiantflow.api.app import mount_valiant

        my_app = FastAPI()
        mount_valiant(my_app, prefix="/valiant")
    """
    normalized_prefix = "/" + prefix.strip("/") if prefix.strip("/") else ""
    api_prefix = f"{normalized_prefix}/api"

    _attach_api_key_middleware(host_app, api_prefix=api_prefix)
    _register_api_routers(host_app, api_prefix=api_prefix)

    existing_lifespan = host_app.router.lifespan_context

    @asynccontextmanager
    async def combined_lifespan(app_instance: FastAPI):
        init_db()
        registry.discover()
        scheduler.start()
        try:
            if existing_lifespan is not None:
                async with existing_lifespan(app_instance) as state:
                    yield state
            else:
                yield
        finally:
            await scheduler.stop()

    host_app.router.lifespan_context = combined_lifespan
    return host_app


app = create_valiant_app()
