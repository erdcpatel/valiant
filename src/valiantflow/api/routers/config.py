"""
Shared Configuration & Metadata Store API router.

Allows operators and workflows to manage shared lists, mappings, and config
values (``.valiant/config.json``) leveraged across multiple workflows.
"""
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ...core.config_store import ConfigStore


router = APIRouter(prefix="/config", tags=["Config"])


class ConfigUpsertRequest(BaseModel):
    value: Any = Field(..., description="JSON value (list, dict, string, number, or boolean)")
    description: str = Field("", description="Optional description of how this shared metadata is used")


@router.get("")
def list_shared_config():
    """List all shared configuration and metadata entries."""
    return {"status": "success", "data": ConfigStore.get_all()}


@router.get("/{key}")
def get_shared_config(key: str):
    """Retrieve a single shared configuration value."""
    all_cfg = ConfigStore.get_all()
    if key not in all_cfg:
        raise HTTPException(status_code=404, detail=f"Config key '{key}' not found")
    return {"status": "success", "key": key, **all_cfg[key]}


@router.put("/{key}")
def upsert_shared_config(key: str, payload: ConfigUpsertRequest):
    """Create or update a shared configuration entry."""
    try:
        saved = ConfigStore.set(key, payload.value, description=payload.description)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"status": "success", "data": saved}


@router.delete("/{key}")
def delete_shared_config(key: str):
    """Delete a shared configuration entry."""
    deleted = ConfigStore.delete(key)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Config key '{key}' not found")
    return {"status": "success", "key": key}
