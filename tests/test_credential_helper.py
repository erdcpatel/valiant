"""
Unit tests for CredentialHelper (src/valiantflow/tools/credentials.py)
and the credential_setup utility workflow.
"""
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from valiantflow.core.context import WorkflowContext
from valiantflow.core.logging import RunLogManager
from valiantflow.core.models import InputType
from valiantflow.core.registry import WorkflowRegistry
from valiantflow.core.runner import WorkflowRunner
from valiantflow.tools.credentials import (
    CredentialHelper,
    CredentialNotFoundError,
    CredentialStoreUnavailableError,
)


def test_get_credential_success_and_secret_masking(tmp_path, monkeypatch):
    monkeypatch.setenv("VALIANT_LOGS_DIR", str(tmp_path / "logs"))
    secret_pw = "UltraSecretPortalPass!99"

    mock_kr = MagicMock()
    mock_kr.get_credential.return_value = SimpleNamespace(
        username="svc_automation",
        password=secret_pw,
    )

    ctx = WorkflowContext()
    ctx._run_id = "run_cred_mask"
    ctx._environment = "dev"
    RunLogManager.init_run_log(
        run_id="run_cred_mask",
        workflow_name="portal_log_download",
        env="dev",
        inputs={"credential_target": "portal.corp.local"},
    )

    with patch.object(CredentialHelper, "_import_keyring", return_value=mock_kr):
        user, pw = CredentialHelper.get_credential(
            "portal.corp.local",
            context=ctx,
            password_key="retrieved_secret",
        )

    assert user == "svc_automation"
    assert pw == secret_pw
    mock_kr.get_credential.assert_called_once_with("portal.corp.local", None)

    # Password must be masked in context snapshots
    masked = ctx.to_dict(mask_secrets=True)
    assert masked["retrieved_secret"] == "********"
    assert secret_pw not in str(masked)

    # Password must NEVER appear in disk run logs; target name should appear
    log_content = RunLogManager.read_log_content("run_cred_mask", env="dev")
    assert "portal.corp.local" in log_content
    assert "Lookup succeeded" in log_content
    assert secret_pw not in log_content


def test_get_credential_fallback_to_get_password():
    mock_kr = MagicMock()
    mock_kr.get_credential.return_value = None
    mock_kr.get_password.return_value = "fallback_pw_123"

    with patch.object(CredentialHelper, "_import_keyring", return_value=mock_kr):
        user, pw = CredentialHelper.get_credential("the-internet", username="tomsmith")

    assert user == "tomsmith"
    assert pw == "fallback_pw_123"
    mock_kr.get_password.assert_called_once_with("the-internet", "tomsmith")


def test_get_credential_not_found_raises_with_cmdkey_guidance():
    mock_kr = MagicMock()
    mock_kr.get_credential.return_value = None
    mock_kr.get_password.return_value = None

    with patch.object(CredentialHelper, "_import_keyring", return_value=mock_kr):
        with pytest.raises(CredentialNotFoundError) as exc_info:
            CredentialHelper.get_credential("missing.portal.local")

    msg = str(exc_info.value)
    assert "missing.portal.local" in msg
    assert "cmdkey /generic:missing.portal.local" in msg
    assert "valiant credentials set missing.portal.local" in msg


def test_missing_keyring_package_raises_unavailable_error():
    with patch.dict("sys.modules", {"keyring": None}):
        with pytest.raises(CredentialStoreUnavailableError) as exc_info:
            CredentialHelper.get_credential("the-internet")
        assert "pip install keyring" in str(exc_info.value)


def test_set_credential_stores_and_never_logs_password(tmp_path, monkeypatch):
    monkeypatch.setenv("VALIANT_LOGS_DIR", str(tmp_path / "logs"))
    secret_pw = "NeverLogThisPassword#42"

    mock_kr = MagicMock()
    ctx = WorkflowContext()
    ctx._run_id = "run_cred_set"
    ctx._environment = "dev"
    RunLogManager.init_run_log(
        run_id="run_cred_set",
        workflow_name="credential_setup",
        env="dev",
        inputs={"target": "the-internet"},
    )

    with patch.object(CredentialHelper, "_import_keyring", return_value=mock_kr):
        CredentialHelper.set_credential("the-internet", "tomsmith", secret_pw, context=ctx)

    mock_kr.set_password.assert_called_once_with("the-internet", "tomsmith", secret_pw)
    log_content = RunLogManager.read_log_content("run_cred_set", env="dev")
    assert "the-internet" in log_content
    assert secret_pw not in log_content


def test_delete_credential_success_and_not_found():
    class FakeDeleteError(Exception):
        pass

    mock_kr = MagicMock()
    mock_kr.errors = SimpleNamespace(PasswordDeleteError=FakeDeleteError)

    with patch.object(CredentialHelper, "_import_keyring", return_value=mock_kr):
        CredentialHelper.delete_credential("the-internet", "tomsmith")
    mock_kr.delete_password.assert_called_once_with("the-internet", "tomsmith")

    mock_kr.delete_password.side_effect = FakeDeleteError("not found")
    with patch.object(CredentialHelper, "_import_keyring", return_value=mock_kr):
        with pytest.raises(CredentialNotFoundError):
            CredentialHelper.delete_credential("the-internet", "tomsmith")


