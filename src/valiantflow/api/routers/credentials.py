"""
OS Credential Store management API router.

Exposes non-sensitive metadata listing, secure storage, availability checks, and
deletion against the OS-native credential store (Windows Credential Manager,
macOS Keychain, or Linux Secret Service). Passwords are never returned or logged.
"""
import asyncio
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from ...tools.credentials import (
    CredentialHelper,
    CredentialNotFoundError,
    CredentialStoreUnavailableError,
)


router = APIRouter(prefix="/credentials", tags=["credentials"])


class CredentialSetRequest(BaseModel):
    target: str = Field(..., min_length=1, description="Target name (e.g. 'the-internet' or 'elk-kibana')")
    username: str = Field(..., min_length=1, description="Account username")
    password: str = Field(..., min_length=1, description="Secret password (stored in OS credential store only)")


@router.get("")
async def list_credentials():
    """List registered credential targets and their OS credential store availability."""
    items = await asyncio.to_thread(CredentialHelper.list_credentials)
    return {"status": "success", "data": items}


@router.post("")
async def set_credential(payload: CredentialSetRequest):
    """Store or update a credential in the OS credential store."""
    try:
        await asyncio.to_thread(
            CredentialHelper.set_credential,
            payload.target,
            payload.username,
            payload.password,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except CredentialStoreUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    return {
        "status": "success",
        "target": payload.target.strip(),
        "username": payload.username.strip(),
    }


@router.post("/{target}/check")
async def check_credential(
    target: str,
    username: Optional[str] = Query(None, description="Optional username override"),
    register: bool = Query(True, description="Register target metadata if found in OS credential store"),
):
    """Verify whether a credential target resolves in the OS credential store."""
    try:
        result = await asyncio.to_thread(
            CredentialHelper.check_credential,
            target,
            username,
            register,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"status": "success", "data": result}


@router.delete("/{target}")
async def delete_credential(
    target: str,
    username: Optional[str] = Query(None, description="Optional username override"),
):
    """Delete a stored credential from the OS credential store and metadata index."""
    try:
        await asyncio.to_thread(CredentialHelper.delete_credential, target, username)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except CredentialNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except CredentialStoreUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    return {"status": "success", "target": target.strip()}
