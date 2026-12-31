# Releasing

The `Publish Python distributions` workflow separates TestPyPI verification from production publishing:

1. Run the workflow manually (`workflow_dispatch`) for the release commit. It builds the distributions, publishes them to TestPyPI, then installs the exact package version from TestPyPI and checks its import and CLI.
2. After that smoke test succeeds, push the matching `v<version>` tag. The tag run does not upload to TestPyPI again; it installs and verifies the already-published TestPyPI version before publishing to PyPI.

This keeps an immutable TestPyPI upload from being retried during the production release run.
