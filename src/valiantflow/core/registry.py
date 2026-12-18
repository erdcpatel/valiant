"""
Workflow Registry with automatic file discovery.
"""
import os
import sys
import importlib
import inspect
import re
from pathlib import Path
from typing import Dict, Any, Optional, List, Type
from .workflow import Workflow, get_global_registry
from .models import InputField


PACKAGE_TEMPLATES_DIR = (Path(__file__).resolve().parent.parent / "templates").resolve()


def _derive_workflow_id(cls_or_obj: Any, file_stem: str) -> str:
    """
    Safely derive a unique workflow identifier:
    1. If workflow_id is explicitly specified and not default base 'workflow', use it.
    2. Else if name is specified and not 'Base Workflow', convert name to snake_case.
    3. Else fallback to clean class name or file stem.
    """
    raw_id = getattr(cls_or_obj, "workflow_id", None)
    if raw_id and raw_id != "workflow":
        return str(raw_id)

    raw_name = getattr(cls_or_obj, "name", None)
    if raw_name and raw_name != "Base Workflow":
        clean_name = re.sub(r"[^a-zA-Z0-9_]+", "_", str(raw_name).strip()).lower().strip("_")
        if clean_name and clean_name != "workflow":
            return clean_name

    cls_name = cls_or_obj.__name__ if isinstance(cls_or_obj, type) else cls_or_obj.__class__.__name__
    if cls_name and cls_name not in ("Workflow", "FunctionalWorkflow"):
        clean_cls = re.sub(r"(?<!^)(?=[A-Z])", "_", cls_name).lower()
        clean_cls = re.sub(r"_workflow$", "", clean_cls).strip("_")
        if clean_cls:
            return clean_cls

    return file_stem.lower()


def is_package_template(file_path: Path) -> bool:
    """Determine whether a file is an internal template shipped with the package."""
    try:
        res = file_path.resolve()
        if not res.is_relative_to(PACKAGE_TEMPLATES_DIR):
            return False
        cwd_res = Path.cwd().resolve()
        if not res.is_relative_to(cwd_res):
            return True
        # In repo development mode, only files located directly inside PACKAGE_TEMPLATES_DIR are default templates
        return res.parent.resolve() == PACKAGE_TEMPLATES_DIR
    except Exception:
        return False


