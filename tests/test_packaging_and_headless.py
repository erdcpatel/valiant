"""
Tests for packaging dependency parity (requirements.txt <-> pyproject.toml)
and headless / multi-app embedding (api_only, mount_valiant, VALIANT_API_KEY).
"""
import re
import tomllib
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

import valiantflow as valiant_pkg
from valiantflow.api.app import create_valiant_app, mount_valiant


ROOT = Path(__file__).resolve().parent.parent


def _extract_pkg_name(req_line: str) -> str:
    cleaned = req_line.split("#", 1)[0].strip()
    if not cleaned or cleaned.startswith("-"):
        return ""
    # Strip extras and version specifiers: e.g. uvicorn[standard]>=0.28.0 -> uvicorn
    name = re.split(r"[\[\s<>=!~;]", cleaned, maxsplit=1)[0]
    return name.strip().lower().replace("_", "-")


def test_pyproject_includes_all_requirements_and_matching_version():
    """Every dependency in requirements.txt must exist in pyproject.toml [project].dependencies."""
    pyproject_data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    project = pyproject_data["project"]

    assert project["version"] == valiant_pkg.__version__

    pyproject_deps = {
        _extract_pkg_name(dep)
        for dep in project.get("dependencies", [])
        if _extract_pkg_name(dep)
    }

    req_lines = (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()
    req_deps = {
        _extract_pkg_name(line)
        for line in req_lines
        if _extract_pkg_name(line)
    }

    missing = req_deps - pyproject_deps
    assert not missing, (
        f"Dependencies in requirements.txt missing from pyproject.toml [project].dependencies: {sorted(missing)}"
    )
    assert "playwright" in pyproject_deps
    assert "keyring" in pyproject_deps


def test_api_only_mode_skips_static_ui():
    """create_valiant_app(api_only=True) must serve JSON at '/' instead of the React SPA."""
    api_app = create_valiant_app(api_only=True)
    with TestClient(api_app) as client:
        root_res = client.get("/")
        assert root_res.status_code == 200
        payload = root_res.json()
        assert payload["api_only"] is True
        assert payload["docs_url"] == "/docs"

        health_res = client.get("/api/health")
        assert health_res.status_code == 200
        assert health_res.json()["status"] == "healthy"


def test_mount_valiant_into_existing_fastapi_app():
    """mount_valiant(host_app, prefix='/valiant') must wire routers and lifespan cleanly."""
    host_app = FastAPI(title="Host App")

    @host_app.get("/custom")
    def custom_endpoint():
        return {"host": "ok"}

    mount_valiant(host_app, prefix="/valiant")

    with TestClient(host_app) as client:
        assert client.get("/custom").json() == {"host": "ok"}
        health = client.get("/valiant/api/health")
        assert health.status_code == 200
        assert health.json()["status"] == "healthy"

        wfs = client.get("/valiant/api/workflows")
        assert wfs.status_code == 200
        assert len(wfs.json().get("data", {})) > 0


def test_valiant_api_key_enforcement(monkeypatch):
    """When VALIANT_API_KEY is set, /api/* routes (except /api/health) require the key."""
    monkeypatch.setenv("VALIANT_API_KEY", "test-secret-token-123")
    api_app = create_valiant_app(api_only=True)

    with TestClient(api_app) as client:
        # Health check remains public
        assert client.get("/api/health").status_code == 200

        # Missing or wrong key -> 401
        assert client.get("/api/workflows").status_code == 401
        assert (
            client.get("/api/workflows", headers={"X-Valiant-API-Key": "wrong"}).status_code
            == 401
        )

        # Valid X-Valiant-API-Key -> 200
        ok_header = client.get(
            "/api/workflows",
            headers={"X-Valiant-API-Key": "test-secret-token-123"},
        )
        assert ok_header.status_code == 200

        # Valid Authorization: Bearer -> 200
        ok_bearer = client.get(
            "/api/workflows",
            headers={"Authorization": "Bearer test-secret-token-123"},
        )
        assert ok_bearer.status_code == 200


def test_lazy_init_exports_do_not_eagerly_import_tools():
    """Verify PEP 562 lazy __getattr__ resolves helpers without eager import on package load."""
    import subprocess
    import sys

    code = (
        "import sys, valiantflow; "
        "assert 'valiantflow.tools.browser' not in sys.modules; "
        "assert 'valiantflow.tools.credentials' not in sys.modules; "
        "bh = valiantflow.BrowserHelper; "
        "assert bh.__name__ == 'BrowserHelper'; "
        "assert 'valiantflow.tools.browser' in sys.modules"
    )
    res = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, res.stderr


def test_ci_workflow_matches_src_layout_package():
    """Ensure CI smoke tests import valiantflow and do not reference removed legacy paths."""
    ci_file = ROOT / ".github" / "workflows" / "ci.yml"
    ci_text = ci_file.read_text(encoding="utf-8")

    assert "import valiantflow" in ci_text
    assert not re.search(r"\bimport\s+valiant\b", ci_text), (
        "ci.yml still references removed 'import valiant' instead of 'import valiantflow'"
    )
    assert "backend/valiant" not in ci_text, (
        "ci.yml still references removed 'backend/valiant' path instead of 'src/valiantflow'"
    )
