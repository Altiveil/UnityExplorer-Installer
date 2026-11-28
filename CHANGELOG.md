# Changelog

## 0.4.3 — Bounded I/O and state recovery

- Stream archive downloads to temporary files; enforce HTTPS and approved hosts on every redirect.
- Bound actual extracted bytes per file and archive; flush copied files before replacement.
- Preserve previews and completion during diagnostic or selection failures; disable concurrent actions during native file selection.
- Enforce UTF-8 request and response byte budgets and discard previews whose response cannot be delivered.
- Expand short IL branches before Unity 6.3 compatibility edits.
- Avoid overlapping log reads and report omitted middle bytes; clarify the compatibility option label.

## 0.4.2 — Interface polish

- Replace text arrows and symbol glyphs with consistent SVG action icons.
- Remove individual-game validation anecdotes from public UI messages and release descriptions.

## 0.4.1 — Unity 2019.2 Mono paths

- Add an ASCII-path launcher for BepInEx 5 / Unity 2019.2 Mono x64 installations in non-ASCII directories; preserve the existing loader and settings.
- Diagnose the newest root preloader log, including early Harmony stack-trace initialization failure.
- Keep MelonLoader-only command-line flags out of the BepInEx launcher.

## 0.4.0 — Unity 6.6 Mono

- Add a pinned MelonLoader 0.7.3 / Jettcodey 4.15.0 configuration for Unity 6000.6 Mono x64.
- Preserve full 64-bit scene IDs with bounded, reversible Explorer tokens; keep the game assemblies untouched.
- Generate a launcher that temporarily maps an unused drive letter to handle non-ASCII folder paths and removes its own mapping on normal exit.
- Guard compatibility reference DLLs against changes after preview and block writes while the game runs through a drive alias.
- Keep Unity 6.3 compatibility and existing loader selection; do not migrate existing BepInEx installations automatically.

## 0.3.0 — Altiveil / Wails

- Adopt Apache-2.0 for original installer code; keep dependency licenses separate.
- Validate transaction journal structure, duplicate paths, actions and hashes before recovery.
- Reject directories at file destinations before any transaction writes.
- Drain rejected worker output on shutdown; show startup errors without requiring a console.
- Clear stale game detection after failed reinspection and derive UI/resource versions from the engine version.
- Add checked formatting and static analysis; revise the public README and packaging allowlist.

- Replace the distributed Qt GUI with Wails 3, Go and a local Web UI.
- Use a taller dark window with bounded log scrolling and explicit sinai-dev/yukieiji attribution.
- Introduce Altiveil branding, Windows product metadata and application icon.
- Keep the installation engine behind a bounded, sequential private protocol.
- Consume preview capabilities once, reject stale/replayed plans and overlapping calls.
- Add protocol/state tests, packaged installation/rollback tests and engineering invariants.
- Build GUI and CLI executables plus a clean source archive and dependency notices.

## 0.2.0

- Qt frontend with a shared rounded outline, attached STEP tabs, and integrated log area.
- EXE/folder drag-and-drop, inline errors, bounded readable activity log, and exportable change plans.
- Single-file Windows GUI EXE; separate lightweight single-file CLI.
- Application icon, Windows version metadata, checksums, clean source archive, and embedded third-party notices.
- Pinned build dependencies and Windows CI artifacts. CI does not publish releases automatically.

## 0.1.0

- Initial Windows Mono/IL2CPP detection, nine package profiles, transaction backup/rollback, and log diagnosis.
- Unity 6000.3 / BepInEx 5 Mono SceneHandle compatibility preparation.
