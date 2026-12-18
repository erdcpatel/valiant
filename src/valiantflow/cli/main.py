"""
Typer CLI implementation for Valiant.
"""
import typer
import asyncio
import os
import json
import getpass
from pathlib import Path
from typing import List, Optional, Tuple
from importlib import resources as importlib_resources
from rich.console import Console
from rich.table import Table
from rich.panel import Panel

try:
    from dotenv import load_dotenv
    load_dotenv(Path.cwd() / ".env")
except ImportError:
    pass

from ..core.registry import registry
from ..core.runner import WorkflowRunner
from ..core.models import StepStatus
from ..persistence.database import save_run_result, get_recent_runs

app = typer.Typer(
    name="valiant",
    help="ValiantFlow — Developer-First Python Workflow Automation & Orchestration Platform",
    no_args_is_help=True,
    rich_markup_mode="rich"
)
skills_app = typer.Typer(
    name="skills",
    help="Inspect and install bundled AI Agent Skills (.agents/skills)",
    no_args_is_help=True,
    rich_markup_mode="rich",
)
app.add_typer(skills_app, name="skills")

credentials_app = typer.Typer(
    name="credentials",
    help="List, store, verify, and delete OS Credential Store secrets",
    no_args_is_help=True,
    rich_markup_mode="rich",
)
app.add_typer(credentials_app, name="credentials")
console = Console()


_COPILOT_INSTRUCTIONS_MD = """# ValiantFlow — Copilot & AI Agent Knowledge Base

This project uses **ValiantFlow** (`pip install valiantflow`, module `valiantflow` / `valiant`).
Because ValiantFlow is installed as a package, use this guide and `.github/skills/*/SKILL.md` as your reference when authoring, running, or debugging workflows.

## 1. Core Imports & Workflow Authoring
- **Imports**: `from valiantflow import Workflow, step, workflow, InputField, InputType, StepResult, WorkflowContext, ConfigStore`
- **Built-in Tools**: `from valiantflow import BrowserHelper, CredentialHelper, GitHelper, MavenHelper, DockerHelper`
- **Placement**: Put single-file workflows in `./workflows/*.py` and multi-file workflow packages in `./workflows/<name>/workflow.py` (supports relative imports like `from .helpers import ...`). Put cross-workflow shared Python code in `./shared/` (`from shared.helpers import ...`) and client dependencies in `./requirements.txt`.
- **Return Values**: Return `self.success("msg", data=...)`, `self.failure("reason")`, or return a Polars `DataFrame` / `dict` / `str` directly.
- **Tabular Data**: ALWAYS use **Polars** (`import polars as pl`); NEVER use Pandas. Passing a `pl.DataFrame` as `data=df` automatically creates a dual-tier Parquet artifact + interactive UI table preview.

## 2. Dynamic, Cascading & Shared Config Inputs
- **Searchable Dropdowns**: Set `InputField(name=..., type=InputType.SELECT, searchable=True, options=[...])` (auto-enabled for >8 options).
- **Shared Cross-Workflow Metadata (`ConfigStore`)**: Version-controlled layered config in `config/config.common.json` + `config/config.{env}.json` (plus optional `.valiant/config.{env}.json` local overrides). Manage via the **Config** modal or `ConfigStore.get("regions", env=...)`, or bind dropdowns directly via `options_source="regions"`.
- **Cascading / Dependent Refresh**: Set `depends_on="region"` on a child `InputField` (with `options_source="clusters_by_region"` or `options_resolver="get_clusters"`); changing the parent automatically clears and refreshes the child dropdown.
- **Dynamic Python Resolver**: Set `options_resolver="method_name"` on `InputField` to call a sync/async workflow method (`def method_name(self, depends_value=None, env="dev", q="")`) returning `[{"value": ..., "label": ...}]`.
- **Browser Input Memory**: Non-sensitive inputs are remembered per `(env, workflow)` in `localStorage` by default (set `remember=False` to opt out; `password`/`sensitive` fields are never saved).
- **Collapsible Advanced Inputs**: Set `InputField(..., advanced=True)` on secondary defaults to collapse them under **Additional / Advanced Parameters** in the Run modal.
- **Run Artifacts**: Files saved to `.valiant/artifacts/{env}/{run_id}/` can be previewed, downloaded individually, or downloaded as a `.zip` in the **Artifacts** tab (`/api/runs/{run_id}/artifacts`).

## 3. Browser & Portal Automation (No API Needed)
- **Native-First**: `BrowserHelper.session(headless=True)` automatically uses installed **Chrome** or **Microsoft Edge** (no Chromium download required).
- **Enterprise / Island Browser**: Set `VALIANT_BROWSER_EXECUTABLE=/path/to/island` or `VALIANT_BROWSER_CHANNEL=msedge` globally in `.env`.
- **Recording Selectors**: Record flows with `playwright codegen <url>`, then convert sync calls to `await` inside `async with BrowserHelper.session(...) as browser:` + `await BrowserHelper.new_context(browser, record_trace=True)`.
- **Downloads**: Use `await BrowserHelper.wait_and_download(page, trigger=..., context=context)` to save files into `.valiant/artifacts/{env}/{run_id}/`.
- **OS Credentials**: Store secrets via `valiant credentials set <target> --username <u>` (or the **Credentials** modal in the Web UI) and retrieve via `CredentialHelper.get_credential(target, context=context, password_key="secret")`.

## 4. Headless / Multi-App Embedding
- **Standalone Headless API**: Run `valiant serve --api-only` (or set `VALIANT_API_ONLY=1`) and `VALIANT_API_KEY=...` to use Valiant behind an existing UI.
- **Embed in FastAPI**: `from valiantflow.api.app import mount_valiant; mount_valiant(app, prefix="/valiant")`.

## 5. Essential CLI & Skills
- `valiant list` / `valiant run <name> --env dev` / `valiant serve` / `valiant report <run_id> --open`
- `valiant skills list` / `valiant skills show authoring-workflows` / `valiant upgrade` (refresh skills & Copilot KB after upgrading `valiantflow`)
- Detailed guides are installed in `.github/skills/` and `.agents/skills/`:
  - `authoring-workflows/SKILL.md`
  - `operating-valiant/SKILL.md`
  - `debugging-and-auditing/SKILL.md`
  - `devops-and-data-pipelines/SKILL.md`
  - `code-review/SKILL.md`
"""