def test_list_check_and_api_credentials_never_expose_password(tmp_path, monkeypatch):
    """Verify CredentialHelper index, /api/credentials REST routes, and valiant credentials CLI."""
    from fastapi.testclient import TestClient
    from typer.testing import CliRunner
    from valiantflow.api.app import app as api_app
    from valiantflow.cli.main import app as cli_app

    index_file = tmp_path / "credentials.json"
    monkeypatch.setenv("VALIANT_CREDENTIALS_INDEX", str(index_file))
    secret_pw = "SuperSecret#999"

    store = {}

    class FakeCred:
        def __init__(self, u, p):
            self.username = u
            self.password = p

    mock_kr = MagicMock()
    mock_kr.errors = SimpleNamespace(PasswordDeleteError=KeyError)
    mock_kr.set_password.side_effect = lambda t, u, p: store.__setitem__((t, u), p)
    mock_kr.get_credential.side_effect = lambda t, u=None: next(
        (FakeCred(user, pw) for (tgt, user), pw in store.items() if tgt == t and (u is None or user == u)),
        None,
    )
    mock_kr.get_password.side_effect = lambda t, u: store.get((t, u))
    mock_kr.delete_password.side_effect = lambda t, u: store.pop((t, u))

    with patch.object(CredentialHelper, "_import_keyring", return_value=mock_kr):
        # 1. REST API: POST -> GET -> POST /check -> DELETE
        with TestClient(api_app) as client:
            res_post = client.post(
                "/api/credentials",
                json={"target": "elk-kibana", "username": "elastic", "password": secret_pw},
            )
            assert res_post.status_code == 200
            assert secret_pw not in res_post.text

            # Index file must never contain password
            assert index_file.exists()
            assert secret_pw not in index_file.read_text(encoding="utf-8")

            res_list = client.get("/api/credentials")
            assert res_list.status_code == 200
            items = res_list.json()["data"]
            assert len(items) == 1
            assert items[0]["target"] == "elk-kibana"
            assert items[0]["username"] == "elastic"
            assert items[0]["available"] is True
            assert secret_pw not in res_list.text

            res_check = client.post("/api/credentials/elk-kibana/check")
            assert res_check.status_code == 200
            assert res_check.json()["data"]["available"] is True
            assert secret_pw not in res_check.text

            res_del = client.delete("/api/credentials/elk-kibana")
            assert res_del.status_code == 200
            assert client.get("/api/credentials").json()["data"] == []

        # 2. CLI: valiant credentials set / list / check / delete
        cli_runner = CliRunner()
        r_set = cli_runner.invoke(
            cli_app,
            ["credentials", "set", "portal-x", "--username", "alice", "--password", secret_pw],
        )
        assert r_set.exit_code == 0
        assert secret_pw not in r_set.stdout

        r_list = cli_runner.invoke(cli_app, ["credentials", "list"])
        assert r_list.exit_code == 0
        assert "portal-x" in r_list.stdout
        assert "alice" in r_list.stdout

        r_check = cli_runner.invoke(cli_app, ["credentials", "check", "portal-x"])
        assert r_check.exit_code == 0

        r_del = cli_runner.invoke(cli_app, ["credentials", "delete", "portal-x"])
        assert r_del.exit_code == 0
        assert CredentialHelper.list_credentials() == []


def test_parse_cmdkey_output_and_merge_os_credentials(tmp_path, monkeypatch):
    """Verify cmdkey /list parsing and merging with .valiant/credentials.json."""
    monkeypatch.setenv("VALIANT_CREDENTIALS_INDEX", str(tmp_path / "credentials.json"))

    cmdkey_stdout = """
Currently stored credentials:

    Target: LegacyGeneric:target=elk-prod
    Type: Generic
    User: elastic_svc
    Local machine persistence

    Target: Domain:target=CORP-DC01
    Type: Domain Password
    User: CORP\\admin

    Target: LegacyGeneric:target=github.com
    Type: Generic
    User: octocat

    Target: LegacyGeneric:target=MicrosoftAccount:user=test@outlook.com
    Type: Generic
    User: test@outlook.com

    Target: LegacyGeneric:target=Microsoft_Office_16_ADAL
    Type: Generic
    User: corp_user
"""
    parsed = CredentialHelper._parse_cmdkey_output(cmdkey_stdout)
    assert [p["target"] for p in parsed] == [
        "elk-prod",
        "github.com",
        "MicrosoftAccount:user=test@outlook.com",
        "Microsoft_Office_16_ADAL",
    ]

    # Pre-register 'elk-prod' in Valiant index; OS discovery should not duplicate it
    # and should auto-filter Microsoft system keys from OS discovery
    CredentialHelper._record_index("elk-prod", "elastic_svc")
    mock_kr = MagicMock()
    mock_kr.get_credential.return_value = SimpleNamespace(username="elastic_svc", password="pw")

    with (
        patch.object(CredentialHelper, "_import_keyring", return_value=mock_kr),
        patch.object(CredentialHelper, "_discover_os_credentials", return_value=parsed),
    ):
        items = CredentialHelper.list_credentials()

    assert len(items) == 2
    by_target = {item["target"]: item for item in items}
    assert "MicrosoftAccount:user=test@outlook.com" not in by_target
    assert "Microsoft_Office_16_ADAL" not in by_target
    assert by_target["elk-prod"]["source"] == "valiant"
    assert by_target["elk-prod"]["available"] is True
    assert by_target["github.com"]["source"] == "os"
    assert by_target["github.com"]["username"] == "octocat"
    assert by_target["github.com"]["available"] is True
