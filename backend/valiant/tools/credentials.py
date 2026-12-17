"""
Cross-platform OS-native credential retrieval and management for unattended Valiant workflows.

Uses the ``keyring`` library (MIT license):
- Windows: Windows Credential Manager generic credentials
  (compatible with ``cmdkey /generic:<target> /user:<u> /pass:<p>``)
- macOS: Keychain
- Linux: Secret Service / KWallet
"""
from typing import Any, Optional, Tuple


class CredentialStoreUnavailableError(RuntimeError):
    """Raised when the ``keyring`` library or an OS credential backend is unavailable."""


class CredentialNotFoundError(LookupError):
    """Raised when no credential entry exists for the requested target."""


class CredentialHelper:
    """Helper methods for retrieving and managing secrets in the OS credential store."""

    @staticmethod
    def _import_keyring() -> Any:
        try:
            import keyring  # type: ignore[import-untyped]
            return keyring
        except ImportError as exc:
            raise CredentialStoreUnavailableError(
                "The 'keyring' package is not installed. "
                "Install it with: pip install keyring>=24.0"
            ) from exc

    @staticmethod
    def _log_safe(context: Optional[Any], message: str, stream: str = "stdout") -> None:
        """Log non-sensitive credential lookup status without ever exposing secret values."""
        if context is not None and hasattr(context, "log"):
            context.log(message, stream=stream)

    @classmethod
    def get_credential(
        cls,
        target: str,
        username: Optional[str] = None,
        context: Optional[Any] = None,
        password_key: Optional[str] = None,
    ) -> Tuple[str, str]:
        """
        Fetch ``(username, password)`` from the OS credential store for ``target``.

        On Windows this reads Windows Credential Manager generic credentials
        (manageable via ``cmdkey /generic:<target> /user:<u> /pass:<p>``).

        If ``context`` is provided, logs only the target name and lookup outcome.
        If both ``context`` and ``password_key`` are provided, stores the password in
        ``context`` with ``sensitive=True`` so it is masked in logs, artifacts, and reports.
        """
        cleaned_target = (target or "").strip()
        if not cleaned_target:
            raise ValueError("Credential target name must be a non-empty string.")

        kr = cls._import_keyring()

        resolved_user: Optional[str] = None
        resolved_pass: Optional[str] = None

        try:
            cred = kr.get_credential(cleaned_target, username)
            if cred is not None:
                resolved_user = getattr(cred, "username", None)
                resolved_pass = getattr(cred, "password", None)
        except Exception as exc:
            # Some keyring backends do not implement get_credential without username
            if username is None:
                cls._log_safe(
                    context,
                    f"[CREDENTIALS] Lookup failed for target '{cleaned_target}': {exc}",
                    stream="stderr",
                )
                raise CredentialStoreUnavailableError(
                    f"Failed to query OS credential store for target '{cleaned_target}': {exc}"
                ) from exc

        if resolved_pass is None and username:
            try:
                resolved_pass = kr.get_password(cleaned_target, username)
                if resolved_pass is not None:
                    resolved_user = username
            except Exception as exc:
                cls._log_safe(
                    context,
                    f"[CREDENTIALS] Lookup failed for target '{cleaned_target}': {exc}",
                    stream="stderr",
                )
                raise CredentialStoreUnavailableError(
                    f"Failed to query OS credential store for target '{cleaned_target}': {exc}"
                ) from exc

        if resolved_user is None or resolved_pass is None:
            cls._log_safe(
                context,
                f"[CREDENTIALS] No credential found for target '{cleaned_target}'.",
                stream="stderr",
            )
            raise CredentialNotFoundError(
                f"No credential found in OS credential store for target '{cleaned_target}'. "
                f"Seed it on Windows with:\n"
                f"  cmdkey /generic:{cleaned_target} /user:<username> /pass:<password>\n"
                f"Or run the Valiant setup workflow:\n"
                f"  valiant run credential_setup --env dev "
                f"--set action=set --set target={cleaned_target} "
                f"--set username=<username> --set password=<password>"
            )

        if context is not None and password_key:
            context.set(password_key, resolved_pass, sensitive=True)

        cls._log_safe(
            context,
            f"[CREDENTIALS] Lookup succeeded for target '{cleaned_target}' (username: '{resolved_user}').",
        )
        return str(resolved_user), str(resolved_pass)

    @classmethod
    def set_credential(
        cls,
        target: str,
        username: str,
        password: str,
        context: Optional[Any] = None,
    ) -> None:
        """
        Store a credential in the OS credential store under ``target`` and ``username``.
        Never logs or echoes the password value.
        """
        cleaned_target = (target or "").strip()
        cleaned_user = (username or "").strip()
        if not cleaned_target:
            raise ValueError("Credential target name must be a non-empty string.")
        if not cleaned_user:
            raise ValueError("Username must be a non-empty string.")
        if not password:
            raise ValueError("Password must be a non-empty string.")

        kr = cls._import_keyring()
        try:
            kr.set_password(cleaned_target, cleaned_user, password)
        except Exception as exc:
            cls._log_safe(
                context,
                f"[CREDENTIALS] Failed to store credential for target '{cleaned_target}': {exc}",
                stream="stderr",
            )
            raise CredentialStoreUnavailableError(
                f"Failed to store credential for target '{cleaned_target}': {exc}"
            ) from exc

        cls._log_safe(
            context,
            f"[CREDENTIALS] Stored credential for target '{cleaned_target}' (username: '{cleaned_user}').",
        )

    @classmethod
    def delete_credential(
        cls,
        target: str,
        username: str,
        context: Optional[Any] = None,
    ) -> None:
        """Remove a stored credential from the OS credential store."""
        cleaned_target = (target or "").strip()
        cleaned_user = (username or "").strip()
        if not cleaned_target:
            raise ValueError("Credential target name must be a non-empty string.")
        if not cleaned_user:
            raise ValueError("Username must be a non-empty string.")

        kr = cls._import_keyring()
        password_delete_error = getattr(getattr(kr, "errors", None), "PasswordDeleteError", None)
        try:
            kr.delete_password(cleaned_target, cleaned_user)
        except Exception as exc:
            if password_delete_error is not None and isinstance(exc, password_delete_error):
                cls._log_safe(
                    context,
                    f"[CREDENTIALS] No credential to delete for target '{cleaned_target}'.",
                    stream="stderr",
                )
                raise CredentialNotFoundError(
                    f"No credential found to delete for target '{cleaned_target}' "
                    f"(username: '{cleaned_user}')."
                ) from exc
            cls._log_safe(
                context,
                f"[CREDENTIALS] Failed to delete credential for target '{cleaned_target}': {exc}",
                stream="stderr",
            )
            raise CredentialStoreUnavailableError(
                f"Failed to delete credential for target '{cleaned_target}': {exc}"
            ) from exc

        cls._log_safe(
            context,
            f"[CREDENTIALS] Deleted credential for target '{cleaned_target}' (username: '{cleaned_user}').",
        )
