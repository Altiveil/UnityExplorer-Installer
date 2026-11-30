# Engineering contract — Altiveil

This document defines implementation contracts and limitations, not mathematical proof or universal
compatibility. The scope is Windows Unity games supported by catalog.json.
Unsupported, ambiguous, or conflicting configurations stop before installation.

Unity 6000.6 Mono x64 has a separately pinned MelonLoader/Explorer recipe.
The adapter preserves all 64 entity-ID bits in a bijection with bounded,
non-reused Explorer tokens; it never uses a truncated integer as a Unity ID.
The target reference DLL hashes are checked again before committing the plan.
The launcher uses a temporary DOS drive alias for Unicode paths, checks for an
already-running executable, and removes only its exact mapping after the child
exits. Forced termination can prevent cleanup; no global OS configuration changes
or game-assembly rewrites are used. See [the runtime scope](UNITY66.md).

## Architecture and trust boundaries

The Wails 3/Go host embeds local HTML/CSS/JavaScript and a frozen Python engine.
Qt is not loaded or distributed. Python is bundled; the end user does not install
it. WebView2 is an OS runtime dependency. The GUI loads no remote page, script,
font or analytics. Downloads occur only in the installation engine.

The host calls a fixed operation allowlist (`hello`, `inspect`, `prepare`, `install`, `discard`, `diagnose`, `history`, `rollback`) through a private stdin/stdout pipe.
It never invokes a shell. Request IDs bind responses and logs to the active call.
The maximum request is 64 KiB; the maximum response frame is 32 MiB. Invalid
framing closes the logical channel. There is no automatic retry of a mutation.
Go's compare-and-swap rejects overlapping GUI operations, while an OS file lock
serializes transactions from different installer processes targeting one game.

Read-only and staging calls (`hello`, `inspect`, `diagnose`, `history`, `discard`,
and `prepare`) enforce Go `CallContext` deadlines (90 s for fast checks, 360 s
for `prepare`, matched inside Python by a shared 330 s `prepare` budget and
`read1` chunked transfer deadlines). Timed-out read-only/staging calls explicitly
terminate their bundled process tree and wait up to a bounded 5 s drain before
releasing `busy`, and subsequent non-`install` calls can respawn a clean worker
without re-authorizing consumed capability tokens. Windows Job Objects group child
processes **without** `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`, so a GUI crash never
terminates an in-flight `install` or `rollback` filesystem transaction.

## Invariants

Let P be a prepared plan, C its 256-bit random capability, H SHA-256, and F the
set of files listed in P. The worker owns P; the GUI receives no staging paths.

1. Install is permitted only if C equals the current capability and confirmation
   is literally true. C is consumed before any call to the installer, including
   calls that fail. A repeated request cannot replay the plan.
2. Preparing or inspecting a new game revokes the previous plan. The UI also
   revokes its capability on any path or option edit. The worker cleans staged
   files on discard, consumed-plan completion, and normal pipe EOF.
3. Before mutation, for every f in F, H(current(f)) equals P.before(f) and
   H(staged(f)) equals P.after(f). The game executable hash and detection result
   are revalidated. A mismatch requires a fresh preview.
4. Backups are completed and verified before writes, recording original
   read-only flags (`before_readonly`) before snapshotting the journal. Regular
   non-symlink files have read-only bits cleared before temporary write/replace,
   transient Windows sharing/access locks (`WinError 5/32`) use bounded short
   backoff, each destination is replaced through a same-directory temporary file
   and `os.replace`, and rollback restores original read-only attributes. A
   journal records progress intent and terminal status. An ordinary failure
   attempts rollback; unsuccessful recovery is recorded as `recovery-required`.
5. Journal status, ID, timestamp, executable location, file actions, unique paths,
   optional `before_readonly` boolean, and SHA-256 syntax are validated before
   recovery. File destinations must be regular files or absent; directories are
   not treated as missing files. `history` inspects multi-generation chains and
   lock activity non-destructively. Rollback verifies every affected destination
   and backup before making changes. A post-install user edit blocks rollback
   rather than being silently lost.
6. Path traversal, Windows aliases, junctions, symlinks, duplicate ZIP paths,
   file/directory collisions, unexpected payload roots, malformed custom catalogs,
   and bounded archive expansion are rejected. `running_game` checks active
   executables inside the transaction lock using Win32 `CreateToolhelp32Snapshot`.
7. Installation success means file placement succeeded. Runtime success requires
   the UnityExplorer initialization marker in the newest loader session of a
   fresh game log (isolating appended sessions and reporting launcher diagnostics
   separately); the UI does not conflate these two predicates. Activity log
   retention in the GUI enforces an 8 MiB UTF-8 byte budget so `SaveReport`
   remains within its 16 MiB cap.

## Limitations

Automated tests are not exhaustive proofs. No guarantee is made for arbitrary future
Unity versions, third-party modifications, malicious concurrent filesystem writers,
hardware failure or forced process termination. The lock coordinates this
installer, not arbitrary software. os.replace is per-file atomic; a multi-file
transaction is recoverable, not globally atomic. A crash may leave temporary files
and an unfinished journal; rollback checks the journal before recovery. Closing
the window during an active operation is blocked, but OS termination cannot be
prevented. GUI initialization also depends on a functioning WebView2 runtime.

Release validation must distinguish automated tests, native UI smoke tests,
real-game runtime tests and untested platforms. Never label a release universally
compatible merely because the catalog contains a matching profile.
