"""Reporting, tabular Polars artifacts, and run comparison."""
from .comparator import compare_runs_data
from .report import generate_run_html_report
from .tabular import (
    export_tabular_artifact,
    is_polars_dataframe,
    load_tabular_artifact,
    query_tabular_artifact,
    save_tabular_artifact,
    to_tabular_payload,
)

__all__ = [
    "compare_runs_data",
    "generate_run_html_report",
    "export_tabular_artifact",
    "is_polars_dataframe",
    "load_tabular_artifact",
    "query_tabular_artifact",
    "save_tabular_artifact",
    "to_tabular_payload",
]
