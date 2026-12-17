"""
Tests for bundled AI Agent Skills discovery, CLI installation, and project init.
"""
from typer.testing import CliRunner

from backend.valiant.cli.main import app, _get_bundled_skills


runner = CliRunner()


def test_bundled_skills_present_and_valid():
    """Verify bundled skills include authoring-workflows and operating-valiant with frontmatter."""
    skills = _get_bundled_skills()
    names = {name for name, _, _ in skills}
    assert "authoring-workflows" in names
    assert "operating-valiant" in names
    assert "debugging-and-auditing" in names
    assert "devops-and-data-pipelines" in names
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
    for skill in ("authoring-workflows", "operating-valiant", "debugging-and-auditing", "devops-and-data-pipelines"):
        assert (proj_all / ".agents" / "skills" / skill / "SKILL.md").is_file()
        assert (proj_all / ".claude" / "skills" / skill / "SKILL.md").is_file()
        assert (proj_all / ".github" / "skills" / skill / "SKILL.md").is_file()