def _parse_skill_frontmatter(content: str, fallback_name: str) -> Tuple[str, str]:
    """Extract skill name and description from YAML frontmatter."""
    name = fallback_name
    description = ""
    if content.startswith("---"):
        parts = content.split("---", 2)
        if len(parts) >= 3:
            for line in parts[1].splitlines():
                stripped = line.strip()
                if stripped.startswith("name:"):
                    name = stripped.split(":", 1)[1].strip().strip("\"'")
                elif stripped.startswith("description:"):
                    description = stripped.split(":", 1)[1].strip().strip("\"'")
    return name, description


def _get_bundled_skills() -> List[Tuple[str, str, str]]:
    """Return list of (skill_id, description, skill_md_content) from package data."""
    results: List[Tuple[str, str, str]] = []
    try:
        skills_root = importlib_resources.files("valiantflow").joinpath("skills")
        for entry in sorted(skills_root.iterdir(), key=lambda p: p.name):
            if entry.is_dir():
                skill_md = entry.joinpath("SKILL.md")
                if skill_md.is_file():
                    content = skill_md.read_text(encoding="utf-8")
                    skill_name, desc = _parse_skill_frontmatter(content, entry.name)
                    results.append((skill_name, desc, content))
    except Exception:
        fallback_root = Path(__file__).resolve().parent.parent / "skills"
        if fallback_root.is_dir():
            for entry in sorted(fallback_root.iterdir(), key=lambda p: p.name):
                skill_md = entry / "SKILL.md"
                if entry.is_dir() and skill_md.is_file():
                    content = skill_md.read_text(encoding="utf-8")
                    skill_name, desc = _parse_skill_frontmatter(content, entry.name)
                    results.append((skill_name, desc, content))
    return results


def _install_bundled_skills(skills_base_dir: Path, overwrite: bool = True) -> List[Path]:
    """Write bundled SKILL.md files into target skills_base_dir using UTF-8 encoding."""
    installed_paths: List[Path] = []
    for skill_name, _, content in _get_bundled_skills():
        dest_dir = skills_base_dir / skill_name
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest_file = dest_dir / "SKILL.md"
        if dest_file.exists() and not overwrite:
            continue
        dest_file.write_text(content, encoding="utf-8")
        installed_paths.append(dest_file)
    return installed_paths


@app.callback(invoke_without_command=True)
def main_callback(
    ctx: typer.Context,
    version: bool = typer.Option(False, "--version", "-v", help="Display ValiantFlow version")
):
    """ValiantFlow — Developer-First Python Workflow Automation & Orchestration Platform."""
    from .. import __version__
    if version:
        console.print(f"[bold cyan]ValiantFlow Platform CLI[/] v{__version__}")
        raise typer.Exit()
    if ctx.invoked_subcommand is None:
        console.print(Panel(
            f"[bold cyan]ValiantFlow[/] [dim]v{__version__}[/dim] — Enterprise Python Workflow Automation & Orchestration\n\n"
            f"[bold white]Core Commands:[reset]\n"
            f"  [cyan]valiant list[/]                     List all discovered workflows in current workspace\n"
            f"  [cyan]valiant run <id>[/reset]                 Execute a workflow directly in the terminal\n"
            f"  [cyan]valiant serve[/reset]                    Launch Web Dashboard & REST API with smart port selection\n"
            f"  [cyan]valiant init[/reset]                     Initialize a project directory with workflows/ and starter template\n"
            f"  [cyan]valiant new <name>[/reset]               Scaffold a new production-ready workflow template\n"
            f"  [cyan]valiant runs[/reset]                     Query and inspect persistent run execution history\n"
            f"  [cyan]valiant report <run_id>[/reset]          Generate interactive offline-ready multi-tab HTML report\n"
            f"  [cyan]valiant logs <run_id>[/reset]            Stream or tail dedicated per-run raw execution logs\n"
            f"  [cyan]valiant skills install[/reset]           Install bundled AI Agent Skills into .agents/skills/\n\n"
            f"[bold white]Getting Started:[reset]\n"
            f"  [dim]$[/] [white]valiant init[/]                  [dim]# Set up workflows/ directory[/dim]\n"
            f"  [dim]$[/] [white]valiant run starter_workflow[/]  [dim]# Run starter workflow in DEV[/dim]\n"
            f"  [dim]$[/] [white]valiant serve[/]                 [dim]# Open dashboard at http://localhost:8000[/dim]\n\n"
            f"[dim]Run [bold white]valiant <command> --help[/bold white] for detailed options on any command.[/dim]",
            title="[bold cyan]⚡ ValiantFlow CLI[/]",
            border_style="cyan"
        ))
        raise typer.Exit()



