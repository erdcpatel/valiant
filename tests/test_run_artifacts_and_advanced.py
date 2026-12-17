"""
Tests for Run Artifacts listing, individual file preview/download, ZIP bundle streaming,
path-traversal protection, and InputField(advanced=True) schema serialization.
"""
import io
import zipfile

from fastapi.testclient import TestClient

from backend.valiant import InputField, InputType
from backend.valiant.api.app import app
from backend.valiant.core.registry import registry


def test_run_artifacts_list_file_zip_and_traversal_guard(tmp_path, monkeypatch):
    artifacts_root = tmp_path / "artifacts"
    monkeypatch.setenv("VALIANT_ARTIFACT_DIR", str(artifacts_root))

    run_dir = artifacts_root / "dev" / "run_art_001"
    run_dir.mkdir(parents=True)
    (run_dir / "export_1_tokyo.csv").write_text("Name,Office\nAiri,Tokyo\n", encoding="utf-8")
    (run_dir / "failure.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    (artifacts_root / "dev" / "secret_outside.txt").write_text("do-not-leak", encoding="utf-8")

    with TestClient(app) as client:
        # 1. Empty run returns empty list
        empty_res = client.get("/api/runs/run_nonexistent/artifacts?env=dev")
        assert empty_res.status_code == 200
        assert empty_res.json()["count"] == 0
        assert empty_res.json()["data"] == []

        # 2. List artifacts
        list_res = client.get("/api/runs/run_art_001/artifacts?env=dev")
        assert list_res.status_code == 200
        payload = list_res.json()
        assert payload["count"] == 2
        by_name = {item["name"]: item for item in payload["data"]}
        assert by_name["export_1_tokyo.csv"]["preview_kind"] == "text"
        assert by_name["export_1_tokyo.csv"]["is_previewable"] is True
        assert by_name["failure.png"]["preview_kind"] == "image"

        # 3. Individual file preview & download
        inline_res = client.get(
            "/api/runs/run_art_001/artifacts/file",
            params={"path": "export_1_tokyo.csv", "env": "dev"},
        )
        assert inline_res.status_code == 200
        assert "Airi,Tokyo" in inline_res.text

        dl_res = client.get(
            "/api/runs/run_art_001/artifacts/file",
            params={"path": "export_1_tokyo.csv", "download": "true", "env": "dev"},
        )
        assert dl_res.status_code == 200
        assert "attachment" in dl_res.headers.get("content-disposition", "").lower()

        # 4. Path-traversal blocked
        bad_res = client.get(
            "/api/runs/run_art_001/artifacts/file",
            params={"path": "../secret_outside.txt", "env": "dev"},
        )
        assert bad_res.status_code == 404

        # 5. ZIP bundle download
        zip_res = client.get("/api/runs/run_art_001/artifacts/zip?env=dev")
        assert zip_res.status_code == 200
        assert zip_res.headers.get("content-type") == "application/zip"
        with zipfile.ZipFile(io.BytesIO(zip_res.content), "r") as zf:
            names = set(zf.namelist())
            assert names == {"export_1_tokyo.csv", "failure.png"}
            assert b"Airi,Tokyo" in zf.read("export_1_tokyo.csv")


def test_input_field_advanced_flag_serialized():
    field = InputField(name="timeout_sec", type=InputType.NUMBER, default=30, advanced=True)
    assert field.model_dump()["advanced"] is True

    registry.discover()
    wfs = registry.list_workflows(include_defaults=True)
    portal_inputs = {f["name"]: f for f in wfs["portal_log_download"]["inputs"]}
    assert portal_inputs["portal_url"]["advanced"] is True
    assert portal_inputs["export_selector"]["advanced"] is True
    assert portal_inputs["headless"]["advanced"] is True
    assert portal_inputs["auth_mode"]["advanced"] is False
