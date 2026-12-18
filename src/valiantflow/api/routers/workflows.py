import inspect
import json
import os
from fastapi import APIRouter, Header, HTTPException, Query
from typing import Dict, Any, Optional
from ...core.config_store import ConfigStore, normalize_option_items
from ...core.registry import registry

router = APIRouter(prefix="/workflows", tags=["Workflows"])


@router.get("", response_model=Dict[str, Any])
def list_all_workflows(include_defaults: bool = Query(True, description="Whether to include built-in default template workflows")):
    """List all registered workflows, their metadata, and input schemas."""
    registry.discover()
    hide_env = os.environ.get("VALIANT_HIDE_DEFAULTS", "0").lower() in ("1", "true", "yes")
    effective_include = include_defaults and not hide_env
    workflows = registry.list_workflows(include_defaults=effective_include)
    return {
        "success": True,
        "count": len(workflows),
        "data": workflows
    }


@router.get("/{workflow_id}")
def get_workflow_schema(workflow_id: str):
    """Retrieve detailed schema and steps for a specific workflow."""
    registry.discover()
    workflows = registry.list_workflows()
    if workflow_id not in workflows:
        raise HTTPException(status_code=404, detail=f"Workflow '{workflow_id}' not found")
    return {
        "success": True,
        "data": workflows[workflow_id]
    }


@router.get("/{workflow_id}/inputs/{field_name}/options")
async def resolve_workflow_input_options(
    workflow_id: str,
    field_name: str,
    q: str = Query("", description="Optional search filter (case-insensitive substring)"),
    depends_value: Optional[str] = Query(None, description="Current value of the depends_on parent field"),
    context_json: Optional[str] = Query(None, description="Optional JSON object of current form input values"),
    env: Optional[str] = Query(None, description="Target environment"),
    x_valiant_env: Optional[str] = Header(None, alias="X-Valiant-Env"),
):
    """
    Resolve dynamic or static dropdown options for a workflow input field.

    Resolution order:
    1. Workflow's ``options_resolver`` method (sync or async)
    2. Shared ``ConfigStore`` via ``options_source`` (with ``depends_value`` cascading support)
    3. Static ``InputField.options``
    """
    registry.discover()
    wf_cls = registry.get(workflow_id)
    if wf_cls is None:
        raise HTTPException(status_code=404, detail=f"Workflow '{workflow_id}' not found")

    instance = wf_cls() if isinstance(wf_cls, type) else wf_cls
    target_field = next((f for f in instance.inputs() if f.name == field_name), None)
    if target_field is None:
        raise HTTPException(status_code=404, detail=f"Input field '{field_name}' not found on '{workflow_id}'")

    effective_env = (env or x_valiant_env or "dev").strip().lower()
    form_values: Dict[str, Any] = {}
    if context_json:
        try:
            parsed = json.loads(context_json)
            if isinstance(parsed, dict):
                form_values = parsed
        except Exception:
            pass

    if depends_value is None and target_field.depends_on and target_field.depends_on in form_values:
        raw_dep = form_values.get(target_field.depends_on)
        depends_value = str(raw_dep) if raw_dep is not None else None

    raw_options: Any = []
    if target_field.options_resolver:
        resolver_fn = getattr(instance, target_field.options_resolver, None)
        if resolver_fn is None or not callable(resolver_fn):
            raise HTTPException(
                status_code=500,
                detail=f"Resolver '{target_field.options_resolver}' not found on '{workflow_id}'",
            )
        sig = inspect.signature(resolver_fn)
        call_kwargs: Dict[str, Any] = {}
        for pname in sig.parameters:
            if pname == "env":
                call_kwargs["env"] = effective_env
            elif pname in ("q", "query", "search"):
                call_kwargs[pname] = q
            elif pname in ("depends_value", "parent_value"):
                call_kwargs[pname] = depends_value
            elif pname in ("values", "inputs", "form_values"):
                call_kwargs[pname] = form_values
            elif pname in form_values:
                call_kwargs[pname] = form_values[pname]
        raw_options = resolver_fn(**call_kwargs)
        if inspect.isawaitable(raw_options):
            raw_options = await raw_options
    elif target_field.options_source:
        raw_options = ConfigStore.resolve_options(
            target_field.options_source,
            depends_value=depends_value,
            env=effective_env,
        )
    else:
        raw_options = target_field.options or []

    items = normalize_option_items(raw_options)
    query_lower = q.strip().lower()
    if query_lower:
        items = [
            item for item in items
            if query_lower in item["label"].lower() or query_lower in item["value"].lower()
        ]

    return {
        "success": True,
        "field": field_name,
        "count": len(items),
        "data": items,
    }
