# AI Agents & Skills

ValiantFlow ships standard `SKILL.md` agent skills inside the `valiantflow` package so AI coding assistants (GitHub Copilot, Claude Code, Devin, Cursor, Codex, Antigravity) can author, run, debug, and audit workflows accurately without guessing internal conventions.

## Bundled Skills

| Skill | What It Covers |
| :--- | :--- |
| `authoring-workflows` | Functional and class-based authoring, `@workflow`/`@step`/`@wf.approval`, `InputField`, Polars outputs, parallel groups, and secret masking. |
| `operating-valiant` | Running workflows via CLI and REST API, environments, scheduling, webhooks, credentials, and HTML reports. |
| `debugging-and-auditing` | Diagnosing failed runs, inspecting step lineage and context diffs, comparing environments, and smart-resuming runs. |
| `devops-and-data-pipelines` | Subprocess automation (`ctx.exec`), async polling (`ctx.poll_until`), `GitHelper`/`MavenHelper`/`DockerHelper`/`BrowserHelper`, and Polars pipelines. |
| `code-review` | Repository-specific architectural boundaries, security checks, testing gates, and PR review standards. |

Inspect bundled skills directly from the terminal:

```bash
valiant skills list
valiant skills show authoring-workflows
```

## Installing Skills into a Repository

`valiant init` installs bundled skills into `./.agents/skills/` and generates `.github/copilot-instructions.md` automatically.

To install or customize target directories in any repository:

```bash
# Default: installs into ./.agents/skills/ (Antigravity, Codex, Devin)
valiant skills install

# Install into user home (~/.agents/skills/)
valiant skills install --global

# Also install for Claude Code (./.claude/skills/)
valiant skills install --claude

# Also install for GitHub Copilot (./.github/skills/)
valiant skills install --copilot

# Install into all three locations at once
valiant skills install --all-agents
```

Pass `--no-overwrite` if you have customized local skill files and want to preserve them.

## Syncing After Upgrades (`valiant upgrade`)

When you upgrade `valiantflow` (`pip install -U valiantflow`), run `valiant upgrade` inside your workflow repository:

```bash
valiant upgrade
```

`valiant upgrade`:

- Overwrites bundled `SKILL.md` files in `.agents/skills/` and `.github/skills/` (plus `.claude/skills/` if `.claude/` exists or `--all-agents` is passed).
- Regenerates `.github/copilot-instructions.md` with the latest ValiantFlow SDK and CLI guidance.
- Leaves your `workflows/`, `config/`, and `.env` files untouched.

## AI Crawler Index (`llms.txt`)

This documentation site publishes a machine-readable index at [`/llms.txt`](llms.txt) following the [llmstxt.org](https://llmstxt.org/) specification so AI tools and documentation crawlers can discover every guide in one request.
