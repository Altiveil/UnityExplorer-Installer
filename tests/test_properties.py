"""Property-based and deterministic boundary invariants for paths and manifests."""

import tempfile
import unittest
from pathlib import Path

from ueinstaller.core import InstallerError, safe_path, validate_manifest

try:
    from hypothesis import given, settings
    from hypothesis import strategies as st
except ImportError:
    given = None
    settings = None
    st = None


HOSTILE_CANDIDATES = (
    "",
    ".",
    "..",
    "../escape.dll",
    "a/../../b",
    "C:\\Windows\\System32\\cmd.exe",
    "\\\\?\\C:\\evil",
    "plugins\\CON",
    "plugins\\NUL.txt",
    "plugins\\COM1",
    "plugins\\trail.",
    "plugins\\trail ",
    "plugins\\a:ads",
    "plugins\\null\x00byte",
    "plugins//double",
)


if st is not None:
    HOSTILE_PATH_TOKENS = st.sampled_from(
        [
            "..",
            ".",
            "/",
            "\\",
            ":",
            "\x00",
            "C:",
            "\\\\?\\",
            "CON",
            "NUL",
            "COM1",
            "a.",
            "a ",
            "x:stream",
        ]
    )
    PATH_STRATEGY = st.one_of(
        st.text(max_size=120),
        st.lists(
            st.one_of(HOSTILE_PATH_TOKENS, st.text(min_size=1, max_size=12)),
            min_size=1,
            max_size=8,
        ).map("".join),
    )


class PropertyInvariants(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name).resolve()
        cls.manifest_path = cls.root / ".ue-installer/history/tx-1/manifest.json"
        cls.manifest_path.parent.mkdir(parents=True, exist_ok=True)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_hostile_path_vectors_never_escape_root(self):
        for candidate in HOSTILE_CANDIDATES:
            with self.subTest(candidate=candidate), self.assertRaises(InstallerError):
                safe_path(self.root, candidate)

    def test_manifest_mutations_always_rejected_without_hypothesis(self):
        base = {
            "id": "tx-1",
            "status": "installed",
            "created": 1700000000,
            "game": {"root": str(self.root), "exe": str(self.root / "Game.exe")},
            "files": [{"path": "a.txt", "action": "add", "before": None, "after": "1" * 64}],
        }
        validate_manifest(self.root, self.manifest_path, base)
        for field, bad_value in (
            ("id", "wrong-id"),
            ("status", "unknown"),
            ("created", -1),
            ("created", True),
            ("game", {}),
            ("files", "not-a-list"),
        ):
            mutated = dict(base)
            mutated[field] = bad_value
            with (
                self.subTest(field=field, bad_value=bad_value),
                self.assertRaises((ValueError, TypeError, KeyError, InstallerError)),
            ):
                validate_manifest(self.root, self.manifest_path, mutated)

    if st is not None:

        @settings(max_examples=400, deadline=None)
        @given(PATH_STRATEGY)
        def test_safe_path_never_escapes_root(self, candidate):
            try:
                resolved = safe_path(self.root, candidate)
            except InstallerError:
                return
            self.assertTrue(resolved.resolve().is_relative_to(self.root))
            self.assertNotEqual(resolved.resolve(), self.root)

        @settings(max_examples=300, deadline=None)
        @given(
            field=st.sampled_from(["id", "status", "created", "game", "files"]),
            bad_value=st.one_of(
                st.none(),
                st.booleans(),
                st.integers(min_value=-5, max_value=5),
                st.text(max_size=40),
                st.lists(st.text(max_size=20), max_size=3),
                st.dictionaries(st.text(max_size=10), st.text(max_size=20), max_size=3),
            ),
        )
        def test_validate_manifest_rejects_targeted_mutations(self, field, bad_value):
            payload = {
                "id": "tx-1",
                "status": "installed",
                "created": 1700000000,
                "game": {"root": str(self.root), "exe": str(self.root / "Game.exe")},
                "files": [{"path": "a.txt", "action": "add", "before": None, "after": "1" * 64}],
            }
            payload[field] = bad_value
            if field == "id" and bad_value == "tx-1":
                return
            if field == "status" and bad_value in (
                "installing",
                "installed",
                "rolling-back",
                "rolled-back",
                "recovery-required",
            ):
                return
            if field == "created" and type(bad_value) is int and bad_value >= 0:
                return
            try:
                validate_manifest(self.root, self.manifest_path, payload)
            except (ValueError, TypeError, KeyError, InstallerError):
                return
            self.fail(f"Mutated manifest field {field}={bad_value!r} unexpectedly accepted")


if __name__ == "__main__":
    unittest.main()
