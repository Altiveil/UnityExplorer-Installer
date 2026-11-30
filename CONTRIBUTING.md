# Contributing

Use Python 3.12 x64, Go 1.26+ and Node.js 24+ on Windows. Create a virtual
environment and install `requirements-build.txt`. Run `build.ps1` before submitting a change. Its tests use isolated fixtures and do
not modify a real game. `tests/live_catalog.py` and `tools/audit_catalog.py` are
explicit opt-in network tests; `tests/test_properties.py` also runs Hypothesis
fuzzing when `hypothesis` is installed in a development environment.

For GUI changes, build the Wails application and inspect the actual WebView2
rendering at standard and enlarged DPI. Preserve keyboard access, text-only
rendering of untrusted data, and selection → preparation → installation gating.
Read `docs/ENGINEERING.md` before changing the IPC or transaction boundaries.
Run Ruff, gofmt and Prettier checks through `build.ps1`; keep semantic changes
separate from formatting in your review description. The version in
`ueinstaller/__init__.py` drives the engine, UI and Windows resource metadata.

Original contributions are accepted under Apache-2.0. Preserve copyright and
license notices when including third-party code, and identify its provenance.
Do not submit code you do not have the right to contribute under those terms.

For compatibility changes, include representative fixtures and a failure case.
Never silently replace a different existing loader, write outside the selected
game directory, or remove user edits during rollback. Package availability is
not evidence of runtime compatibility; report those checks separately.

Do not commit game files, downloaded binary packages, local manifests/logs,
secrets, personal paths, virtual environments, or build outputs. Do not attach
game binaries to issues. Explain the detected Unity/runtime/loader versions and
provide redacted logs instead.

See `docs/RELEASING.md` for release preparation.