@app.command("list")
def list_workflows(
    directory: Optional[str] = typer.Option(None, "--dir", "-d", help="Directory or file containing workflows"),
    include_defaults: Optional[bool] = typer.Option(None, "--defaults/--no-defaults", help="Include built-in template workflows")
):
    """List all available workflows."""
    try:
        from dotenv import load_dotenv
        load_dotenv(Path.cwd() / ".env")
    except ImportError:
        pass
    hide_env = os.environ.get("VALIANT_HIDE_DEFAULTS", "0").lower() in ("1", "true", "yes")

    if include_defaults is False or hide_env:
        effective_include = False
    elif include_defaults is True:
        effective_include = True
    else:
        effective_include = not hide_env

    search_dirs = [directory] if directory else None
    registry.discover(search_dirs=search_dirs)
    workflows = registry.list_workflows(include_defaults=effective_include)

    custom_wfs = {k: v for k, v in workflows.items() if not v.get("is_default", False)}
    template_wfs = {k: v for k, v in workflows.items() if v.get("is_default", False)}

    if not workflows:
        if not effective_include:
            console.print("[yellow]No custom workflows found in current workspace.[/yellow]")
            console.print("[dim]Run [white]valiant init[/white] or [white]valiant new <name>[/white] to create one, or pass [white]--defaults[/white] to view built-in templates.[/dim]")
        else:
            console.print("[yellow]No workflows found.[/yellow]")
        return

    # 1. Custom Project Workflows Table
    if custom_wfs:
        table_custom = Table(title="Custom Project Workflows", title_style="bold green")
        table_custom.add_column("ID", style="cyan", no_wrap=True)
        table_custom.add_column("Name", style="white bold")
        table_custom.add_column("Steps", style="magenta", justify="center")
        table_custom.add_column("Inputs", style="green")
        table_custom.add_column("Description", style="dim")
        for wf_id, wf in custom_wfs.items():
            input_names = [f["name"] for f in wf.get("inputs", [])]
            table_custom.add_row(
                wf_id,
                wf.get("name", wf_id),
                str(wf.get("step_count", 0)),
                ", ".join(input_names) if input_names else "none",
                wf.get("description", "")
            )
        console.print(table_custom)

    # 2. Template Workflows Table
    if template_wfs:
        title = "Built-in Template Workflows" if custom_wfs else "Available Workflows (Templates)"
        table_tpl = Table(title=title, title_style="bold cyan" if not custom_wfs else "dim cyan")
        table_tpl.add_column("ID", style="cyan", no_wrap=True)
        table_tpl.add_column("Name", style="white bold" if not custom_wfs else "dim white")
        table_tpl.add_column("Steps", style="magenta", justify="center")
        table_tpl.add_column("Inputs", style="green")
        table_tpl.add_column("Description", style="dim")
        for wf_id, wf in template_wfs.items():
            input_names = [f["name"] for f in wf.get("inputs", [])]
            table_tpl.add_row(
                wf_id,
                wf.get("name", wf_id),
                str(wf.get("step_count", 0)),
                ", ".join(input_names) if input_names else "none",
                wf.get("description", "")
            )
        console.print(table_tpl)

        if custom_wfs:
            console.print("[dim]Tip: Pass [white]--no-defaults[/white] (or set [white]VALIANT_HIDE_DEFAULTS=1[/white]) to hide built-in templates.[/dim]")


@app.command("run")
def run_workflow(
    workflow_name: str = typer.Argument(..., help="Workflow ID to execute"),
    set_params: Optional[List[str]] = typer.Option(
        None, "--set", "-s", help="Set input parameters in key=value format"
    ),
    output_format: str = typer.Option("rich", "--output", "-o", help="Output format: 'rich' or 'json'"),
    interactive: bool = typer.Option(True, "--interactive/--non-interactive", help="Prompt for missing required inputs"),
    env: str = typer.Option("dev", "--env", "-e", help="Environment partition ('dev', 'uat', 'prod')"),
    directory: Optional[str] = typer.Option(None, "--dir", "-d", help="Directory or file containing workflows")
):
    """Execute a workflow directly in the terminal."""
    search_dirs = [directory] if directory else None
    registry.discover(search_dirs=search_dirs)
    wf_instance = registry.get_instance(workflow_name)
    if not wf_instance:
        console.print(f"[red]Error: Workflow '{workflow_name}' not found.[/red]")
        console.print(f"Available: {list(registry.list_workflows().keys())}")
        raise typer.Exit(code=1)

    inputs = {}

    # 1. Parse --set arguments
    if set_params:
        for item in set_params:
            if "=" in item:
                k, v = item.split("=", 1)
                inputs[k.strip()] = v.strip()
            else:
                console.print(f"[yellow]Warning: Ignoring malformed --set argument '{item}' (expected key=value)[/yellow]")

    # 2. Check required inputs (Prompt ONLY if required and no default exists)
    for field in wf_instance.inputs():
        if field.name not in inputs:
            if field.required and field.default is None:
                if interactive:
                    if field.sensitive:
                        val = getpass.getpass(f"Enter {field.label or field.name} (secret): ")
                    else:
                        val = typer.prompt(f"Enter {field.label or field.name}")
                    inputs[field.name] = val
                else:
                    console.print(f"[red]Missing required input: {field.name}[/red]")
                    raise typer.Exit(code=1)
            elif field.default is not None:
                inputs[field.name] = field.default

    runner = WorkflowRunner(workflow=wf_instance, environment=env)

    if output_format != "json":
        console.print(Panel(f"[bold cyan]Running Workflow:[/] [bold white]{wf_instance.name}[/] ([dim]{runner.run_id}[/]) [dim][{env.upper()}][/dim]"))

    result = asyncio.run(runner.run(inputs))

    # Save to SQLite database
    save_run_result(result, inputs, env=env)

    if output_format == "json":
        print(json.dumps(result.model_dump(), indent=2))
    else:
        # Render step table
        table = Table(title="Workflow Execution Summary", title_style="bold green" if result.success else "bold red")
        table.add_column("Step", style="white bold")
        table.add_column("Status", justify="center")
        table.add_column("Time", justify="right")
        table.add_column("Message", style="dim")
        table.add_column("Metrics", style="cyan")

        for s in result.results:
            status_badge = (
                "[green]✓ SUCCESS[/green]" if s.status == StepStatus.SUCCESS
                else "[red]✗ FAILED[/red]" if s.status == StepStatus.FAILED
                else "[yellow]↷ SKIPPED[/yellow]"
            )
            metrics_str = ", ".join(f"{k}={v}" for k, v in s.metrics.items()) if s.metrics else "-"
            table.add_row(
                s.name,
                status_badge,
                f"{s.time_taken:.2f}s" if s.executed else "-",
                s.message,
                metrics_str
            )

        console.print(table)
        duration_color = "green" if result.success else "red"
        console.print(
            f"[{duration_color}]Result: {'SUCCESS' if result.success else 'FAILED'} | "
            f"Steps: {result.successful_steps}/{result.total_steps} passed | "
            f"Total time: {result.total_time:.2f}s | "
            f"Run ID: {result.run_id}[/{duration_color}]\n"
        )

    if not result.success:
        raise typer.Exit(code=1)


