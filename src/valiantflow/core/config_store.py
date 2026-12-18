"""
Shared Configuration & Metadata Store (`ConfigStore`).

Supports a layered, version-controlled client folder structure:
1. ``config/config.common.json`` — shared metadata across all environments
2. ``config/config.{env}.json`` — environment-specific overrides (dev, uat, prod)
3. ``.valiant/config.{env}.json`` — optional local/runtime overrides (gitignored)

Also honors ``VALIANT_CONFIG_DIR`` (defaults to ``./config``) and legacy single-file
``VALIANT_CONFIG_FILE`` overrides.
"""
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional


DEFAULT_CONFIG_DIR = "config"
DEFAULT_LOCAL_CONFIG_DIR = ".valiant"


def normalize_option_items(raw: Any) -> List[Dict[str, str]]:
    """Normalize strings, dicts, or ``{value, label}`` pairs into ``[{"value", "label"}]``."""
    if raw is None:
        return []
    if isinstance(raw, dict):
        return [{"value": str(k), "label": str(k)} for k in raw.keys()]
    if not isinstance(raw, (list, tuple)):
        return [{"value": str(raw), "label": str(raw)}]

    items: List[Dict[str, str]] = []
    for entry in raw:
        if isinstance(entry, dict):
            val = entry.get("value")
            lbl = entry.get("label")
            if val is None and lbl is None:
                continue
            val_str = str(val if val is not None else lbl)
            lbl_str = str(lbl if lbl is not None else val_str)
            items.append({"value": val_str, "label": lbl_str})
        else:
            s = str(entry)
            items.append({"value": s, "label": s})
    return items


class ConfigStore:
    """Shared cross-workflow, environment-aware metadata & configuration store."""

    @staticmethod
    def _normalize_env(env: Optional[str]) -> str:
        cleaned = (env or os.environ.get("VALIANT_ENV") or "dev").strip().lower()
        return cleaned or "dev"

    @staticmethod
    def _legacy_file_override() -> Optional[Path]:
        configured = os.environ.get("VALIANT_CONFIG_FILE", "").strip()
        return Path(configured) if configured else None

    @staticmethod
    def _config_dir() -> Path:
        configured = os.environ.get("VALIANT_CONFIG_DIR", "").strip()
        return Path(configured) if configured else Path(DEFAULT_CONFIG_DIR)

    @staticmethod
    def _local_dir() -> Path:
        configured = os.environ.get("VALIANT_LOCAL_CONFIG_DIR", "").strip()
        if configured:
            return Path(configured)
        from .environments import get_valiant_home
        return get_valiant_home() / "config"

    @classmethod
    def _layer_paths(cls, env: str) -> List[tuple[str, Path]]:
        legacy = cls._legacy_file_override()
        if legacy is not None:
            return [(env, legacy)]
        cfg_dir = cls._config_dir()
        local_dir = cls._local_dir()
        return [
            ("common", cfg_dir / "config.common.json"),
            (env, cfg_dir / f"config.{env}.json"),
            ("local", local_dir / f"config.{env}.json"),
        ]

    @classmethod
    def _target_path(cls, env: str, scope: Literal["env", "common", "local"]) -> Path:
        legacy = cls._legacy_file_override()
        if legacy is not None:
            return legacy
        cfg_dir = cls._config_dir()
        local_dir = cls._local_dir()
        if scope == "common":
            return cfg_dir / "config.common.json"
        if scope == "local":
            return local_dir / f"config.{env}.json"
        return cfg_dir / f"config.{env}.json"

    @staticmethod
    def _read_file(path: Path) -> Dict[str, Dict[str, Any]]:
        if not path.exists():
            return {}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                return {}
            normalized: Dict[str, Dict[str, Any]] = {}
            for k, v in data.items():
                if isinstance(v, dict) and "value" in v:
                    normalized[str(k)] = dict(v)
                else:
                    normalized[str(k)] = {
                        "value": v,
                        "description": "",
                        "updated_at": None,
                    }
            return normalized
        except Exception:
            return {}

    @staticmethod
    def _write_file(path: Path, data: Dict[str, Dict[str, Any]]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")

    @classmethod
    def get_all(cls, env: Optional[str] = None) -> Dict[str, Dict[str, Any]]:
        """
        Return merged shared config for ``env`` in precedence order:
        ``config.common.json`` < ``config.{env}.json`` < ``.valiant/config.{env}.json``.
        """
        target_env = cls._normalize_env(env)
        merged: Dict[str, Dict[str, Any]] = {}
        for source_label, path in cls._layer_paths(target_env):
            entries = cls._read_file(path)
            for k, entry in entries.items():
                merged[k] = {
                    **entry,
                    "source": source_label,
                }
        return merged

    @classmethod
    def get(cls, key: str, default: Any = None, env: Optional[str] = None) -> Any:
        cleaned = (key or "").strip()
        if not cleaned:
            return default
        entry = cls.get_all(env=env).get(cleaned)
        if entry is None:
            return default
        return entry.get("value", default)

    @classmethod
    def set(
        cls,
        key: str,
        value: Any,
        description: str = "",
        env: Optional[str] = None,
        scope: Literal["env", "common", "local"] = "env",
    ) -> Dict[str, Any]:
        cleaned = (key or "").strip()
        if not cleaned:
            raise ValueError("Config key must be a non-empty string.")
        target_env = cls._normalize_env(env)
        target_path = cls._target_path(target_env, scope)
        data = cls._read_file(target_path)
        record = {
            "value": value,
            "description": (description or "").strip(),
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        data[cleaned] = record
        cls._write_file(target_path, data)
        source_label = "common" if scope == "common" else ("local" if scope == "local" else target_env)
        return {"key": cleaned, "source": source_label, **record}

    @classmethod
    def delete(
        cls,
        key: str,
        env: Optional[str] = None,
        scope: Optional[Literal["env", "common", "local"]] = None,
    ) -> bool:
        cleaned = (key or "").strip()
        if not cleaned:
            return False
        target_env = cls._normalize_env(env)

        if scope is not None:
            target_path = cls._target_path(target_env, scope)
            data = cls._read_file(target_path)
            if cleaned not in data:
                return False
            del data[cleaned]
            cls._write_file(target_path, data)
            return True

        # Delete from highest-precedence layer where key exists
        for _, path in reversed(cls._layer_paths(target_env)):
            data = cls._read_file(path)
            if cleaned in data:
                del data[cleaned]
                cls._write_file(path, data)
                return True
        return False

    @classmethod
    def resolve_options(
        cls,
        source_key: str,
        depends_value: Optional[str] = None,
        env: Optional[str] = None,
    ) -> List[Dict[str, str]]:
        """
        Resolve dropdown options from a shared config key for ``env``.
        """
        raw = cls.get(source_key, env=env)
        if raw is None:
            return []
        if isinstance(raw, dict):
            if depends_value is not None and depends_value != "":
                return normalize_option_items(raw.get(depends_value, []))
            return normalize_option_items(raw)
        return normalize_option_items(raw)
