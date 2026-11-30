# Windows release preparation

1. Update `ueinstaller/__init__.py` and `CHANGELOG.md` together.
   UI and Windows executable metadata derive their version from that source.
2. Install `requirements-build.txt` into a clean Python 3.12 x64 environment,
   plus Go 1.26+ and Node.js 24+.
3. Run `./build.ps1`. It tests the engine (including subprocess crash-boundary
   and boundary/property checks), Go host/engine race checks, protocol and
   frontend state, embeds license files, builds both single-file EXEs, exercises
   both the packaged engine and packaged CLI (`tools/test_packaged_cli.py`), and
   creates a deterministic source ZIP (`create_system=3`, fixed timestamp) and hashes.
4. Copy **only** `dist/Altiveil-UnityExplorer.exe` to an otherwise empty folder
   and launch it. Check selection, preview, error recovery, structured diagnosis,
   and history dialogs. The GUI must not require an `_internal` folder or an
   installed Python runtime.
5. Verify `dist/ueinstall.exe --version`, `history`, and the SHA-256 checksums.
   Optionally run `tools/audit_catalog.py` (opt-in network audit) and test an
   isolated game copy for any changes to installation/compatibility behavior.
6. Create the GitHub repository from the generated source ZIP, which excludes
   legacy Qt assets and local validation files. Inspect tracked files first. The included
   `.gitignore` excludes local game copies and validation outputs.
7. Tag the tested commit as `v<version>`. The workflow uploads build artifacts
   with read-only repository permissions; it does **not** publish a release.
8. Review a draft GitHub release, then attach `Altiveil-UnityExplorer.exe`,
   `ueinstall.exe`, the matching source ZIP, `SHA256SUMS.txt`, and the release
   manifest. Publish only after reviewing those exact files.

Keep the Apache-2.0 `LICENSE`, project `NOTICE`, and dependency notices in the
source release. The project license does not replace dependency or mod licenses.

## Distribution details

The GUI is a Wails/Go executable using installed WebView2. It extracts its
embedded PyInstaller engine to a fresh user-temporary folder and cleans up on
normal exit. The CLI is a PyInstaller one-file build. Neither requires Python
to be installed. `--self-test REPORT.json` validates the packaged engine
handshake, not native WebView rendering; native smoke tests remain necessary.

The EXEs are currently **unsigned**. An icon and file version do not constitute
a code signature. If a signing certificate is later configured, sign the final
EXEs and regenerate SHA256SUMS afterward. Do not suggest disabling Windows
security or adding antivirus exclusions as an installation step.

The source archive includes the complete application, the build recipe, and
third-party notices. `tools/wails_release.py notices` collects notices from
the resolved Go modules, Go runtime, Python and PyInstaller distribution.
Review the generated manifest and run `go mod verify` before publication.

Pinned package versions reduce dependency drift; they do not claim bit-for-bit
reproducibility. The Python patch version, compiler/resources, and packager may
affect binary hashes. Record the build environment when publishing.