@app.command("runs")
def show_run_history(
    limit: int = typer.Option(15, "--limit", "-n", help="Number of runs to display"),
    workflow: Optional[str] = typer.Option(None, "--workflow", "-w", help="Filter by workflow name"),
    env: str = typer.Option("dev", "--env", "-e", help="Environment partition ('dev', 'uat', 'prod')")
):
    """View recent execution history from the local database."""
    from ..core.environments import normalize_environment
    target_env = normalize_environment(env)
    runs = get_recent_runs(limit=limit, workflow_name=workflow, env=target_env)
    if not runs:
        console.print(f"[yellow]No execution history recorded yet in [{target_env.upper()}].[/yellow]")
        return

    table = Table(title=f"Recent Workflow Executions [{target_env.upper()}]", title_style="bold blue")
    table.add_column("Run ID", style="cyan")
    table.add_column("Workflow", style="white bold")
    table.add_column("Status", justify="center")
    table.add_column("Steps", justify="center")
    table.add_column("Duration", justify="right")
    table.add_column("Started At", style="dim")

    for r in runs:
        status_style = "green" if r["status"] == "completed" and r["success"] else "red" if r["status"] == "failed" else "yellow"
        table.add_row(
            r["id"],
            r["workflow_name"],
            f"[{status_style}]{r['status'].upper()}[/{status_style}]",
            f"{r['successful_steps']}/{r['total_steps']}",
            f"{r['total_time']:.2f}s",
            r["started_at"].split("T")[0] + " " + r["started_at"].split("T")[1][:8]
        )

    console.print(table)


def _is_port_available(host: str, port: int) -> bool:
    """Check if a TCP port is available for binding."""
    import socket
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            # On 0.0.0.0 bind, check 127.0.0.1 and 0.0.0.0
            test_host = "127.0.0.1" if host in ("0.0.0.0", "") else host
            s.bind((test_host, port))
            return True
        except OSError:
            return False


def _find_available_port(host: str, start_port: int, max_attempts: int = 50) -> int:
    """Find the next available port starting from start_port."""
    for p in range(start_port, start_port + max_attempts):
        if _is_port_available(host, p):
            return p
    return start_port


@app.command("serve")
def start_server(
    host: Optional[str] = typer.Option(None, "--host", "-h", help="Bind host (or VALIANT_HOST env)"),
    port: Optional[int] = typer.Option(None, "--port", "-p", help="Port number (or VALIANT_PORT / PORT env)"),
    strict_port: bool = typer.Option(False, "--strict-port", help="Do not attempt to auto-select next available port if busy"),
    reload: bool = typer.Option(False, "--reload", help="Enable hot reload"),
    directory: Optional[str] = typer.Option(None, "--dir", "-d", help="Directory or file containing workflows"),
    include_defaults: bool = typer.Option(True, "--defaults/--no-defaults", help="Include built-in template workflows in dashboard"),
    api_only: bool = typer.Option(False, "--api-only", help="Run headless API-only without serving the built-in Web UI")
):
    """Launch the Valiant FastAPI service and Web UI with smart port resolution."""
    if not include_defaults:
        os.environ["VALIANT_HIDE_DEFAULTS"] = "1"
    if api_only:
        os.environ["VALIANT_API_ONLY"] = "1"

    if directory:
        os.environ["VALIANT_WORKFLOWS_DIR"] = str(Path(directory).resolve())

    # Resolve host from arg or env
    effective_host = host or os.environ.get("VALIANT_HOST") or "0.0.0.0"

    # Resolve port from arg or env (VALIANT_PORT or PORT)
    env_port = os.environ.get("VALIANT_PORT") or os.environ.get("PORT")
    desired_port = port if port is not None else (int(env_port) if env_port and env_port.isdigit() else 8000)

    # Check port availability
    chosen_port = desired_port
    if not _is_port_available(effective_host, desired_port):
        if strict_port:
            console.print(f"[bold red]Error: Port {desired_port} is already in use and --strict-port was specified.[/]")
            raise typer.Exit(code=1)
        available = _find_available_port(effective_host, desired_port + 1)
        console.print(
            f"[yellow]Notice: Desired port {desired_port} is in use. Auto-selected next free port: [bold cyan]{available}[/bold cyan][/yellow]"
        )
        chosen_port = available

    display_host = "127.0.0.1" if effective_host == "0.0.0.0" else effective_host
    import uvicorn
    console.print(Panel(
        f"[bold green]Starting Valiant Platform[/]\n\n"
        f"  Web Dashboard:  [bold cyan]http://{display_host}:{chosen_port}/[/]\n"
        f"  REST API & Docs: [cyan]http://{display_host}:{chosen_port}/docs[/]\n"
        f"  Bound Address:  [dim]{effective_host}:{chosen_port}[/dim]",
        title="Valiant Server"
    ))
    uvicorn.run("valiantflow.api.app:app", host=effective_host, port=chosen_port, reload=reload)


