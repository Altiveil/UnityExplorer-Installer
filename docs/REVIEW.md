# Release review checklist

This checklist describes checks to perform before a release. It is not a record of completed tests.

## Source and packaging

- Keep the source archive limited to release sources and dependency notices.
- Exclude game files, saves, personal paths, private specifications, credentials, and local validation artifacts.
- Keep LICENSE, NOTICE, THIRD_PARTY_NOTICES.md, and applicable dependency notices.
- Match the version tag, executable metadata, source archive, and release manifest.
- Generate SHA256SUMS.txt from the final files, after signing if signing is used.

## Functional checks

- Run the build's formatting, expanded Ruff static-analysis (`B, UP, SIM, S`), Go `-race`/`vet`/Fuzz, and automated test steps.
- Check GUI selection, preview, confirmation, failure recovery, structured diagnosis modal, and history inspection modal.
- Check that diagnostic failures preserve the appropriate preview or completion state, and timed-out read-only calls release busy state cleanly.
- Check installation, read-only attribute preservation, crash recovery, and rollback in disposable fixtures; preserve unrelated and user-edited files.
- Check packaged GUI/engine communication and packaged CLI `inspect` / `plan` / `--replace` / `install` / `history` / `diagnose` / `rollback` commands.
- Keep automated checks, native UI checks, and runtime compatibility checks distinct.

## Limits

Do not describe tests as a mathematical proof or universal compatibility guarantee.
Concurrent external writes, forced termination, hardware failures, and unsupported Unity/runtime combinations require separate consideration.

See [the engineering contract](ENGINEERING.md) and [release preparation](RELEASING.md).
