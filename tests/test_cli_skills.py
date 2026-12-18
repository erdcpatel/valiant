"""
Tests for bundled AI Agent Skills discovery, CLI installation, and project init.
"""
from typer.testing import CliRunner

from valiantflow.cli.main import app, _get_bundled_skills


runner = CliRunner()


def test_bundled_skills_present_and_valid():
    """Verify bundled skills include authoring-workflows and operating-valiant with frontmatter."""
    skills = _get_bundled_skills()
    names = {name for name, _, _ in skills}
    assert "authoring-workflows" in names
    assert "operating-valiant" in names
    assert "debugging-and-auditing" in names
    assert "devops-and-data-pipelines" in names
    assert "code-review" in names
    for name, desc, content in skills:
        assert desc, f"Skill '{name}' missing description in frontmatter"
        assert content.startswith("---"), f"Skill '{name}' missing YAML frontmatter"


def test_cli_skills_list_and_show():
    """Verify 'valiant skills list' and 'valiant skills show' commands."""
    res_list = runner.invoke(app, ["skills", "list"])
    assert res_list.exit_code == 0
    assert "authoring-workflows" in res_list.stdout
    assert "operating-valiant" in res_list.stdout

    res_show = runner.invoke(app, ["skills", "show", "operating-valiant"])
    assert res_show.exit_code == 0
    assert "Operating ValiantFlow Guide" in res_show.stdout

    res_missing = runner.invoke(app, ["skills", "show", "nonexistent-skill"])
    assert res_missing.exit_code == 1


def test_cli_skills_install_and_init(tmp_path):
    """Verify 'valiant skills install' and 'valiant init' scaffold .agents/skills/ with UTF-8."""
    proj_dir = tmp_path / "proj_init"
    res_init = runner.invoke(app, ["init", "--dir", str(proj_dir)])
    assert res_init.exit_code == 0
    assert (proj_dir / "workflows" / "starter_workflow.py").is_file()
    assert (proj_dir / "config" / "config.common.json").is_file()
    assert (proj_dir / "config" / "config.dev.json").is_file()
    assert (proj_dir / "config" / "config.uat.json").is_file()
    assert (proj_dir / "config" / "config.prod.json").is_file()
    assert (proj_dir / ".env").is_file()
    assert (proj_dir / ".gitignore").is_file()
    gitignore_text = (proj_dir / ".gitignore").read_text(encoding="utf-8")
    assert ".valiant/" in gitignore_text
    assert "valiant*.db" in gitignore_text
    assert ".env" in gitignore_text
    assert (proj_dir / ".agents" / "skills" / "authoring-workflows" / "SKILL.md").is_file()
    assert (proj_dir / ".agents" / "skills" / "operating-valiant" / "SKILL.md").is_file()
    assert (proj_dir / ".github" / "skills" / "authoring-workflows" / "SKILL.md").is_file()
    assert (proj_dir / ".github" / "skills" / "operating-valiant" / "SKILL.md").is_file()
    copilot_kb = proj_dir / ".github" / "copilot-instructions.md"
    assert copilot_kb.is_file()
    kb_text = copilot_kb.read_text(encoding="utf-8")
    assert "BrowserHelper" in kb_text
    assert "CredentialHelper" in kb_text
    assert "VALIANT_BROWSER_EXECUTABLE" in kb_text
    assert "mount_valiant" in kb_text

    # Verify --no-skills skips .agents/skills and .github/copilot-instructions.md
    proj_no_skills = tmp_path / "proj_no_skills"
    res_no = runner.invoke(app, ["init", "--dir", str(proj_no_skills), "--no-skills"])
    assert res_no.exit_code == 0
    assert not (proj_no_skills / ".agents").exists()
    assert not (proj_no_skills / ".github").exists()

    # Verify --all-agents flag installs to .agents/skills, .claude/skills, and .github/skills
    proj_all = tmp_path / "proj_all_agents"
    res_install = runner.invoke(app, ["skills", "install", "--dir", str(proj_all), "--all-agents"])
    assert res_install.exit_code == 0
    for skill in ("authoring-workflows", "operating-valiant", "debugging-and-auditing", "devops-and-data-pipelines", "code-review"):
        assert (proj_all / ".agents" / "skills" / skill / "SKILL.md").is_file()
        assert (proj_all / ".claude" / "skills" / skill / "SKILL.md").is_file()
        assert (proj_all / ".github" / "skills" / skill / "SKILL.md").is_file()


def test_cli_upgrade_refreshes_skills_and_copilot_kb_without_touching_workflows(tmp_path):
    """Verify 'valiant upgrade' updates skills and Copilot KB while preserving user workflows and .env."""
    proj = tmp_path / "existing_proj"
    assert runner.invoke(app, ["init", "--dir", str(proj)]).exit_code == 0

    custom_wf = proj / "workflows" / "starter_workflow.py"
    custom_wf.write_text("# custom user code\n", encoding="utf-8")
    env_file = proj / ".env"
    env_file.write_text("VALIANT_ENV=uat\n", encoding="utf-8")
    copilot_kb = proj / ".github" / "copilot-instructions.md"
    copilot_kb.write_text("# outdated v0.0.5 KB\n", encoding="utf-8")

    res_up = runner.invoke(app, ["upgrade", "--dir", str(proj)])
    assert res_up.exit_code == 0
    assert custom_wf.read_text(encoding="utf-8") == "# custom user code\n"
    assert env_file.read_text(encoding="utf-8") == "VALIANT_ENV=uat\n"

    updated_kb = copilot_kb.read_text(encoding="utf-8")
    assert "ConfigStore" in updated_kb
    assert "depends_on" in updated_kb
    assert "valiant upgrade" in updated_kb


def test_repo_and_bundled_skills_stay_in_sync():
    """Ensure repository skills and packaged skills never drift."""
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    skill_names = (
        "authoring-workflows",
        "operating-valiant",
        "debugging-and-auditing",
        "devops-and-data-pipelines",
        "code-review",
    )
    for skill_name in skill_names:
        repo_skill = (root / ".agents" / "skills" / skill_name / "SKILL.md").read_text(encoding="utf-8")
        bundled_skill = (root / "src" / "valiantflow" / "skills" / skill_name / "SKILL.md").read_text(encoding="utf-8")
        assert repo_skill == bundled_skill, (
            f".agents/skills/{skill_name}/SKILL.md and "
            f"src/valiantflow/skills/{skill_name}/SKILL.md are out of sync!"
        )