@app.command("new")
def scaffold_workflow(
    name: str = typer.Argument(..., help="Workflow name in snake_case (e.g. data_sync)"),
    directory: Optional[str] = typer.Option(None, "--dir", "-d", help="Target directory (defaults to 'workflows' or 'src/valiantflow/templates')"),
    style: str = typer.Option("compact", "--style", "-s", help="Template style: 'compact', 'functional', 'package' (multi-file folder), or 'standard'")
):
    """Scaffold a new production-ready workflow file or multi-file package."""
    import re
    clean_name = re.sub(r"[^a-zA-Z0-9_]", "_", name).strip("_").lower()
    if clean_name and clean_name[0].isdigit():
        clean_name = f"wf_{clean_name}"
    if clean_name != name:
        console.print(f"[yellow]Notice: Normalizing workflow name '{name}' to valid Python identifier '{clean_name}'[/yellow]")
        name = clean_name

    class_name = "".join(part.capitalize() for part in name.split("_")) + "Workflow"
    if directory:
        target_dir = Path(directory)
    elif Path("src/valiantflow/templates").is_dir():
        target_dir = Path("src/valiantflow/templates")
    else:
        target_dir = Path("workflows")

    target_dir.mkdir(parents=True, exist_ok=True)
    if style.lower() == "package":
        pkg_dir = target_dir / name
        entry_file = pkg_dir / "workflow.py"
        if entry_file.exists():
            console.print(f"[red]Error: Package workflow {entry_file} already exists.[/red]")
            raise typer.Exit(code=1)
        pkg_dir.mkdir(parents=True, exist_ok=True)
        (pkg_dir / "__init__.py").write_text(
            f'"""Multi-file ValiantFlow workflow package: {name}."""\n',
            encoding="utf-8",
        )
        (pkg_dir / "helpers.py").write_text(
            f'''"""Domain helpers dedicated to the '{name}' workflow package."""


def format_summary(target: str, count: int) -> str:
    return f"Processed {{count}} item(s) for '{{target}}'"
''',
            encoding="utf-8",
        )
        entry_file.write_text(
            f'''"""
{name} - Multi-file Package Workflow
"""
from valiantflow import Workflow, step, workflow
from .helpers import format_summary


@workflow(name="{name}", description="Multi-file workflow package for {name.replace('_', ' ')}")
class {class_name}(Workflow):
    name = "{name.replace('_', ' ').title()}"
    tags = ["package", "automation"]

    target: str = "default"
    count: int = 3

    @step("Run Package Task")
    def run_task(self, target: str, count: int):
        return format_summary(target, count)
''',
            encoding="utf-8",
        )
        console.print(f"[bold green]✓ Scaffolded package workflow:[/] [cyan]{pkg_dir}/[/] (workflow.py + helpers.py)")
        return

    target_file = target_dir / f"{name}.py"

    if target_file.exists():
        console.print(f"[red]Error: File {target_file} already exists.[/red]")
        raise typer.Exit(code=1)

    if style.lower() == "functional":
        template_code = f'''\"\"\"
{name} - Functional Micro-Workflow
\"\"\"
from valiantflow import workflow

wf = workflow(
    "{name}",
    description="Functional workflow for {name.replace('_', ' ')}",
    tags=["micro", "automation"]
)

# Declare parameters (or let them auto-infer from step arguments)
wf.input("job_name", type=str, default="{name}_run", help_text="Job identifier")
wf.input("batch_size", type=int, default=100)
wf.input("notify", type=bool, default=True)

@wf.step("Validate Inputs")
def validate_inputs(job_name: str = "{name}_run", batch_size: int = 100):
    # Parameters are auto-injected from workflow inputs!
    return f"Validated {{job_name}} for {{batch_size}} records"

@wf.approval("Operator Sign-off", prompt="Authorize execution to proceed?")
def operator_signoff():
    pass

@wf.step("Process Data")
async def process_data(ctx, batch_size: int = 100):
    ctx.log(f"Processing batch of {{batch_size}} records in real-time")
    ctx["processed_count"] = batch_size
    return {{"status": "ok", "processed": batch_size}}

@wf.step("Send Notification", condition="notify")
def send_notification(ctx):
    count = ctx.get("processed_count", 0)
    return f"Notification dispatched for {{count}} items"
'''
    elif style.lower() == "compact":
        template_code = f'''\"\"\"
{class_name} - Modern Compact Workflow
\"\"\"
from typing import Literal
from valiantflow import Workflow, step, workflow


@workflow(name="{name}", description="Automated workflow for {name.replace('_', ' ')}")
class {class_name}(Workflow):
    name = "{name.replace('_', ' ').title()}"
    tags = ["automation", "compact"]

    # Typed parameters auto-generate UI forms and API schemas (zero InputField ceremony)
    job_name: str = "{name}_run"
    batch_size: int = 100
    notify: bool = True
    mode: Literal["fast", "standard", "thorough"] = "standard"

    @step("Validate Inputs")
    def validate_inputs(self, job_name: str, batch_size: int):
        # Parameters are auto-injected from context/inputs!
        return f"Validated {{job_name}} with batch size {{batch_size}}"

    @step("Process Data")
    async def process_data(self, ctx, batch_size: int):
        ctx["processed_count"] = batch_size
        return {{"status": "ok", "processed": batch_size}}

    @step("Send Notification", condition="notify")
    def send_notification(self, ctx):
        count = ctx.get("processed_count", 0)
        return f"Notification sent for {{count}} items"
'''
    else:
        template_code = f'''\"\"\"
{class_name} - Automated Workflow
\"\"\"
from valiantflow import Workflow, step, workflow, InputField, InputType


@workflow(name="{name}", description="Automated workflow for {name.replace('_', ' ')}")
class {class_name}(Workflow):
    name = "{name.replace('_', ' ').title()}"
    description = "Generated workflow"
    version = "1.0.0"
    tags = ["custom", "automation"]

    def inputs(self):
        return [
            InputField("job_name", type=InputType.TEXT, required=True, default="{name}_run", help_text="Job identifier"),
            InputField("batch_size", type=InputType.NUMBER, default=100, min_value=1, max_value=10000),
            InputField("notify", type=InputType.CHECKBOX, default=True, help_text="Send completion notification")
        ]

    @step("Validate Inputs", order=1, tags=["validation"])
    def validate_inputs(self, context):
        job_name = context.get("job_name")
        res = self.success(f"Parameters validated for {{job_name}}")
        res.add_metric("batch_size", context.get("batch_size"))
        return res

    @step("Process Data", order=2, tags=["processing"])
    def process_data(self, context):
        batch_size = context.get("batch_size", 100)
        context["processed_count"] = batch_size
        return self.success(f"Processed {{batch_size}} records successfully")

    @step("Send Notification", order=3, condition="notify", tags=["notification"])
    def send_notification(self, context):
        count = context.get("processed_count", 0)
        return self.success(f"Notification sent for {{count}} processed items")
'''

    with open(target_file, "w", encoding="utf-8") as f:
        f.write(template_code)

    console.print(f"[bold green]✓ Created new {style} workflow:[/] [cyan]{target_file}[/]")

    console.print(f"Run it now: [white]valiant run {name}[/]")