class WorkflowRegistry:
    """Central registry and discovery engine for Valiant workflows."""

    def __init__(self):
        self._workflows: Dict[str, Type[Workflow]] = {}
        self._default_workflow_ids: set = set()

    def register(self, name: str, workflow_cls: Type[Workflow], is_default: bool = False) -> None:
        self._workflows[name] = workflow_cls
        if is_default:
            self._default_workflow_ids.add(name)

    def get(self, name: str) -> Optional[Type[Workflow]]:
        # Sync with global decorator registry
        for k, v in get_global_registry().items():
            if k not in self._workflows:
                self._workflows[k] = v
        return self._workflows.get(name)

    def list_workflows(self, include_defaults: bool = True) -> Dict[str, Dict[str, Any]]:
        """Return metadata for all registered workflows."""
        for k, v in get_global_registry().items():
            if k not in self._workflows:
                self._workflows[k] = v

        result = {}
        for name, cls in self._workflows.items():
            instance = cls() if isinstance(cls, type) else cls

            # Check explicit declaration on class or instance
            explicit_default = getattr(cls, "is_default", None)
            if explicit_default is None:
                explicit_default = getattr(instance, "is_default", None)

            if explicit_default is not None:
                is_default = bool(explicit_default)
            else:
                is_default = (name in self._default_workflow_ids)

            if not include_defaults and is_default:
                continue

            steps = instance.get_steps()
            inputs = instance.inputs()
            result[name] = {
                "id": name,
                "name": getattr(cls, "name", name),
                "description": getattr(cls, "description", ""),
                "version": getattr(cls, "version", "1.0.0"),
                "author": getattr(cls, "author", None),
                "tags": getattr(cls, "tags", []),
                "is_default": is_default,
                "step_count": len(steps),
                "steps": [
                    {
                        "name": cfg.name,
                        "order": cfg.order,
                        "description": cfg.description,
                        "requires": cfg.requires,
                        "tags": cfg.tags,
                        "parallel_group": cfg.parallel_group,
                        "condition": cfg.condition,
                        "requires_approval": getattr(cfg, "requires_approval", False),
                        "approval_prompt": getattr(cfg, "approval_prompt", None),
                        "approval_roles": getattr(cfg, "approval_roles", []),
                    }
                    for cfg, _ in steps
                ],
                "inputs": [f.model_dump() for f in inputs],
                "profiles": instance.get_profiles()
            }
        return result

    def discover(self, search_dirs: Optional[List[str]] = None) -> None:
        """Scan directories and import Python modules to find workflows."""
        if search_dirs is None:
            candidate_dirs = []

            # 1. Environment variable: VALIANT_WORKFLOWS_DIR (supports colon, semicolon, or comma separated paths)
            env_dir = os.environ.get("VALIANT_WORKFLOWS_DIR")
            if env_dir:
                for d in re.split(r"[,;:]", env_dir):
                    d = d.strip()
                    if d:
                        candidate_dirs.append(d)

            # 2. Standard user project directories (relative to current working directory)
            cwd = Path.cwd().resolve()
            standard_dirs = [
                cwd / "workflows",
                cwd / "src" / "workflows",
                cwd / "app" / "workflows",
                cwd / "flows",
                cwd / "pipelines",
                cwd / "workflow",
            ]
            for sd in standard_dirs:
                if sd.is_dir():
                    candidate_dirs.append(str(sd))

            # 3. Built-in platform package templates (only if not explicitly hidden via VALIANT_HIDE_DEFAULTS)
            hide_defaults_env = os.environ.get("VALIANT_HIDE_DEFAULTS", "0").lower() in ("1", "true", "yes")
            if not hide_defaults_env and PACKAGE_TEMPLATES_DIR.is_dir():
                candidate_dirs.append(str(PACKAGE_TEMPLATES_DIR))

            search_dirs = []
            for cd in candidate_dirs:
                p = Path(cd)
                if cd not in search_dirs and (p.is_dir() or (p.is_file() and p.suffix == ".py")):
                    search_dirs.append(cd)

        for d in search_dirs:
            p = Path(d)
            if not p.exists():
                continue

            # Support single Python files, multi-file workflow packages (folder/workflow.py),
            # or recursive directory scanning of single-file workflows.
            ignored_dirs = (
                ".venv",
                "venv",
                "node_modules",
                "__pycache__",
                ".git",
                ".pytest_cache",
                "shared",
                "common",
                "_shared",
                "lib",
                "helpers",
            )
            files_to_load = []
            package_roots: List[Path] = []
            if p.is_file() and p.suffix == ".py":
                files_to_load = [p]
            elif p.is_dir():
                resolved_root = p.resolve()
                # Detect package-style workflow folders containing workflow.py
                for wf_entry in resolved_root.rglob("workflow.py"):
                    rel_parts = wf_entry.relative_to(resolved_root).parts
                    if any(ign in rel_parts[:-1] for ign in ignored_dirs):
                        continue
                    if wf_entry.parent != resolved_root:
                        package_roots.append(wf_entry.parent)
                        files_to_load.append(wf_entry)

                for py_path in resolved_root.rglob("*.py"):
                    rel_parts = py_path.relative_to(resolved_root).parts
                    if any(ign in rel_parts[:-1] for ign in ignored_dirs):
                        continue
                    if py_path.name.startswith((".", "_")):
                        continue
                    # Skip helper modules inside a package-style workflow folder (only load workflow.py)
                    if any(py_path.resolve().is_relative_to(pkg_root) for pkg_root in package_roots):
                        continue
                    files_to_load.append(py_path)

            if not files_to_load:
                continue

            dir_for_sys_path = p.parent if p.is_file() else p
            for sys_candidate in (dir_for_sys_path, dir_for_sys_path.parent):
                resolved_candidate = str(sys_candidate.resolve())
                if resolved_candidate not in sys.path:
                    sys.path.insert(0, resolved_candidate)

            for file_path in files_to_load:
                if file_path.name.startswith("__"):
                    continue

                is_default_file = is_package_template(file_path)
                is_pkg_member = (
                    p.is_dir()
                    and not is_default_file
                    and (
                        (file_path.parent / "__init__.py").exists()
                        or file_path.parent in package_roots
                    )
                )
                if is_pkg_member:
                    rel_no_ext = file_path.resolve().relative_to(p.resolve()).with_suffix("")
                    module_name = ".".join(rel_no_ext.parts)
                    # Ensure parent package(s) exist in sys.modules for relative imports
                    pkg_parts = rel_no_ext.parts[:-1]
                    for idx in range(1, len(pkg_parts) + 1):
                        pkg_name = ".".join(pkg_parts[:idx])
                        if pkg_name not in sys.modules:
                            pkg_dir = p.resolve().joinpath(*pkg_parts[:idx])
                            init_file = pkg_dir / "__init__.py"
                            pkg_spec = importlib.util.spec_from_file_location(
                                pkg_name,
                                str(init_file) if init_file.exists() else None,
                                submodule_search_locations=[str(pkg_dir)],
                            )
                            if pkg_spec:
                                pkg_mod = importlib.util.module_from_spec(pkg_spec)
                                sys.modules[pkg_name] = pkg_mod
                                if pkg_spec.loader and init_file.exists():
                                    pkg_spec.loader.exec_module(pkg_mod)
                else:
                    module_name = f"valiant_discovered_{abs(hash(str(file_path.resolve())))}_{file_path.stem}"

                fallback_stem = (
                    file_path.parent.name
                    if file_path.name == "workflow.py" and p.is_dir() and file_path.parent != p.resolve()
                    else file_path.stem
                )
                try:
                    spec = importlib.util.spec_from_file_location(module_name, str(file_path))
                    if spec and spec.loader:
                        mod = importlib.util.module_from_spec(spec)
                        sys.modules[module_name] = mod
                        spec.loader.exec_module(mod)

                        for _, obj in inspect.getmembers(mod, inspect.isclass):
                            if issubclass(obj, Workflow) and obj is not Workflow:
                                wf_id = _derive_workflow_id(obj, fallback_stem)
                                self._workflows[wf_id] = obj
                                if is_default_file:
                                    self._default_workflow_ids.add(wf_id)

                        # Also discover top-level functional Workflow instances
                        for _, obj in inspect.getmembers(mod):
                            if isinstance(obj, Workflow) and not isinstance(obj, type):
                                wf_id = _derive_workflow_id(obj, fallback_stem)
                                if wf_id:
                                    self._workflows[wf_id] = obj
                                    if is_default_file:
                                        self._default_workflow_ids.add(wf_id)
                except Exception as e:
                    print(f"[Registry Discovery Error] {file_path.name}: {e}")

        # Also pull from global registry
        for k, v in get_global_registry().items():
            if k not in self._workflows:
                self._workflows[k] = v

    def get_instance(self, name: str) -> Optional[Workflow]:
        """Retrieve a ready-to-run instance of a workflow by name."""
        wf = self.get(name)
        if wf is None:
            return None
        if isinstance(wf, type):
            return wf()
        return wf


# Singleton instance
registry = WorkflowRegistry()
