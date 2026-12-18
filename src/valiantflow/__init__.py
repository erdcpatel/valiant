"""
ValiantFlow — Developer-first Python Workflow Automation & Orchestration Platform.
"""
from importlib import import_module
from typing import Any, Dict, Tuple

__version__ = "0.1.0"

from .core.models import (
    InputType,
    InputField,
    StepPriority,
    StepStatus,
    StepConfig,
    StepResult,
    WorkflowStatus,
    WorkflowResult,
    RunEvent,
    RunEventType,
)
from .core.context import WorkflowContext
from .core.workflow import Workflow, FunctionalWorkflow, step, workflow
from .core.runner import WorkflowRunner
from .core.registry import registry, WorkflowRegistry

_LAZY_EXPORTS: Dict[str, Tuple[str, str]] = {
    "ConfigStore": ("valiantflow.core.config_store", "ConfigStore"),
    "GitHelper": ("valiantflow.tools.git", "GitHelper"),
    "MavenHelper": ("valiantflow.tools.maven", "MavenHelper"),
    "DockerHelper": ("valiantflow.tools.docker", "DockerHelper"),
    "BrowserHelper": ("valiantflow.tools.browser", "BrowserHelper"),
    "CredentialHelper": ("valiantflow.tools.credentials", "CredentialHelper"),
    "create_valiant_app": ("valiantflow.api.app", "create_valiant_app"),
    "mount_valiant": ("valiantflow.api.app", "mount_valiant"),
}


def __getattr__(name: str) -> Any:
    """Lazily import heavy tool helpers and web integration utilities (PEP 562)."""
    target = _LAZY_EXPORTS.get(name)
    if target is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    module_path, attr_name = target
    module = import_module(module_path)
    value = getattr(module, attr_name)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted(set(__all__) | set(globals().keys()))


__all__ = [
    "__version__",
    "InputType",
    "InputField",
    "StepPriority",
    "StepStatus",
    "StepConfig",
    "StepResult",
    "WorkflowStatus",
    "WorkflowResult",
    "RunEvent",
    "RunEventType",
    "WorkflowContext",
    "Workflow",
    "FunctionalWorkflow",
    "step",
    "workflow",
    "WorkflowRunner",
    "registry",
    "WorkflowRegistry",
    "ConfigStore",
    "GitHelper",
    "MavenHelper",
    "DockerHelper",
    "BrowserHelper",
    "CredentialHelper",
    "create_valiant_app",
    "mount_valiant",
]
