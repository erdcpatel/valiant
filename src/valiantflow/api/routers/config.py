"""
Shared Configuration & Metadata Store API router.

Allows operators and workflows to manage layered, per-environment shared lists,
mappings, and config values (``config/config.common.json``, ``config/config.{env}.json``,
and ``.valiant/config.{env}.json``).
"""
from typing import Any, Literal, Optional

from fastapi import APIRouter, Header, HTTPException, Query
from pydantic import BaseModel, Field

from ...core.config_store import ConfigStore
from ...core.environments import normalize_environment


router = APIRouter(prefix="/config", tags=["Config"])


class ConfigUpsertRequest(BaseModel):
    value: Any = Field(..., description="JSON value (list, dict, string, number, or boolean)")
    description: str = Field("", description="Optional description of how this shared metadata is used")
    scope: Literal["env", "common", "local"] = Field(
        "env",
        description="Target config layer: 'env' (config/config.{env}.json), 'common' (config/config.common.json), or 'local' (.valiant/config.{env}.json)",
    )


@router.get("")
def list_shared_config(
    env: Optional[str] = Query(None, description="Target environment (dev, uat, prod)"),
    x_valiant_env: Optional[str] = Header(None, alias="X-Valiant-Env"),
):
    """List merged shared configuration and metadata entries for the active environment."""
    target_env = normalize_environment(env or x_valiant_env or "dev")
    return {"status": "success", "env": target_env, "data": ConfigStore.get_all(env=target_env)}


@router.get("/{key}")
def get_shared_config(
    key: str,
    env: Optional[str] = Query(None),
    x_valiant_env: Optional[str] = Header(None, alias="X-Valiant-Env"),
):
    """Retrieve a single shared configuration value for the active environment."""
    target_env = normalize_environment(env or x_valiant_env or "dev")
    all_cfg = ConfigStore.get_all(env=target_env)
    if key not in all_cfg:
        raise HTTPException(status_code=404, detail=f"Config key '{key}' not found")
    return {"status": "success", "env": target_env, "key": key, **all_cfg[key]}


@router.put("/{key}")
def upsert_shared_config(
    key: str,
    payload: ConfigUpsertRequest,
    env: Optional[str] = Query(None),
    x_valiant_env: Optional[str] = Header(None, alias="X-Valiant-Env"),
):
    """Create or update a shared configuration entry in the chosen scope."""
    target_env = normalize_environment(env or x_valiant_env or "dev")
    try:
        saved = ConfigStore.set(
            key,
            payload.value,
            description=payload.description,
            env=target_env,
            scope=payload.scope,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"status": "success", "env": target_env, "data": saved}


@router.delete("/{key}")
def delete_shared_config(
    key: str,
    env: Optional[str] = Query(None),
    scope: Optional[Literal["env", "common", "local"]] = Query(None),
    x_valiant_env: Optional[str] = Header(None, alias="X-Valiant-Env"),
):
    """Delete a shared configuration entry."""
    target_env = normalize_environment(env or x_valiant_env or "dev")
    deleted = ConfigStore.delete(key, env=target_env, scope=scope)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Config key '{key}' not found")
    return {"status": "success", "env": target_env, "key": key}
