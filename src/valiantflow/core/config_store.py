"""
Shared Configuration & Metadata Store (`ConfigStore`).

Provides a lightweight, file-backed JSON store (``.valiant/config.json``, overridable via
``VALIANT_CONFIG_FILE``) for common lists, mappings, and metadata reused across multiple
workflows and dynamic input dropdowns (e.g., regions, clusters by region, ELK indices, teams).
"""
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional


DEFAULT_CONFIG_PATH = ".valiant/config.json"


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
    """Shared cross-workflow metadata & configuration store."""

    @staticmethod
    def _config_path() -> Path:
        configured = os.environ.get("VALIANT_CONFIG_FILE", "").strip()
        return Path(configured) if configured else Path(DEFAULT_CONFIG_PATH)

    @classmethod
    def get_all(cls) -> Dict[str, Dict[str, Any]]:
        path = cls._config_path()
        if not path.exists():
            return {}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                return {}
            normalized: Dict[str, Dict[str, Any]] = {}
            for k, v in data.items():
                if isinstance(v, dict) and "value" in v:
                    normalized[str(k)] = v
                else:
                    normalized[str(k)] = {
                        "value": v,
                        "description": "",
                        "updated_at": None,
                    }
            return normalized
        except Exception:
            return {}

    @classmethod
    def _save_all(cls, data: Dict[str, Dict[str, Any]]) -> None:
        path = cls._config_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")

    @classmethod
    def get(cls, key: str, default: Any = None) -> Any:
        cleaned = (key or "").strip()
        if not cleaned:
            return default
        entry = cls.get_all().get(cleaned)
        if entry is None:
            return default
        return entry.get("value", default)

    @classmethod
    def set(cls, key: str, value: Any, description: str = "") -> Dict[str, Any]:
        cleaned = (key or "").strip()
        if not cleaned:
            raise ValueError("Config key must be a non-empty string.")
        data = cls.get_all()
        record = {
            "value": value,
            "description": (description or "").strip(),
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        data[cleaned] = record
        cls._save_all(data)
        return {"key": cleaned, **record}

    @classmethod
    def delete(cls, key: str) -> bool:
        cleaned = (key or "").strip()
        data = cls.get_all()
        if cleaned not in data:
            return False
        del data[cleaned]
        cls._save_all(data)
        return True

    @classmethod
    def resolve_options(
        cls,
        source_key: str,
        depends_value: Optional[str] = None,
    ) -> List[Dict[str, str]]:
        """
        Resolve dropdown options from a shared config key.

        - If the stored value is a list, returns normalized ``[{"value", "label"}]``.
        - If the stored value is a dict and ``depends_value`` is provided, looks up
          ``value[depends_value]`` (supporting cascading dropdowns with zero Python code).
        - If the stored value is a dict and ``depends_value`` is omitted, returns the dict keys.
        """
        raw = cls.get(source_key)
        if raw is None:
            return []
        if isinstance(raw, dict):
            if depends_value is not None and depends_value != "":
                return normalize_option_items(raw.get(depends_value, []))
            return normalize_option_items(raw)
        return normalize_option_items(raw)