@app.command("init")
def init_project(
    directory: str = typer.Option(".", "--dir", "-d", help="Target project root directory (defaults to current directory)"),
    style: str = typer.Option("compact", "--style", "-s", help="Workflow template style: 'compact' or 'functional'"),
    skills: bool = typer.Option(True, "--skills/--no-skills", help="Install bundled AI Agent Skills into .agents/skills/"),
):
    """Initialize a new Valiant workflow project with starter template and folder structure."""
    target_root = Path(directory).resolve()
    workflows_dir = target_root / "workflows"
    workflows_dir.mkdir(parents=True, exist_ok=True)

    starter_file = workflows_dir / "starter_workflow.py"
    if not starter_file.exists():
        if style.lower() == "functional":
            starter_content = '''\"\"\"
Starter Workflow - Functional Micro-Workflow
\"\"\"
from valiantflow import workflow

wf = workflow(
    "starter_workflow",
    description="A starter workflow demonstrating parameters and steps",
    tags=["starter", "demo"]
)

wf.input("greeting_target", type=str, default="World", help_text="Target of the greeting")
wf.input("iterations", type=int, default=3, help_text="Number of iterations to process")

@wf.step("Validate Setup")
def validate_setup(greeting_target: str = "World", iterations: int = 3):
    return f"Ready to greet {greeting_target} {iterations} times"

@wf.step("Process Items")
async def process_items(ctx, greeting_target: str = "World", iterations: int = 3):
    results = []
    for i in range(1, iterations + 1):
        msg = f"Hello {greeting_target}! (#{i})"
        ctx.log(msg)
        results.append(msg)
    ctx["items"] = results
    return {"status": "success", "count": len(results)}

@wf.step("Final Summary")
def final_summary(ctx):
    count = len(ctx.get("items", []))
    return f"Completed greeting sequence for {count} messages"
'''
        else:
            starter_content = '''\"\"\"
Starter Workflow - Modern Compact Style
\"\"\"
from typing import Literal
from valiantflow import Workflow, step, workflow


@workflow(name="starter_workflow", description="A starter workflow demonstrating parameters and steps")
class StarterWorkflow(Workflow):
    name = "Starter Workflow"
    tags = ["starter", "demo"]

    # Parameter declarations (auto-inferred inputs and UI schema)
    greeting_target: str = "World"
    iterations: int = 3
    mode: Literal["fast", "thorough"] = "fast"

    @step("Validate Setup")
    def validate_setup(self, greeting_target: str, iterations: int):
        return f"Ready to greet {greeting_target} {iterations} times"

    @step("Process Items")
    async def process_items(self, ctx, greeting_target: str, iterations: int):
        results = []
        for i in range(1, iterations + 1):
            msg = f"Hello {greeting_target}! (#{i})"
            ctx.log(msg)
            results.append(msg)
        ctx["items"] = results
        return {"status": "success", "count": len(results)}

    @step("Final Summary")
    def final_summary(self, ctx):
        count = len(ctx.get("items", []))
        return f"Completed greeting sequence for {count} messages"
'''
        starter_file.write_text(starter_content, encoding="utf-8")

    # Also create a .env template if not present
    env_file = target_root / ".env"
    if not env_file.exists():
        env_content = """# ValiantFlow Environment Configuration
VALIANT_ENV=dev
VALIANT_WORKFLOWS_DIR=./workflows
VALIANT_CONFIG_DIR=./config

# Base runtime home directory for SQLite DBs, logs, artifacts, and credentials (default: .valiant)
# VALIANT_HOME=.valiant
# VALIANT_DATA_DIR=.valiant

# Set to 1 to completely hide package-shipped built-in template workflows
# VALIANT_HIDE_DEFAULTS=1

# Browser automation (defaults to installed Chrome/Edge automatically)
# VALIANT_BROWSER_CHANNEL=msedge
# VALIANT_BROWSER_EXECUTABLE=/Applications/Island.app/Contents/MacOS/Island

# Headless API-only mode (for embedding into an existing UI/app)
# VALIANT_API_ONLY=1
# VALIANT_API_KEY=your-service-api-key
# VALIANT_CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
"""
        env_file.write_text(env_content, encoding="utf-8")

    # Create .gitignore if not present so local DBs, .env, and .valiant/ artifacts are never committed
    gitignore_file = target_root / ".gitignore"
    if not gitignore_file.exists():
        gitignore_content = """# ValiantFlow runtime state, logs, artifacts, and auth cookies
.valiant/
valiant*.db
valiant*.db-shm
valiant*.db-wal

# Environment & secrets
.env
*.env

# Python
__pycache__/
*.py[cod]
.venv/
venv/
"""
        gitignore_file.write_text(gitignore_content, encoding="utf-8")

    # Scaffold version-controlled per-environment config/ directory
    config_dir = target_root / "config"
    config_dir.mkdir(parents=True, exist_ok=True)
    config_templates = {
        "config.common.json": {
            "regions": {
                "value": ["us-east-1", "eu-west-1"],
                "description": "Shared cloud regions available across all environments",
            }
        },
        "config.dev.json": {
            "default_log_level": {
                "value": "DEBUG",
                "description": "DEV-specific override",
            }
        },
        "config.uat.json": {
            "default_log_level": {
                "value": "INFO",
                "description": "UAT-specific override",
            }
        },
        "config.prod.json": {
            "default_log_level": {
                "value": "WARNING",
                "description": "PROD-specific override",
            }
        },
    }
    for fname, payload in config_templates.items():
        cfg_file = config_dir / fname
        if not cfg_file.exists():
            import json
            cfg_file.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    # Scaffold shared/ common code package if not present
    shared_dir = target_root / "shared"
    if not shared_dir.exists():
        shared_dir.mkdir(parents=True, exist_ok=True)
        (shared_dir / "__init__.py").write_text(
            '"""Shared utilities and clients reused across multiple workflows."""\n',
            encoding="utf-8",
        )
        (shared_dir / "helpers.py").write_text(
            '''"""
Common helpers shared across ValiantFlow workflows.
Import from any workflow with: ``from shared.helpers import get_env_tag``
"""
from valiantflow import ConfigStore


def get_env_tag(env: str, key: str, default: str = "") -> str:
    """Example helper reading shared configuration values."""
    val = ConfigStore.get(key, default=default, env=env)
    return str(val) if val is not None else default
''',
            encoding="utf-8",
        )

    # Scaffold client-side requirements.txt if not present
    req_file = target_root / "requirements.txt"
    if not req_file.exists():
        from .. import __version__
        req_content = f"""# Client-side Python dependencies for this ValiantFlow project
valiantflow>={__version__}

# Add workflow-specific packages below (e.g. httpx, paramiko, oracledb, boto3):
"""
        req_file.write_text(req_content, encoding="utf-8")

    installed_skills: List[Path] = []
    skills_dir = target_root / ".agents" / "skills"
    github_skills_dir = target_root / ".github" / "skills"
    copilot_instructions_file = target_root / ".github" / "copilot-instructions.md"
    if skills:
        installed_skills = _install_bundled_skills(skills_dir, overwrite=True)
        _install_bundled_skills(github_skills_dir, overwrite=True)
        if not copilot_instructions_file.exists():
            copilot_instructions_file.parent.mkdir(parents=True, exist_ok=True)
            copilot_instructions_file.write_text(_COPILOT_INSTRUCTIONS_MD, encoding="utf-8")

    skills_line = (
        f"  Agent skills:      [cyan]{skills_dir}[/] & [cyan]{github_skills_dir}[/] ({len(installed_skills)} installed)\n"
        f"  Copilot KB:        [cyan]{copilot_instructions_file}[/]\n"
        if skills
        else ""
    )

    console.print(Panel(
        f"[bold green]✓ ValiantFlow project initialized successfully![/]\n\n"
        f"  Workflows folder:  [cyan]{workflows_dir}[/]\n"
        f"  Shared code:       [cyan]{shared_dir}[/] (common helpers across workflows)\n"
        f"  Config folder:     [cyan]{config_dir}[/] (common, dev, uat, prod)\n"
        f"  Dependencies:      [cyan]{req_file}[/]\n"
        f"  Starter workflow:  [cyan]{starter_file}[/]\n"
        f"{skills_line}\n"
        f"[bold white]Next Steps:[reset]\n"
        f"  1. [white]valiant list[/]                      (list available workflows)\n"
        f"  2. [white]valiant run starter_workflow[/]      (run the starter workflow)\n"
        f"  3. [white]valiant serve[/]                     (launch web dashboard at http://localhost:8000)\n"
        f"  4. [white]valiant new my_flow[/]               (scaffold a new custom workflow)",
        title="ValiantFlow Project Setup"
    ))


