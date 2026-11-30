import json
import io
import hashlib
import urllib.request
import os
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from ueinstaller.core import (
    Game,
    InstallerError,
    Plan,
    choose_profile,
    choose_explorer,
    detect,
    diagnose,
    install,
    load_catalog,
    log_findings,
    needs_mono_path_launcher,
    pe_arch,
    prepare,
    player_log_path,
    rollback,
    safe_path,
    sha,
    unpack,
    copy_bounded,
    Downloads,
    SecureRedirect,
    validate_download_url,
)


def fake_pe(path, machine=0x8664):
    data = bytearray(256)
    data[:2] = b"MZ"
    struct.pack_into("<I", data, 60, 128)
    data[128:132] = b"PE\0\0"
    struct.pack_into("<H", data, 132, machine)
    Path(path).write_bytes(data)


class InstallerTests(unittest.TestCase):
    def test_transfer_exact_limit_and_no_over_budget_write(self):
        output = io.BytesIO()
        count, digest = copy_bounded(io.BytesIO(b"abc"), output, 3)
        self.assertEqual((count, digest), (3, hashlib.sha256(b"abc").hexdigest()))
        output = io.BytesIO()
        with self.assertRaises(InstallerError):
            copy_bounded(io.BytesIO(b"abcd"), output, 3)
        self.assertLessEqual(len(output.getvalue()), 3)

    def test_redirect_rejects_intermediate_downgrade_and_unknown_host(self):
        handler = SecureRedirect()
        request = urllib.request.Request("https://github.com/a")
        for url in (
            "http://github.com/a",
            "https://127.0.0.1/a",
            "https://github.com.evil/a",
            "https://user@github.com/a",
            "https://github.com:444/a",
        ):
            with self.subTest(url=url), self.assertRaises(InstallerError):
                handler.redirect_request(request, None, 302, "Found", {}, url)
        validate_download_url("https://release-assets.githubusercontent.com/a")

    def test_download_stream_hash_failure_keeps_cache_and_cleans_part(self):
        client = Downloads(self.root / "cache", log=lambda _: None)
        url = "https://github.com/test/archive.zip"
        cached = client.cache / (hashlib.sha256(url.encode()).hexdigest() + ".zip")
        cached.write_bytes(b"old")

        def transfer(url, target, limit):
            return copy_bounded(io.BytesIO(b"new"), target, limit)

        with patch.object(client, "transfer", side_effect=transfer):
            with self.assertRaises(InstallerError):
                client.download(url, "sha256:" + "0" * 64)
            self.assertEqual(cached.read_bytes(), b"old")
            self.assertEqual(list(client.cache.glob("*.part")), [])
            client.download(url, "sha256:" + hashlib.sha256(b"new").hexdigest())
        self.assertEqual(cached.read_bytes(), b"new")

    def test_zip_actual_budget_enforced_before_excess_write(self):
        archive = self.root / "large.zip"
        with zipfile.ZipFile(archive, "w") as z:
            z.writestr("plugins/UnityExplorer.BIE5.Mono.dll", b"a" * 20)
        stage = self.root / "unpacked"
        with patch("ueinstaller.core.MAX_ENTRY", 10), self.assertRaises(InstallerError):
            unpack(archive, stage, "explorer", self.recipe)
        self.assertLessEqual(sum(p.stat().st_size for p in stage.rglob("*") if p.is_file()), 10)

    def test_log_window_has_no_overlap_and_reports_omission(self):
        log = self.root / "BepInEx/LogOutput.log"
        log.parent.mkdir()
        for size in (100, 256 * 1024, 300 * 1024, 600 * 1024):
            log.write_bytes(b"x" * size)
            with (
                patch("ueinstaller.core.player_log_path", return_value=None),
                patch("ueinstaller.core.log_findings", return_value=[]) as classify,
            ):
                result = diagnose(self.root)["logs"][0]
            self.assertEqual(len(classify.call_args.args[0]), min(size, 512 * 1024) + 1)
            self.assertEqual(result["omitted_bytes"], max(0, size - 512 * 1024))

    def test_mono_path_launcher_scope(self):
        game = detect(self.root)
        game.root = str(self.root / "日本語")
        game.unity = "2019.2.10f1"
        self.assertTrue(needs_mono_path_launcher(game, "bep5-mono"))
        for field, value in (
            ("root", "C:/ascii"),
            ("arch", "x86"),
            ("backend", "il2cpp"),
            ("unity", "2019.3.0f1"),
            ("unity", "6000.6.0f1"),
        ):
            old = getattr(game, field)
            setattr(game, field, value)
            self.assertFalse(needs_mono_path_launcher(game, "bep5-mono"))
            setattr(game, field, old)
        self.assertFalse(needs_mono_path_launcher(game, "bep6-mono"))

    def test_early_preloader_log_diagnosis(self):
        signature = (
            "NullReferenceException StackTraceFixes.OnILChainRefresh HarmonyInteropFix.Apply"
        )
        older = self.root / "preloader_old.log"
        latest = self.root / "preloader_new.log"
        older.write_text("old error", encoding="utf-8")
        latest.write_text(signature, encoding="utf-8")
        os.utime(older, (100, 100))
        with patch("ueinstaller.core.player_log_path", return_value=None):
            logs = diagnose(self.root)["logs"]
        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0]["path"], str(latest))
        self.assertEqual(logs[0]["findings"][0]["code"], "harmony-stacktrace-preloader")
        self.assertFalse(logs[0]["ui_initialized"])
        self.assertEqual(log_findings(signature.replace("HarmonyInteropFix.Apply", "")), [])

    def test_unity66_bundled_sources_stop_before_downloading(self):
        game = detect(self.root)
        game.unity = "6000.6.0f1"
        for source in set(load_catalog()["explorer_sources"]) - {"jettcodey-unity66"}:
            with (
                self.subTest(source=source),
                patch("ueinstaller.core.detect", return_value=game),
                patch("ueinstaller.core.Downloads") as downloads,
            ):
                with self.assertRaises(InstallerError):
                    prepare(self.root, explorer_source=source)
                downloads.assert_not_called()
        self.assertFalse((self.root / "BepInEx").exists())

    def test_unity66_auto_selection_is_bounded_and_preserves_existing_loader(self):
        game = detect(self.root)
        game.unity = "6000.6.0f1"
        catalog = load_catalog()
        profile, recipe = choose_profile(game, "auto", catalog)
        self.assertEqual(profile, "melon-modern-mono")
        self.assertEqual(
            choose_explorer(game, profile, recipe, catalog, "default", "latest")[1]["id"],
            "jettcodey-unity66",
        )
        for version, arch in [
            ("6000.3.7f1", "x64"),
            ("6000.7.0f1", "x64"),
            ("6000.6.0f1", "x86"),
            ("unknown", "x64"),
        ]:
            game.unity, game.arch = version, arch
            with self.assertRaises(InstallerError):
                choose_explorer(game, profile, recipe, catalog, "jettcodey-unity66", "latest")
        game.unity, game.arch, game.profile = "6000.6.0f1", "x64", "bep5-mono"
        self.assertEqual(choose_profile(game, "auto", catalog)[0], "bep5-mono")
        with self.assertRaises(InstallerError):
            choose_profile(game, "melon-modern-mono", catalog)

    def test_unity66_requires_compat_and_pinned_loader_before_download(self):
        game = detect(self.root)
        game.unity = "6000.6.0f1"
        with (
            patch("ueinstaller.core.detect", return_value=game),
            patch("ueinstaller.core.Downloads") as downloads,
        ):
            for options in (
                {"compat": False},
                {"loader_tag": "v0.5.7"},
                {"explorer_zip": "arbitrary.zip"},
            ):
                with self.assertRaises(InstallerError):
                    prepare(self.root, **options)
            downloads.assert_not_called()

    def test_compat_reference_change_rejects_install(self):
        reference = self.data / "Managed/UnityEngine.CoreModule.dll"
        reference.write_bytes(b"original-api")
        plan = self.plan({"UserLibs/Adapter.dll": b"adapter"})
        plan.guards = {reference.relative_to(self.root).as_posix(): sha(reference)}
        reference.write_bytes(b"different-api")
        with (
            patch("ueinstaller.core.running_game", return_value=False),
            self.assertRaisesRegex(InstallerError, "参照DLL"),
        ):
            install(plan)
        self.assertFalse((self.root / "UserLibs/Adapter.dll").exists())

    def test_current_melon_mono_is_detected(self):
        dll = self.root / "MelonLoader/net35/MelonLoader.dll"
        dll.parent.mkdir(parents=True)
        dll.write_bytes(b"loader")
        with patch(
            "ueinstaller.core.file_version",
            side_effect=lambda p: "0.7.3.0" if Path(p) == dll else "unknown",
        ):
            game = detect(self.root)
        self.assertEqual(game.profile, "melon-modern-mono")

    def test_player_log_is_discovered_and_classified(self):
        local = Path(self.temp.name) / "AppData/Local"
        log = local.parent / "LocalLow/会社/製品/Player.log"
        log.parent.mkdir(parents=True)
        (self.data / "app.info").write_text("会社\n製品\n", encoding="utf-8")
        log.write_text(
            "System.ExecutionEngineException: String conversion error: Illegal byte sequence\n"
            "RuntimeAssembly.get_code_base\n",
            encoding="utf-8",
        )
        with patch.dict(os.environ, {"LOCALAPPDATA": str(local)}):
            result = diagnose(self.root)["logs"]
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["path"], str(log))
        self.assertEqual(result[0]["findings"][0]["code"], "mono-codebase-encoding")
        self.assertEqual(result[0]["status"], "not-confirmed")

    def test_player_log_rejects_untrusted_metadata(self):
        with patch.dict(os.environ, {"LOCALAPPDATA": str(Path(self.temp.name) / "Local")}):
            for value in (
                "../elsewhere\ngame",
                "company\n..",
                "C:\\test\ngame",
                "company\nCON",
                "x" * 8193,
            ):
                with self.subTest(value=value[:30]):
                    (self.data / "app.info").write_text(value, encoding="utf-8")
                    self.assertIsNone(player_log_path(self.root))

    def test_native_crash_and_scene_layout_signatures(self):
        cases = {
            "early-entrypoint-coroutine": "StartCoroutineManaged2_Injected\nUnityEngine.Application:.cctor",
            "scene-handle-layout-incompatible": "NullReferenceException\nUniverseLib.Utility.UnityHelpers.ToSceneHandle",
        }
        for code, text in cases.items():
            self.assertEqual([f["code"] for f in log_findings(text)], [code])
        for text in (
            "StartCoroutineManaged2",
            "UnityHelpers.ToSceneHandle",
            "Illegal byte sequence",
        ):
            self.assertEqual(log_findings(text), [])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "game"
        self.root.mkdir()
        fake_pe(self.root / "Game.exe")
        self.data = self.root / "Game_Data"
        (self.data / "Managed").mkdir(parents=True)
        (self.data / "Managed/Assembly-CSharp.dll").write_bytes(b"game")
        (self.data / "globalgamemanagers").write_bytes(b"\0\0 2021.3.25f1\0")
        self.recipe = load_catalog()["profiles"]["bep5-mono"]

    def plan(self, mapping):
        stage = Path(self.temp.name) / "stage"
        stage.mkdir(exist_ok=True)
        rows = []
        for rel, content in mapping.items():
            source = stage / rel
            source.parent.mkdir(parents=True, exist_ok=True)
            source.write_bytes(content)
            dest = self.root / rel
            old = sha(dest) if dest.exists() else None
            new = sha(source)
            rows.append(
                {
                    "path": rel,
                    "source": str(source),
                    "before": old,
                    "after": new,
                    "action": "unchanged" if old == new else "replace" if old else "add",
                    "size": len(content),
                }
            )
        game = detect(self.root)
        return Plan(game, "bep5-mono", [], rows, [], str(stage), sha(game.exe))

    def test_detect_mono_arch_and_version(self):
        game = detect(self.root)
        self.assertEqual((game.backend, game.arch, game.unity), ("mono", "x64", "2021.3.25f1"))
        fake_pe(self.root / "Game.exe", 0x14C)
        self.assertEqual(pe_arch(self.root / "Game.exe"), "x86")

    def test_il2cpp_and_ambiguous(self):
        (self.root / "GameAssembly.dll").write_bytes(b"native")
        metadata = self.data / "il2cpp_data/Metadata/global-metadata.dat"
        metadata.parent.mkdir(parents=True)
        metadata.write_bytes(b"metadata")
        with self.assertRaises(InstallerError):
            detect(self.root)
        (self.data / "Managed/Assembly-CSharp.dll").unlink()
        self.assertEqual(detect(self.root).backend, "il2cpp")

    def test_multiple_games_require_exe(self):
        fake_pe(self.root / "Another.exe")
        (self.root / "Another_Data").mkdir()
        with self.assertRaises(InstallerError):
            detect(self.root)
        self.assertEqual(detect(self.root / "Game.exe").backend, "mono")

    def test_existing_bep5(self):
        (self.root / "BepInEx/core").mkdir(parents=True)
        dll = self.root / "BepInEx/core/BepInEx.dll"
        dll.write_bytes(b"x")
        with patch(
            "ueinstaller.core.file_version",
            side_effect=lambda p: "5.4.23.6" if Path(p) == dll else "unknown",
        ):
            self.assertEqual(detect(self.root).profile, "bep5-mono")

    def test_existing_bep6_and_mismatch(self):
        (self.root / "BepInEx/core").mkdir(parents=True)
        dll = self.root / "BepInEx/core/BepInEx.Unity.Mono.dll"
        dll.write_bytes(b"x")
        self.assertEqual(detect(self.root).profile, "bep6-mono")
        dll.rename(dll.with_name("BepInEx.Unity.IL2CPP.dll"))
        with self.assertRaises(InstallerError):
            detect(self.root)

    def test_mixed_loaders_blocked(self):
        (self.root / "BepInEx").mkdir()
        (self.root / "MelonLoader").mkdir()
        with self.assertRaises(InstallerError):
            detect(self.root)

    def test_unknown_proxy_blocked(self):
        (self.root / "version.dll").write_bytes(b"other-mod")
        with self.assertRaises(InstallerError):
            detect(self.root)

    def test_profile_matrix(self):
        catalog = load_catalog()
        game = detect(self.root)
        self.assertEqual(choose_profile(game, "auto", catalog)[0], "bep5-mono")
        for name, recipe in catalog["profiles"].items():
            g = Game(game.root, game.exe, game.data, recipe["backend"], "x64", "2021.3", name)
            self.assertEqual(choose_profile(g, "auto", catalog)[0], name)
        with self.assertRaises(InstallerError):
            choose_profile(game, "bep6-il2cpp", catalog)
        game.profile = "bep5-mono"
        with self.assertRaises(InstallerError):
            choose_profile(game, "bep6-mono", catalog)

    def test_windows_path_escape_and_aliases(self):
        for rel in (
            "../evil",
            "/evil",
            "C:/evil",
            "a/../../evil",
            "a:ads",
            "CON.dll",
            "a/aux",
            "a./b",
            "a /b",
            "a//b",
            "a\\..\\b",
        ):
            with self.subTest(rel=rel), self.assertRaises(InstallerError):
                safe_path(self.root, rel)

    def test_zip_traversal_and_duplicates(self):
        archive = Path(self.temp.name) / "bad.zip"
        for names in (["../oops"], ["plugins/a.dll", "plugins/A.dll"], ["Game.exe"]):
            with zipfile.ZipFile(archive, "w") as z:
                for name in names:
                    z.writestr(name, b"bad")
            with self.assertRaises(InstallerError):
                unpack(
                    archive,
                    Path(self.temp.name) / ("out" + str(len(names))),
                    "explorer",
                    self.recipe,
                )

    def test_install_rollback_and_original_preserved(self):
        original = sha(self.data / "Managed/Assembly-CSharp.dll")
        plan = self.plan({"BepInEx/plugins/test.dll": b"plugin"})
        with patch("ueinstaller.core.running_game", return_value=False):
            result = install(plan, log=lambda _: None)
            self.assertEqual(result["status"], "installed")
            self.assertEqual(sha(self.data / "Managed/Assembly-CSharp.dll"), original)
            self.assertEqual(rollback(self.root)["status"], "rolled-back")
            self.assertFalse((self.root / "BepInEx/plugins/test.dll").exists())

    def test_replace_requires_permission_and_restores(self):
        target = self.root / "custom.txt"
        target.write_bytes(b"before")
        plan = self.plan({"custom.txt": b"after"})
        with patch("ueinstaller.core.running_game", return_value=False):
            with self.assertRaises(InstallerError):
                install(plan)
            install(plan, replace=True, log=lambda _: None)
            rollback(self.root)
        self.assertEqual(target.read_bytes(), b"before")

    def test_user_edit_blocks_entire_rollback(self):
        plan = self.plan({"a.txt": b"a", "b.txt": b"b"})
        with patch("ueinstaller.core.running_game", return_value=False):
            install(plan, log=lambda _: None)
            (self.root / "b.txt").write_bytes(b"user")
            with self.assertRaises(InstallerError):
                rollback(self.root)
        self.assertEqual((self.root / "a.txt").read_bytes(), b"a")

    def test_corrupted_journal_is_rejected_before_rollback(self):
        plan = self.plan({"a.txt": b"installed"})
        with patch("ueinstaller.core.running_game", return_value=False):
            result = install(plan, log=lambda _: None)
            path = Path(result["manifest"])
            original = json.loads(path.read_text(encoding="utf-8"))
            mutations = [
                lambda value: value.update(status="unknown"),
                lambda value: value["files"].append(dict(value["files"][0])),
                lambda value: value["files"][0].update(action="replace"),
                lambda value: value["files"][0].update(after="invalid-hash"),
                lambda value: value.update(created=float("nan")),
            ]
            for mutate in mutations:
                value = json.loads(json.dumps(original))
                mutate(value)
                path.write_text(json.dumps(value), encoding="utf-8")
                with self.assertRaises(InstallerError):
                    rollback(self.root)
                self.assertEqual((self.root / "a.txt").read_bytes(), b"installed")

    def test_directory_at_destination_blocks_all_writes(self):
        plan = self.plan({"a.txt": b"a", "b.txt": b"b"})
        (self.root / "b.txt").mkdir()
        with (
            patch("ueinstaller.core.running_game", return_value=False),
            self.assertRaises(InstallerError),
        ):
            install(plan, log=lambda _: None)
        self.assertFalse((self.root / "a.txt").exists())

    def test_rollback_does_not_treat_directory_as_missing(self):
        plan = self.plan({"a.txt": b"a", "b.txt": b"b"})
        with patch("ueinstaller.core.running_game", return_value=False):
            install(plan, log=lambda _: None)
            (self.root / "b.txt").unlink()
            (self.root / "b.txt").mkdir()
            with self.assertRaises(InstallerError):
                rollback(self.root)
        self.assertEqual((self.root / "a.txt").read_bytes(), b"a")

    def test_corrupted_restore_copy_never_replaces_destination(self):
        target = self.root / "custom.txt"
        target.write_bytes(b"original")
        plan = self.plan({"custom.txt": b"installed"})
        with patch("ueinstaller.core.running_game", return_value=False):
            install(plan, replace=True, log=lambda _: None)
            with (
                patch(
                    "ueinstaller.core.shutil.copy2",
                    side_effect=lambda src, dst: Path(dst).write_bytes(b"corrupt"),
                ),
                self.assertRaises(InstallerError),
            ):
                rollback(self.root)
        self.assertEqual(target.read_bytes(), b"installed")
        self.assertFalse(list(self.root.glob("*.ue-restore-*")))

    def test_plan_staleness_blocks_write(self):
        plan = self.plan({"a.txt": b"a"})
        (self.root / "a.txt").write_bytes(b"new-owner")
        with (
            patch("ueinstaller.core.running_game", return_value=False),
            self.assertRaises(InstallerError),
        ):
            install(plan)
        self.assertEqual((self.root / "a.txt").read_bytes(), b"new-owner")

    def test_failure_rolls_back_completed_files(self):
        plan = self.plan({"a.txt": b"a", "b.txt": b"b"})
        real = os.replace

        def fail(src, dst):
            if Path(dst).name == "b.txt":
                raise OSError("injected disk failure")
            return real(src, dst)

        with (
            patch("ueinstaller.core.running_game", return_value=False),
            patch("ueinstaller.core.os.replace", side_effect=fail),
            self.assertRaises(OSError),
        ):
            install(plan, log=lambda _: None)
        self.assertFalse((self.root / "a.txt").exists())
        self.assertFalse((self.root / "b.txt").exists())

    def test_modified_backup_blocks_restore(self):
        (self.root / "a.txt").write_bytes(b"before")
        plan = self.plan({"a.txt": b"after"})
        with patch("ueinstaller.core.running_game", return_value=False):
            result = install(plan, replace=True, log=lambda _: None)
            backup = Path(result["manifest"]).parent / "backup/a.txt"
            backup.write_bytes(b"tampered")
            with self.assertRaises(InstallerError):
                rollback(self.root)
        self.assertEqual((self.root / "a.txt").read_bytes(), b"after")

    def test_running_game_blocks_install(self):
        plan = self.plan({"a.txt": b"a"})
        with (
            patch("ueinstaller.core.running_game", return_value=True),
            self.assertRaises(InstallerError),
        ):
            install(plan)
        self.assertFalse((self.root / "a.txt").exists())

    def test_generated_config_after_rollback_allows_reinstall(self):
        plan = self.plan({"BepInEx/core/test.dll": b"loader"})
        with patch("ueinstaller.core.running_game", return_value=False):
            install(plan, log=lambda _: None)
            config = self.root / "BepInEx/config/BepInEx.cfg"
            config.parent.mkdir(parents=True)
            config.write_text("generated")
            rollback(self.root)
        self.assertIsNone(detect(self.root).profile)
        self.assertEqual(config.read_text(), "generated")

    def test_wrong_explorer_generation_rejected(self):
        archive = Path(self.temp.name) / "wrong.zip"
        with zipfile.ZipFile(archive, "w") as z:
            z.writestr("plugins/UnityExplorer.BIE6.Mono.dll", b"wrong")
            z.writestr("plugins/UniverseLib.Mono.dll", b"dependency")
        with self.assertRaises(InstallerError):
            unpack(archive, Path(self.temp.name) / "wrong-out", "explorer", self.recipe)

    def test_diagnosis_distinguishes_success_from_exception(self):
        log = self.root / "BepInEx/LogOutput.log"
        log.parent.mkdir()
        log.write_text(
            "UnityExplorer 4.13.6 (Mono) initialized.\nMissingMethodException: Scene.get_handle()",
            encoding="utf-8",
        )
        result = diagnose(self.root)["logs"][0]
        self.assertTrue(result["ui_initialized"])
        self.assertEqual(result["status"], "initialized-with-warnings")
        self.assertTrue(result["hints"])
        log.write_text("UnityExplorerPlus 1.3.0 (Mono) initialized.", encoding="utf-8")
        self.assertEqual(diagnose(self.root)["logs"][0]["status"], "initialized")
        log.write_text("UnityExplorerPlus 1.3.0 initializing...", encoding="utf-8")
        self.assertFalse(diagnose(self.root)["logs"][0]["ui_initialized"])

    def test_universelib_initialization_is_not_ui_success(self):
        log = self.root / "BepInEx/LogOutput.log"
        log.parent.mkdir()
        log.write_text(
            "[Message:UnityExplorer] [UniverseLib] UniverseLib 1.6.2 initialized.\nCreating UI...\nMissingMethodException",
            encoding="utf-8",
        )
        self.assertFalse(diagnose(self.root)["logs"][0]["ui_initialized"])

    def test_audited_sources_pin_version_and_hash(self):
        catalog = load_catalog()
        game = detect(self.root)
        for source_id, source in catalog["explorer_sources"].items():
            with self.subTest(source=source_id):
                game.unity = "6000.6.0f1" if source_id == "jettcodey-unity66" else "2021.3.25f1"
                profile = "melon-modern-mono" if source_id == "jettcodey-unity66" else "bep5-mono"
                recipe, selected, digest = choose_explorer(
                    game, profile, catalog["profiles"][profile], catalog, source_id, "latest"
                )
                self.assertEqual(selected["tag"], source["tag"])
                self.assertRegex(digest, r"^[0-9a-f]{64}$")
                self.assertIn("dll", recipe)
        recipe, _, _ = choose_explorer(
            game, "bep5-mono", self.recipe, catalog, "aldelaro5", "v5.0.2"
        )
        self.assertEqual(recipe["dll"], "UnityExplorer.BepInEx5.Mono.dll")
        self.assertEqual(recipe["extra_dependencies"], ["mcs.dll", "Tomlet.dll"])

    def test_unreviewed_source_version_and_profile_are_rejected(self):
        catalog = load_catalog()
        game = detect(self.root)
        for source, profile, tag in (
            ("missing", "bep5-mono", "latest"),
            ("jettcodey", "bep5-mono", "v999"),
            ("sinai", "bep6-mono", "latest"),
        ):
            with (
                self.subTest(source=source, profile=profile, tag=tag),
                self.assertRaises(InstallerError),
            ):
                choose_explorer(game, profile, self.recipe, catalog, source, tag)

    def test_source_unity_limits_fail_closed(self):
        game = detect(self.root)
        for source in ("sinai", "aldelaro5", "plus"):
            for version in ("unknown", "6000.3.16f1"):
                with self.subTest(source=source, version=version):
                    game.unity = version
                    with self.assertRaises(InstallerError):
                        choose_explorer(
                            game, "bep5-mono", self.recipe, load_catalog(), source, "latest"
                        )

    def test_custom_legacy_catalog_remains_supported(self):
        catalog = {"profiles": load_catalog()["profiles"], "explorer_repo": "example/repo"}
        game = detect(self.root)
        _, source, digest = choose_explorer(
            game, "bep5-mono", self.recipe, catalog, "default", "v1"
        )
        self.assertEqual(source, {"repo": "example/repo", "tag": "v1"})
        self.assertIsNone(digest)
        with self.assertRaises(InstallerError):
            choose_explorer(game, "bep5-mono", self.recipe, catalog, "jettcodey", "latest")

    def test_selected_source_rejects_tampered_manual_archive(self):
        game = detect(self.root)
        game.profile = "bep5-mono"
        archive = Path(self.temp.name) / "tampered.zip"
        archive.write_bytes(b"not the reviewed archive")
        with (
            patch("ueinstaller.core.detect", return_value=game),
            self.assertRaisesRegex(InstallerError, "SHA-256"),
        ):
            prepare(self.root, explorer_source="jettcodey", explorer_zip=str(archive))
        self.assertFalse((self.root / "BepInEx").exists())

    def test_additional_source_dependencies_are_required(self):
        archive = Path(self.temp.name) / "missing-dependency.zip"
        recipe = dict(self.recipe, extra_dependencies=["Tomlet.dll"])
        with zipfile.ZipFile(archive, "w") as z:
            z.writestr("plugins/example/" + recipe["dll"], b"plugin")
            z.writestr("plugins/example/" + recipe["dependency"], b"dependency")
        with self.assertRaisesRegex(InstallerError, "Tomlet"):
            unpack(archive, Path(self.temp.name) / "out", "explorer", recipe)

    def test_observed_failure_signatures_are_classified(self):
        log = self.root / "BepInEx/LogOutput.log"
        log.parent.mkdir()
        cases = [
            (
                "System.EntryPointNotFoundException: No matching entry point found for "
                "imageOpen in BepInEx.Unity.Mono.Preloader.Utils.MonoAssemblyHelper",
                "bepinex-mono-image-open",
                "loader-preloader",
            ),
            ("[Info : BepInEx] 0 plugins to load", "no-plugins-discovered", "plugin-discovery"),
            (
                "Game Type: MonoBleedingEdge\nMelon Assembly loaded: "
                "'.\\Mods\\UnityExplorer.ML.IL2CPP.CoreCLR.dll'",
                "explorer-backend-mismatch",
                "plugin-load",
            ),
            (
                "[ERROR] [MelonLoader.Bootstrap] Mono MelonLoader assembly not found at: "
                "'D:/Example/MelonLoader/net35/MelonLoader.dll'",
                "melon-bootstrap-missing-assembly",
                "loader-bootstrap",
            ),
            (
                'cant resolve internal call to "MelonLoader.BootstrapInterop::DisableCloseButton"',
                "melon-bootstrap-interop",
                "loader-bootstrap",
            ),
        ]
        for text, code, stage in cases:
            with self.subTest(code=code):
                log.write_text(text, encoding="utf-8")
                result = diagnose(self.root)["logs"][0]
                self.assertEqual(result["status"], "not-confirmed")
                self.assertEqual([f["code"] for f in result["findings"]], [code])
                self.assertEqual(result["findings"][0]["stage"], stage)
                self.assertTrue(result["hints"])

    def test_log_writer_failure_does_not_erase_ui_initialization(self):
        log = self.root / "BepInEx/LogOutput.log"
        log.parent.mkdir()
        log.write_text(
            "[Error : BepInEx] Unable to start Unity log writer\nUnityExplorer 4.13.6 initialized.",
            encoding="utf-8",
        )
        result = diagnose(self.root)["logs"][0]
        self.assertTrue(result["ui_initialized"])
        self.assertEqual(result["status"], "initialized-with-warnings")
        self.assertEqual(result["findings"][0]["code"], "unity-log-writer-unavailable")

    def test_diagnostic_signatures_do_not_match_unrelated_mentions(self):
        log = self.root / "MelonLoader/Latest.log"
        log.parent.mkdir()
        for text in (
            "Game Type: Il2Cpp\nMelon Assembly loaded: 'UnityExplorer.ML.IL2CPP.CoreCLR.dll'",
            "Game Type: MonoBleedingEdge\nExamining 'UnityExplorer.ML.IL2CPP.CoreCLR.dll'",
            "[Info : BepInEx] 10 plugins to load\nimageOpen\nMissingMethodException",
        ):
            with self.subTest(text=text):
                log.write_text(text, encoding="utf-8")
                self.assertEqual(diagnose(self.root)["logs"][0]["findings"], [])

    def test_rollback_is_latest_transaction_first(self):
        (self.root / "a.txt").write_bytes(b"original")
        with patch("ueinstaller.core.running_game", return_value=False):
            install(self.plan({"a.txt": b"first"}), replace=True, log=lambda _: None)
            install(self.plan({"a.txt": b"second"}), replace=True, log=lambda _: None)
            rollback(self.root)
            self.assertEqual((self.root / "a.txt").read_bytes(), b"first")
            rollback(self.root)
        self.assertEqual((self.root / "a.txt").read_bytes(), b"original")

    def test_running_game_win32_snapshot_detects_python_and_nonexistent_exe(self):
        from ueinstaller.core import running_game

        self.assertTrue(running_game(Path(sys.executable)))
        self.assertFalse(running_game(self.root / "DefinitelyNotRunningGame12345.exe"))

    def test_copy_bounded_uses_read1_and_enforces_trickle_deadline(self):
        import time

        from ueinstaller.core import copy_bounded

        class TrickleStream:
            def __init__(self):
                self.calls = 0

            def read(self, _n=-1):
                raise AssertionError("blocking read() should not be used when read1() exists")

            def read1(self, _n=-1):
                self.calls += 1
                time.sleep(0.05)
                return b"x"

        out = io.BytesIO()
        with self.assertRaisesRegex(InstallerError, "制限時間"):
            copy_bounded(TrickleStream(), out, 1024, deadline=time.monotonic() + 0.08)

    def test_hard_process_crash_boundaries_preserve_recoverability(self):
        import textwrap

        from ueinstaller.core import inspect_histories, sha

        expected = {"existing.txt": b"orig", "second.txt": b"orig2"}
        for name, body in expected.items():
            (self.root / name).write_bytes(body)
        expected_hashes = {name: sha(self.root / name) for name in expected}
        plan_dir = Path(self.temp.name) / "crash-stage"
        plan_dir.mkdir()
        (plan_dir / "existing.txt").write_bytes(b"new1")
        (plan_dir / "second.txt").write_bytes(b"new2")
        (plan_dir / "added.txt").write_bytes(b"add1")

        runner_path = Path(self.temp.name) / "crash_runner.py"
        runner_path.write_text(
            textwrap.dedent(
                """
                import hashlib
                import os
                import sys
                from pathlib import Path
                from unittest.mock import patch

                sys.path.insert(0, os.getcwd())
                import ueinstaller.core as core

                root, stage, point = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
                game = core.Game(
                    str(root),
                    str(root / "Game.exe"),
                    str(root / "Game_Data"),
                    "mono",
                    "x64",
                    "2021.3.25f1",
                    "bep5-mono",
                )
                files = [
                    {
                        "path": n,
                        "action": "replace" if (root / n).exists() else "add",
                        "before": core.sha(root / n) if (root / n).exists() else None,
                        "after": core.sha(stage / n),
                        "source": str(stage / n),
                    }
                    for n in ("existing.txt", "second.txt", "added.txt")
                ]
                plan = core.Plan(game, "bep5-mono", [], files, [], str(stage), "0" * 64)
                real_write, real_replace = core.write_json, core.replace_with_retry
                hits = {"r": 0}

                def hook_write(p, v):
                    if point == "before-installing-manifest" and v.get("status") == "installing":
                        os._exit(42)
                    if point == "before-installed" and v.get("status") == "installed":
                        os._exit(42)
                    res = real_write(p, v)
                    if point == "after-installing-manifest" and v.get("status") == "installing":
                        os._exit(42)
                    return res

                def hook_replace(s, d):
                    res = real_replace(s, d)
                    hits["r"] += 1
                    if point == "mid-replace" and hits["r"] == 1:
                        os._exit(42)
                    return res

                with (
                    patch("ueinstaller.core.running_game", return_value=False),
                    patch("ueinstaller.core.detect", return_value=game),
                    patch(
                        "ueinstaller.core.sha",
                        side_effect=lambda p: "0" * 64
                        if Path(p).name == "Game.exe"
                        else hashlib.sha256(Path(p).read_bytes()).hexdigest(),
                    ),
                    patch("ueinstaller.core.write_json", side_effect=hook_write),
                    patch("ueinstaller.core.replace_with_retry", side_effect=hook_replace),
                ):
                    core.install(plan, replace=True, log=lambda _: None)
                """
            ),
            encoding="utf-8",
        )
        (self.root / "Game.exe").write_bytes(b"MZ")
        (self.root / "Game_Data").mkdir(exist_ok=True)
        for boundary in (
            "before-installing-manifest",
            "after-installing-manifest",
            "mid-replace",
            "before-installed",
        ):
            proc = subprocess.run(
                [sys.executable, str(runner_path), str(self.root), str(plan_dir), boundary]
            )
            self.assertEqual(
                proc.returncode, 42, f"boundary {boundary} exited with {proc.returncode}"
            )
            report = inspect_histories(self.root)
            self.assertFalse(report["lock_active"])
            if boundary in ("after-installing-manifest", "mid-replace", "before-installed"):
                self.assertEqual(report["histories"][-1]["status"], "installing")
            with patch("ueinstaller.core.running_game", return_value=False):
                if any(h["status"] != "rolled-back" for h in report["histories"]):
                    rollback(self.root)
            for name, digest in expected_hashes.items():
                self.assertEqual(sha(self.root / name), digest)
            self.assertFalse((self.root / "added.txt").exists())

    def test_readonly_files_can_be_backed_up_replaced_and_rolled_back(self):
        from ueinstaller.core import ensure_writable, is_readonly_file

        target = self.root / "readonly.txt"
        target.write_bytes(b"before")
        os.chmod(target, 0o444)
        self.addCleanup(ensure_writable, target)
        plan = self.plan({"readonly.txt": b"after", "added-ro.txt": b"new"})
        os.chmod(plan.files[0]["source"], 0o444)
        self.addCleanup(ensure_writable, plan.files[0]["source"])
        with patch("ueinstaller.core.running_game", return_value=False):
            install(plan, replace=True, log=lambda _: None)
            self.assertEqual(target.read_bytes(), b"after")
            rollback(self.root)
        self.assertEqual(target.read_bytes(), b"before")
        self.assertTrue(is_readonly_file(target))
        self.assertFalse((self.root / "added-ro.txt").exists())

    def test_zip_file_directory_collision_is_rejected(self):
        for names in (
            ["plugins/foo", "plugins/foo/bar.dll"],
            ["plugins/foo/bar.dll", "plugins/foo"],
        ):
            archive = Path(self.temp.name) / f"collision-{len(names[0])}.zip"
            with zipfile.ZipFile(archive, "w") as z:
                for name in names:
                    z.writestr(name, b"x")
            with self.assertRaisesRegex(InstallerError, "衝突"):
                unpack(
                    archive,
                    Path(self.temp.name) / f"out-{len(names[0])}",
                    "explorer",
                    self.recipe,
                )

    def test_inspect_histories_multigeneration_chain_has_no_false_drift(self):
        from ueinstaller.core import inspect_histories

        (self.root / "a.txt").write_bytes(b"v0")
        with patch("ueinstaller.core.running_game", return_value=False):
            install(self.plan({"a.txt": b"v1"}), replace=True, log=lambda _: None)
            install(self.plan({"a.txt": b"v2"}), replace=True, log=lambda _: None)
        report = inspect_histories(self.root)
        self.assertEqual(len(report["histories"]), 2)
        self.assertEqual(report["histories"][0]["issues"], [])
        self.assertEqual(report["histories"][1]["issues"], [])

    def test_diagnose_isolates_bom_and_large_appended_sessions_and_launch_log(self):
        bep_log = self.root / "BepInEx/LogOutput.log"
        bep_log.parent.mkdir()
        old_session = (
            "[Message:   BepInEx] BepInEx 5.4.23.6 - Game\nUnityExplorer 4.13.6 initialized.\n"
        )
        filler = "[Info   :   BepInEx] padding line for 600KB log\n" * 13000
        new_session = "[Message:   BepInEx] BepInEx 5.4.23.6 - Game\n[Error  : UnityExplorer] Fatal load error\n"
        bep_log.write_bytes(b"\xef\xbb\xbf" + (old_session + filler + new_session).encode("utf-8"))
        launch_log = self.root / ".ue-installer/launch.log"
        launch_log.parent.mkdir(parents=True)
        launch_log.write_text(
            "2026-11-30T01:00:00+00:00\nAlias cleanup failed: old\n"
            "2026-11-30T02:00:00+00:00\nPID=123\nAlias=Z:\n",
            encoding="utf-8",
        )
        result = diagnose(self.root)
        self.assertEqual(len(result["logs"]), 1)
        self.assertTrue(result["logs"][0]["session_isolated"])
        self.assertFalse(result["logs"][0]["ui_initialized"])
        self.assertEqual(result["logs"][0]["status"], "not-confirmed")
        self.assertEqual(len(result["launchers"]), 1)
        self.assertEqual(result["launchers"][0]["status"], "launcher-ok")

    def test_bundled_catalog_passes_strict_validation(self):
        self.assertEqual(load_catalog()["schema"], 1)

    def test_validate_catalog_rejects_malformed_inputs(self):
        from ueinstaller.core import validate_catalog

        valid = load_catalog()
        for bad in (
            {"schema": True, "profiles": valid["profiles"], "explorer_repo": "a/b"},
            {
                "schema": 1,
                "profiles": valid["profiles"],
                "explorer_sources": {"x": {"repo": "bad", "tag": "t", "profiles": {}}},
            },
            {
                "schema": 1,
                "profiles": valid["profiles"],
                "explorer_sources": {
                    "x": {
                        "repo": "a/b",
                        "tag": "v1",
                        "unity_from": [6000, 3],
                        "unity_before": [6000, 3],
                        "profiles": {"bep5-mono": {"sha256": "0" * 64}},
                    }
                },
            },
        ):
            with self.assertRaises(InstallerError):
                validate_catalog(bad)

    def test_downloads_cache_prunes_stale_parts_and_evicts_lru_zip(self):
        from ueinstaller.core import Downloads

        cache = Path(self.temp.name) / "cache-gc"
        cache.mkdir()
        old_part = cache / "stale.part"
        old_part.write_bytes(b"partial")
        old_time = 1000000.0
        os.utime(old_part, (old_time, old_time))
        old_zip = cache / "old.zip"
        old_zip.write_bytes(b"a" * 64)
        os.utime(old_zip, (old_time, old_time))
        fresh_zip = cache / "fresh.zip"
        fresh_zip.write_bytes(b"b" * 64)

        client = Downloads(cache=cache, log=lambda _: None)
        self.assertFalse(old_part.exists())
        client.MAX_CACHE_BYTES = 80
        client.prune_cache(protect=fresh_zip)
        self.assertFalse(old_zip.exists())
        self.assertTrue(fresh_zip.exists())


if __name__ == "__main__":
    unittest.main()
