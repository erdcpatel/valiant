"""
Cross-platform OS-native credential retrieval and management for unattended Valiant workflows.

Uses the ``keyring`` library (MIT license):
- Windows: Windows Credential Manager generic credentials
  (compatible with ``cmdkey /generic:<target> /user:<u> /pass:<p>``)
- macOS: Keychain
- Linux: Secret Service / KWallet
"""
import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


DEFAULT_CREDENTIALS_INDEX = ".valiant/credentials.json"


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
    def _index_path() -> Path:
        configured = os.environ.get("VALIANT_CREDENTIALS_INDEX", "").strip()
        if configured:
            return Path(configured)
        from ..core.environments import get_valiant_home
        return get_valiant_home() / "credentials.json"

    @classmethod
    def _load_index(cls) -> Dict[str, Dict[str, str]]:
        path = cls._index_path()
        if not path.exists():
            return {}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    @classmethod
    def _save_index(cls, data: Dict[str, Dict[str, str]]) -> None:
        path = cls._index_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
        if os.name != "nt" and path.exists():
            os.chmod(path, 0o600)

    @classmethod
    def _record_index(cls, target: str, username: str) -> None:
        index = cls._load_index()
        index[target] = {
            "target": target,
            "username": username,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        cls._save_index(index)

    @classmethod
    def _remove_index(cls, target: str) -> None:
        index = cls._load_index()
        if target in index:
            del index[target]
            cls._save_index(index)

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
                f"Or run the Valiant CLI:\n"
                f"  valiant credentials set {cleaned_target} --username <username>"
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

        cls._record_index(cleaned_target, cleaned_user)
        cls._log_safe(
            context,
            f"[CREDENTIALS] Stored credential for target '{cleaned_target}' (username: '{cleaned_user}').",
        )

    @classmethod
    def delete_credential(
        cls,
        target: str,
        username: Optional[str] = None,
        context: Optional[Any] = None,
    ) -> None:
        """Remove a stored credential from the OS credential store and metadata index."""
        cleaned_target = (target or "").strip()
        if not cleaned_target:
            raise ValueError("Credential target name must be a non-empty string.")

        cleaned_user = (username or "").strip()
        if not cleaned_user:
            indexed = cls._load_index().get(cleaned_target)
            cleaned_user = (indexed or {}).get("username", "").strip()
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

        cls._remove_index(cleaned_target)
        cls._log_safe(
            context,
            f"[CREDENTIALS] Deleted credential for target '{cleaned_target}' (username: '{cleaned_user}').",
        )

    @classmethod
    def check_credential(
        cls,
        target: str,
        username: Optional[str] = None,
        register_if_found: bool = False,
    ) -> Dict[str, Any]:
        """
        Verify whether a credential exists in the OS credential store without returning
        the password value. When ``register_if_found=True`` and found, records its
        non-sensitive metadata in ``.valiant/credentials.json``.
        """
        cleaned_target = (target or "").strip()
        if not cleaned_target:
            raise ValueError("Credential target name must be a non-empty string.")

        indexed = cls._load_index().get(cleaned_target)
        lookup_user = (username or "").strip() or (indexed or {}).get("username") or None

        try:
            resolved_user, _ = cls.get_credential(cleaned_target, username=lookup_user)
            if register_if_found and resolved_user:
                cls._record_index(cleaned_target, resolved_user)
            return {
                "target": cleaned_target,
                "username": resolved_user,
                "available": True,
                "error": None,
            }
        except CredentialNotFoundError:
            return {
                "target": cleaned_target,
                "username": lookup_user or "",
                "available": False,
                "error": "Not found in OS credential store",
            }
        except CredentialStoreUnavailableError as exc:
            return {
                "target": cleaned_target,
                "username": lookup_user or "",
                "available": False,
                "error": str(exc),
            }

    @staticmethod
    def _parse_cmdkey_output(stdout: str) -> List[Dict[str, str]]:
        """Parse ``cmdkey /list`` output into ``[{target, username}]`` without secrets."""
        results: List[Dict[str, str]] = []
        current_target: Optional[str] = None
        current_user: str = ""
        current_type: str = ""

        def _flush() -> None:
            if not current_target:
                return
            if current_type and "generic" not in current_type.lower():
                return
            cleaned = current_target
            for prefix in ("LegacyGeneric:target=", "Domain:target="):
                if cleaned.startswith(prefix):
                    cleaned = cleaned[len(prefix):]
                    break
            cleaned = cleaned.strip()
            if cleaned:
                results.append({"target": cleaned, "username": current_user.strip()})

        for raw_line in (stdout or "").splitlines():
            line = raw_line.strip()
            if not line:
                _flush()
                current_target = None
                current_user = ""
                current_type = ""
                continue
            if line.lower().startswith("target:"):
                _flush()
                current_target = line.split(":", 1)[1].strip()
                current_user = ""
                current_type = ""
            elif line.lower().startswith("type:"):
                current_type = line.split(":", 1)[1].strip()
            elif line.lower().startswith("user:"):
                current_user = line.split(":", 1)[1].strip()

        _flush()
        return results

    @classmethod
    def _discover_windows_credentials(cls) -> List[Dict[str, str]]:
        """
        Enumerate generic credentials from Windows Credential Manager without reading
        secret blobs. Uses ``CredEnumerateW`` first, with ``cmdkey /list`` fallback.
        """
        if os.name != "nt":
            return []

        try:
            import ctypes
            from ctypes import wintypes

            class _CREDENTIALW(ctypes.Structure):
                _fields_ = [
                    ("Flags", wintypes.DWORD),
                    ("Type", wintypes.DWORD),
                    ("TargetName", wintypes.LPWSTR),
                    ("Comment", wintypes.LPWSTR),
                    ("LastWritten", wintypes.FILETIME),
                    ("CredentialBlobSize", wintypes.DWORD),
                    ("CredentialBlob", wintypes.LPVOID),
                    ("Persist", wintypes.DWORD),
                    ("AttributeCount", wintypes.DWORD),
                    ("Attributes", wintypes.LPVOID),
                    ("TargetAlias", wintypes.LPWSTR),
                    ("UserName", wintypes.LPWSTR),
                ]

            p_cred = ctypes.POINTER(_CREDENTIALW)
            pp_cred = ctypes.POINTER(p_cred)
            advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
            advapi32.CredEnumerateW.argtypes = [
                wintypes.LPCWSTR,
                wintypes.DWORD,
                ctypes.POINTER(wintypes.DWORD),
                ctypes.POINTER(pp_cred),
            ]
            advapi32.CredEnumerateW.restype = wintypes.BOOL
            advapi32.CredFree.argtypes = [wintypes.LPVOID]
            advapi32.CredFree.restype = None

            count = wintypes.DWORD(0)
            creds_ptr = pp_cred()
            ok = advapi32.CredEnumerateW(None, 0, ctypes.byref(count), ctypes.byref(creds_ptr))
            if not ok:
                err = ctypes.get_last_error()
                # ERROR_NOT_FOUND (1168) simply means no credentials exist
                if err == 1168:
                    return []
                raise OSError(err, f"CredEnumerateW failed with error {err}")

            items: List[Dict[str, str]] = []
            try:
                for idx in range(count.value):
                    cred = creds_ptr[idx].contents
                    if cred.Type != 1:  # CRED_TYPE_GENERIC
                        continue
                    target = (cred.TargetName or "").strip()
                    if target.startswith("LegacyGeneric:target="):
                        target = target[len("LegacyGeneric:target="):].strip()
                    if not target:
                        continue
                    items.append(
                        {
                            "target": target,
                            "username": (cred.UserName or "").strip(),
                        }
                    )
            finally:
                if creds_ptr:
                    advapi32.CredFree(creds_ptr)
            return items
        except Exception:
            try:
                res = subprocess.run(
                    ["cmdkey", "/list"],
                    capture_output=True,
                    text=True,
                    timeout=5,
                    check=False,
                )
                if res.returncode == 0 and res.stdout:
                    return cls._parse_cmdkey_output(res.stdout)
            except Exception:
                pass
            return []

    @classmethod
    def _discover_os_credentials(cls) -> List[Dict[str, str]]:
        """Discover existing OS credential store entries (metadata only, never secrets)."""
        if os.name == "nt":
            return cls._discover_windows_credentials()
        return []

    @classmethod
    def list_credentials(cls) -> List[Dict[str, Any]]:
        """
        List registered credential targets from ``.valiant/credentials.json`` merged with
        live OS credential store discovery (e.g. Windows Credential Manager), never
        returning passwords.
        """
        index = cls._load_index()
        items: List[Dict[str, Any]] = []
        seen_targets = set()

        for target in sorted(index.keys()):
            entry = index[target]
            username = str(entry.get("username") or "")
            status = cls.check_credential(target, username=username or None)
            seen_targets.add(target)
            items.append(
                {
                    "target": target,
                    "username": status["username"] or username,
                    "updated_at": entry.get("updated_at"),
                    "available": status["available"],
                    "error": status["error"],
                    "source": "valiant",
                }
            )

        for os_entry in cls._discover_os_credentials():
            target = (os_entry.get("target") or "").strip()
            if not target or target in seen_targets or "microsoft" in target.lower():
                continue
            seen_targets.add(target)
            items.append(
                {
                    "target": target,
                    "username": (os_entry.get("username") or "").strip(),
                    "updated_at": None,
                    "available": True,
                    "error": None,
                    "source": "os",
                }
            )

        return items