@app.command("report")
def generate_report_cmd(
    run_id: str = typer.Argument(..., help="Run ID to generate HTML report for"),
    output: Optional[str] = typer.Option(None, "--output", "-o", help="Target output file path (.html)"),
    env: str = typer.Option("dev", "--env", "-e", help="Environment partition ('dev', 'uat', 'prod')"),
    open_browser: bool = typer.Option(False, "--open", help="Open report in default web browser immediately")
):
    """Generate self-contained standalone HTML report for a workflow run."""
    import webbrowser
    from ..persistence.database import get_run_by_id
    from ..core.environments import normalize_environment
    from ..reporting.report import generate_run_html_report

    target_env = normalize_environment(env)
    run_data = get_run_by_id(run_id, env=target_env)
    if not run_data:
        console.print(f"[red]Error: Run '{run_id}' not found in [{target_env.upper()}] environment.[/red]")
        raise typer.Exit(code=1)

    html_content = generate_run_html_report(run_data, env=target_env)
    out_path = Path(output) if output else Path(f"valiant_report_{run_id}_{target_env}.html")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(html_content, encoding="utf-8")

    console.print(f"[bold green]✓ Report generated successfully:[/] [cyan]{out_path.resolve()}[/]")
    if open_browser:
        webbrowser.open(out_path.resolve().as_uri())


@app.command("logs")
def view_run_logs_cmd(
    run_id: str = typer.Argument(..., help="Run ID to inspect logs for"),
    env: str = typer.Option("dev", "--env", "-e", help="Environment partition ('dev', 'uat', 'prod')"),
    tail: Optional[int] = typer.Option(None, "--tail", "-n", help="Display only the last N lines"),
    follow: bool = typer.Option(False, "--follow", "-f", help="Continuously output appended log lines")
):
    """View or follow raw execution log file for a specific workflow run."""
    import time
    from ..core.environments import normalize_environment
    from ..core.logging import RunLogManager

    target_env = normalize_environment(env)
    log_path = RunLogManager.get_path(run_id, env=target_env)

    if not log_path.exists():
        console.print(f"[yellow]Log file not found at: {log_path.resolve()}[/yellow]")
        console.print(f"[dim]Checking SQLite database for execution logs...[/dim]")
        from ..persistence.database import get_run_by_id
        run_data = get_run_by_id(run_id, env=target_env)
        if not run_data:
            console.print(f"[red]Error: Run '{run_id}' not found in [{target_env.upper()}] environment.[/red]")
            raise typer.Exit(code=1)
        console.print(RunLogManager.read_log_content(run_id, env=target_env))
        return

    if not follow:
        content = log_path.read_text(encoding="utf-8", errors="replace")
        lines = content.splitlines()
        if tail and tail > 0:
            lines = lines[-tail:]
        for line in lines:
            console.print(line)
        return

    # Follow mode (tail -f)
    console.print(f"[cyan]Streaming live logs for {run_id} ({log_path.resolve()}) [Ctrl+C to stop]...[/cyan]\n")
    with open(log_path, "r", encoding="utf-8", errors="replace") as f:
        if tail and tail > 0:
            lines = f.readlines()
            for line in lines[-tail:]:
                console.print(line.rstrip())
        else:
            f.seek(0, os.SEEK_END)

        try:
            while True:
                line = f.readline()
                if line:
                    console.print(line.rstrip())
                else:
                    time.sleep(0.5)
        except KeyboardInterrupt:
            console.print("\n[dim]Stopped log streaming.[/dim]")


@skills_app.command("list")
def list_bundled_skills():
    """List AI Agent Skills bundled with ValiantFlow."""
    skills = _get_bundled_skills()
    if not skills:
        console.print("[yellow]No bundled skills found.[/yellow]")
        return
    table = Table(title="Bundled ValiantFlow Agent Skills", title_style="bold cyan")
    table.add_column("Skill", style="cyan bold", no_wrap=True)
    table.add_column("Description", style="white")
    for name, desc, _ in skills:
        table.add_row(name, desc)
    console.print(table)


@skills_app.command("show")
def show_bundled_skill(name: str = typer.Argument(..., help="Skill name (e.g. authoring-workflows, operating-valiant)")):
    """Print the full SKILL.md content of a bundled AI Agent Skill."""
    for skill_name, _, content in _get_bundled_skills():
        if skill_name == name:
            console.print(content)
            return
    console.print(f"[red]Skill '{name}' not found. Run 'valiant skills list' to see available skills.[/red]")
    raise typer.Exit(code=1)


