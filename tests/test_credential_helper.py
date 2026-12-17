"""
Unit tests for CredentialHelper (backend/valiant/tools/credentials.py)
and the credential_setup utility workflow.
"""
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from backend.valiant.core.context import WorkflowContext
from backend.valiant.core.logging import RunLogManager
from backend.valiant.core.models import InputType
from backend.valiant.core.registry import WorkflowRegistry
from backend.valiant.core.runner import WorkflowRunner
from backend.valiant.tools.credentials import (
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
    assert "credential_setup" in msg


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


@pytest.mark.anyio
async def test_credential_setup_workflow_executes_and_masks_secret(tmp_path, monkeypatch):
    monkeypatch.setenv("VALIANT_LOGS_DIR", str(tmp_path / "logs"))
    secret_pw = "WorkflowSecret#777"

    reg = WorkflowRegistry()
    reg.discover()
    assert "credential_setup" in reg.list_workflows(include_defaults=True)

    wf_cls = reg.get("credential_setup")
    wf = wf_cls()
    inputs_by_name = {f.name: f for f in wf.inputs()}
    assert inputs_by_name["password"].type == InputType.PASSWORD
    assert inputs_by_name["password"].sensitive is True

    mock_kr = MagicMock()
    with patch.object(CredentialHelper, "_import_keyring", return_value=mock_kr):
        runner = WorkflowRunner(workflow=wf, run_id="run_wf_cred", environment="dev")
        result = await runner.run(
            inputs={
                "action": "set",
                "target": "the-internet",
                "username": "tomsmith",
                "password": secret_pw,
            }
        )

    assert result.status == "completed"
    mock_kr.set_password.assert_called_once_with("the-internet", "tomsmith", secret_pw)
    assert result.context.get("password") == "********"
    assert secret_pw not in str(result.model_dump())
