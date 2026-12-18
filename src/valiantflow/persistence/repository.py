"""
Repository protocol for workflow run persistence.

Isolates domain/API layers from the underlying SQLite storage engine so
alternative backends (e.g. PostgreSQL) can be plugged in without touching core.
"""
from typing import Any, Dict, List, Optional, Protocol, runtime_checkable

from . import database as _db


@runtime_checkable
class RunRepository(Protocol):
    """Abstract persistence interface for workflow runs."""

    def init(self, env: Optional[str] = None) -> None: ...
    def save_initial_run(self, run_data: Dict[str, Any], env: str = "dev") -> None: ...
    def save_run(self, run_data: Dict[str, Any], env: str = "dev") -> None: ...
    def get_run(self, run_id: str, env: str = "dev") -> Optional[Dict[str, Any]]: ...
    def list_runs(
        self,
        limit: int = 50,
        workflow_name: Optional[str] = None,
        status: Optional[str] = None,
        env: str = "dev",
    ) -> List[Dict[str, Any]]: ...
    def delete_run(self, run_id: str, env: str = "dev") -> bool: ...


class SQLiteRunRepository:
    """Default environment-partitioned SQLite implementation of ``RunRepository``."""

    def init(self, env: Optional[str] = None) -> None:
        _db.init_db(env=env)

    def save_initial_run(self, run_data: Dict[str, Any], env: str = "dev") -> None:
        _db.save_initial_run_record(run_data, env=env)

    def save_run(self, run_data: Dict[str, Any], env: str = "dev") -> None:
        _db.save_run_result(run_data, env=env)

    def get_run(self, run_id: str, env: str = "dev") -> Optional[Dict[str, Any]]:
        return _db.get_run_by_id(run_id, env=env)

    def list_runs(
        self,
        limit: int = 50,
        workflow_name: Optional[str] = None,
        status: Optional[str] = None,
        env: str = "dev",
    ) -> List[Dict[str, Any]]:
        return _db.get_recent_runs(
            limit=limit,
            workflow_name=workflow_name,
            status=status,
            env=env,
        )

    def delete_run(self, run_id: str, env: str = "dev") -> bool:
        return _db.delete_run_by_id(run_id, env=env)


default_run_repository: RunRepository = SQLiteRunRepository()