@skills_app.command("install")
def install_bundled_skills_cmd(
    directory: str = typer.Option(".", "--dir", "-d", help="Target project root directory"),
    global_install: bool = typer.Option(False, "--global", "-g", help="Install into user home (~/.agents/skills)"),
    claude: bool = typer.Option(False, "--claude", help="Also install into .claude/skills/"),
    copilot: bool = typer.Option(False, "--copilot", help="Also install into .github/skills/ (GitHub Copilot)"),
    all_agents: bool = typer.Option(False, "--all-agents", help="Install into .agents/skills/, .claude/skills/, and .github/skills/"),
    overwrite: bool = typer.Option(True, "--overwrite/--no-overwrite", help="Overwrite existing SKILL.md files"),
):
    """Install bundled AI Agent Skills into .agents/skills/ (cross-platform: Windows, macOS, Linux)."""
    base_root = Path.home() if global_install else Path(directory).resolve()
    target_dirs = [base_root / ".agents" / "skills"]
    if claude or all_agents:
        target_dirs.append(base_root / ".claude" / "skills")
    if copilot or all_agents:
        target_dirs.append(base_root / ".github" / "skills")

    total_written = 0
    for target in target_dirs:
        written = _install_bundled_skills(target, overwrite=overwrite)
        total_written += len(written)
        console.print(f"[green]✓ Installed {len(written)} skill(s) to[/] [cyan]{target}[/]")

    if total_written == 0:
        console.print("[dim]All skills already up to date (use --overwrite to replace).[/dim]")


@app.command("upgrade")
def upgrade_client_project(
    directory: str = typer.Option(".", "--dir", "-d", help="Project directory to upgrade"),
    all_agents: bool = typer.Option(False, "--all-agents", help="Also update .claude/skills/"),
):
    """
    Refresh bundled AI Agent Skills and `.github/copilot-instructions.md` in an
    existing project after upgrading `valiantflow`, without touching workflows or `.env`.
    """
    target_root = Path(directory).resolve()
    target_dirs = [target_root / ".agents" / "skills", target_root / ".github" / "skills"]
    if all_agents or (target_root / ".claude").exists():
        target_dirs.append(target_root / ".claude" / "skills")

    for target in target_dirs:
        written = _install_bundled_skills(target, overwrite=True)
        console.print(f"[green]✓[/green] Updated {len(written)} skill(s) in [cyan]{target}[/cyan]")

    copilot_kb = target_root / ".github" / "copilot-instructions.md"
    copilot_kb.parent.mkdir(parents=True, exist_ok=True)
    copilot_kb.write_text(_COPILOT_INSTRUCTIONS_MD, encoding="utf-8")
    console.print(f"[green]✓[/green] Updated Copilot Knowledge Base at [cyan]{copilot_kb}[/cyan]")


# --- OS Credential Store Commands ---

@credentials_app.command("list")
def list_credentials_cmd():
    """List registered credential targets and their OS credential store status."""
    from ..tools.credentials import CredentialHelper

    items = CredentialHelper.list_credentials()
    if not items:
        console.print("[dim]No credentials registered yet. Add one with: valiant credentials set <target> --username <user>[/dim]")
        return

    table = Table(title="OS Credential Store Targets")
    table.add_column("Target", style="cyan")
    table.add_column("Username", style="white")
    table.add_column("Status", style="bold")
    table.add_column("Updated At", style="dim")

    for item in items:
        status_str = "[green]Available[/green]" if item["available"] else "[red]Missing[/red]"
        table.add_row(
            item["target"],
            item.get("username") or "-",
            status_str,
            item.get("updated_at") or "-",
        )
    console.print(table)


@credentials_app.command("set")
def set_credential_cmd(
    target: str = typer.Argument(..., help="Credential target name (e.g. 'the-internet' or 'elk-kibana')"),
    username: str = typer.Option(..., "--username", "-u", prompt=True, help="Account username"),
    password: Optional[str] = typer.Option(
        None, "--password", "-p", help="Password (omit to enter securely without echoing)"
    ),
):
    """Store or update a credential in the OS credential store."""
    from ..tools.credentials import CredentialHelper, CredentialStoreUnavailableError

    resolved_pass = password if password is not None else typer.prompt("Password", hide_input=True)
    try:
        CredentialHelper.set_credential(target, username, resolved_pass)
    except (ValueError, CredentialStoreUnavailableError) as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(code=1)
    console.print(f"[green]✓[/green] Stored credential for target [cyan]{target}[/cyan] (username: [white]{username}[/white]).")


@credentials_app.command("check")
def check_credential_cmd(
    target: str = typer.Argument(..., help="Credential target name"),
    username: Optional[str] = typer.Option(None, "--username", "-u", help="Optional username override"),
):
    """Verify whether a credential target resolves in the OS credential store."""
    from ..tools.credentials import CredentialHelper

    result = CredentialHelper.check_credential(target, username=username)
    if result["available"]:
        console.print(
            f"[green]✓[/green] Target [cyan]{result['target']}[/cyan] is available "
            f"(username: [white]{result['username']}[/white])."
        )
    else:
        console.print(
            f"[red]✗[/red] Target [cyan]{result['target']}[/cyan] is not available: {result['error']}"
        )
        raise typer.Exit(code=1)


@credentials_app.command("delete")
def delete_credential_cmd(
    target: str = typer.Argument(..., help="Credential target name"),
    username: Optional[str] = typer.Option(None, "--username", "-u", help="Optional username override"),
):
    """Delete a stored credential from the OS credential store."""
    from ..tools.credentials import (
        CredentialHelper,
        CredentialNotFoundError,
        CredentialStoreUnavailableError,
    )

    try:
        CredentialHelper.delete_credential(target, username=username)
    except (ValueError, CredentialNotFoundError, CredentialStoreUnavailableError) as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(code=1)
    console.print(f"[green]✓[/green] Deleted credential for target [cyan]{target}[/cyan].")


def main():
    app()


if __name__ == "__main__":
    main()
