# Contributing to ValiantFlow

Thanks for contributing! Please review our architecture rules in [AGENTS.md](AGENTS.md) before opening a pull request.

## Local Setup

```bash
git clone https://github.com/erdcpatel/valiant.git
cd valiant
python3 -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
python -m pip install -e ".[dev]"
playwright install chromium

cd frontend && npm ci && cd ..
```

## Development Workflow

1. Create a branch from `main` (direct pushes to `main` are not allowed):
   ```bash
   git checkout -b feat/my-change
   ```
2. Make focused changes and add tests. Use **Polars** exclusively for tabular data (never Pandas).
3. If you change frontend code, rebuild and bundle assets:
   ```bash
   cd frontend && npm run build && cd ..
   python scripts/bundle_assets.py
   ```
4. Run quality gates:
   ```bash
   ruff check src tests
   pytest tests/ -v
   cd frontend && npm run lint && npm test && npm run build
   ```
5. Open a Pull Request targeting `main` and ensure all CI checks pass.

For package metadata and distribution checks, CI also builds the wheel and source
archive and validates them with Twine. See the [installation guide](docs/installation.md)
and [usage guide](docs/usage.md) for user-facing documentation.

## Reporting Bugs & Requesting Features

Use the [GitHub Issue Templates](https://github.com/erdcpatel/valiant/issues/new/choose). For security issues, see [SECURITY.md](SECURITY.md).
