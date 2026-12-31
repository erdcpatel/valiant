## Summary
<!-- Briefly describe what this PR changes and why. -->

## Type of Change
- [ ] Bug fix
- [ ] New feature
- [ ] Documentation / skills update
- [ ] Refactor / chore / CI

## Checklist
- [ ] Tests added/updated and passing (`pytest tests/ -v`)
- [ ] Frontend lint, tests, and build passing (`cd frontend && npm run lint && npm test && npm run build`)
- [ ] Frontend assets re-bundled if `frontend/` changed (`python scripts/bundle_assets.py`)
- [ ] No raw secrets, `.db` files, or Pandas imports introduced
- [ ] Docs and bundled skills updated if behavior changed (`docs/`, `src/valiantflow/skills/`)
