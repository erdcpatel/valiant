"""
Credential Store Setup Utility Workflow
=======================================
Seed or remove credentials in the OS-native credential store (Windows Credential Manager,
macOS Keychain, or Linux Secret Service) via ``CredentialHelper`` without leaving secrets
in workflow logs or history.

CLI Examples
------------
Store a credential:
  ``valiant run credential_setup --env dev --set action=set --set target=the-internet --set username=tomsmith --set password=SuperSecretPassword!``

Delete a credential:
  ``valiant run credential_setup --env dev --set action=delete --set target=the-internet --set username=tomsmith``
"""
from typing import Literal, Optional

from backend.valiant import (
    CredentialHelper,
    StepResult,
    Workflow,
    WorkflowContext,
    step,
    workflow,
)


@workflow(
    name="credential_setup",
    description="Store or delete credentials in the OS credential store (Windows Credential Manager / Keychain / Secret Service).",
    tags=["credentials", "security", "setup", "utility"],
)
class CredentialSetupWorkflow(Workflow):
    name = "OS Credential Store Setup"
    description = (
        "Seed or remove portal credentials in Windows Credential Manager (or macOS/Linux keyring) "
        "for fully unattended workflow execution."
    )
    version = "1.0.0"
    tags = ["credentials", "security", "setup", "utility"]
    # Operational utility (not a sample template), so keep visible even when templates are hidden
    is_default = False

    action: Literal["set", "delete"] = "set"
    target: str = "the-internet"
    username: str = "tomsmith"
    password: Optional[str] = ""

    @step("Manage OS Credential", order=1, timeout=30.0, tags=["credentials", "security"])
    def manage_credential(self, context: WorkflowContext) -> StepResult:
        action = str(context.get("action") or "set").strip().lower()
        target = str(context.get("target") or "").strip()
        username = str(context.get("username") or "").strip()
        password = str(context.get("password") or "")

        # Ensure password is always marked sensitive in context
        context.mark_sensitive("password")

        if not target or not username:
            return self.failure("Both 'target' and 'username' inputs are required.")

        if action == "set":
            if not password:
                return self.failure("A non-empty 'password' input is required when action='set'.")
            CredentialHelper.set_credential(target, username, password, context=context)
            res = self.success(
                f"Stored credential for target '{target}' (username: '{username}') in OS credential store.",
                data={"action": "set", "target": target, "username": username},
            )
            res.add_metric("action", "set")
            res.add_metric("target", target)
            return res

        if action == "delete":
            CredentialHelper.delete_credential(target, username, context=context)
            res = self.success(
                f"Deleted credential for target '{target}' (username: '{username}') from OS credential store.",
                data={"action": "delete", "target": target, "username": username},
            )
            res.add_metric("action", "delete")
            res.add_metric("target", target)
            return res

        return self.failure(f"Unsupported action '{action}'. Expected 'set' or 'delete'.")
