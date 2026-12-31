# Changelog

## 0.1.2

- Fixed frontend API contracts for immediate schedule runs and webhook testing/deletion, including endpoint paths and response handling.
- Raised the minimum supported Python version to 3.11 and expanded CI coverage across Python 3.11-3.13, Windows, and macOS.
- Added dedicated installation and usage guides plus repository governance and contributor documentation.
- Gated production publishing on an installed TestPyPI smoke test; tag releases now verify the existing TestPyPI package instead of retrying its immutable upload, with the sequence documented in `docs/releasing.md`.
