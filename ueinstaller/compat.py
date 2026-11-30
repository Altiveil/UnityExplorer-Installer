import json
import os
import shutil
import subprocess
from pathlib import Path

from .core import InstallerError, resources, safe_path, sha


def find_csc(prefer_64bit=True):
    windir = Path(os.environ.get("WINDIR", "C:/Windows"))
    candidates = (
        (
            "Microsoft.NET/Framework64/v4.0.30319/csc.exe",
            "Microsoft.NET/Framework/v4.0.30319/csc.exe",
        )
        if prefer_64bit
        else (
            "Microsoft.NET/Framework/v4.0.30319/csc.exe",
            "Microsoft.NET/Framework64/v4.0.30319/csc.exe",
        )
    )
    for rel in candidates:
        path = windir / rel
        if path.is_file():
            return path
    return None


def apply_mono_path_launcher(game, files, stage, log):
    """Stage an ASCII-path launcher without changing the loader or game assemblies."""
    if os.name != "nt" or not Path(game.exe).name.isascii():
        raise InstallerError("起動パス互換処理にはWindowsとASCIIのゲームEXE名が必要です。")
    csc = find_csc(prefer_64bit=False)
    if csc is None:
        raise InstallerError("起動ランチャーの生成には.NET Framework 4が必要です。")
    work = stage / "mono-path-build"
    work.mkdir()
    launcher = work / "Altiveil-Launch.exe"
    source = resources() / "assets/Unity66Launcher.cs"
    result = subprocess.run(
        [
            str(csc),
            "/nologo",
            "/define:BEPINEX",
            "/target:winexe",
            "/reference:System.Windows.Forms.dll",
            f"/out:{launcher}",
            str(source),
        ],
        capture_output=True,
        timeout=60,
        creationflags=0x08000000,
    )
    if result.returncode:
        raise InstallerError(
            "起動ランチャーの生成失敗:\n"
            + (result.stdout + result.stderr).decode("utf-8", "replace")[-4000:]
        )
    target = work / "launch-target.txt"
    target.write_text(Path(game.exe).name + "\n", encoding="utf-8")
    files.update(
        {
            "Altiveil-Launch.exe": launcher,
            ".ue-installer/launch-target.txt": target,
            ".ue-installer/compat-source/Unity66Launcher.cs": source,
        }
    )
    log("Monoの非ASCII起動パス対策: 起動はAltiveil-Launch.exeを使用してください。")


def apply_unity66_compat(game, files, stage, log):
    """Build a bounded, lossless scene-token adapter against the target Unity API."""
    if os.name != "nt":
        raise InstallerError("Unity 6.6互換構成の準備はWindowsで実行してください。")
    name = Path(game.exe).name
    if not name.isascii():
        raise InstallerError(
            "この起動対策は英数字のゲームEXE名で検証しています。フォルダー名は日本語に対応します。"
        )
    work = stage / "unity66-build"
    work.mkdir()
    csc = find_csc(prefer_64bit=True)
    cecil_rel = "MelonLoader/net35/Mono.Cecil.dll"
    cecil = files.get(cecil_rel, safe_path(game.root, cecil_rel))
    if csc is None or not cecil.is_file():
        raise InstallerError(".NET Framework 4コンパイラーとMelonLoaderのMono.Cecilが必要です。")
    if sha(cecil) != "7ae470288fff4a402899c254d0a76cefef55877f5c54f96e83c797cc5bb6e2f6":
        raise InstallerError("処理に使用するMono.Cecilが検証済みMelonLoader配布物と一致しません。")
    original = files["UserLibs/UniverseLib.Mono.dll"]
    expected = "bfbf25e07a5e0aca4bb9e28ee6c02eab8d4394940deb313ddc032696dcb3a561"
    if sha(original) != expected:
        raise InstallerError("Unity 6.6互換処理の対象UniverseLibのハッシュが一致しません。")
    managed = Path(game.data) / "Managed"
    references = [
        managed / name
        for name in ("mscorlib.dll", "netstandard.dll", "System.dll", "UnityEngine.CoreModule.dll")
    ]
    guards = {p.relative_to(game.root).as_posix(): sha(p) for p in references}
    shutil.copy2(cecil, work / "Mono.Cecil.dll")

    def run(command):
        result = subprocess.run(
            [str(x) for x in command], capture_output=True, timeout=60, creationflags=0x08000000
        )
        if result.returncode:
            raise InstallerError(
                "Unity 6.6互換処理の準備失敗:\n"
                + (result.stdout + result.stderr).decode("utf-8", "replace")[-4000:]
            )

    assets = resources() / "assets"
    bridge = work / "Unity66SceneBridge.dll"
    run(
        [
            csc,
            "/nologo",
            "/noconfig",
            "/nostdlib",
            "/target:library",
            *[f"/reference:{p}" for p in references],
            f"/out:{bridge}",
            assets / "Unity66SceneBridge.cs",
        ]
    )
    patcher = work / "Unity66Patch.exe"
    run([csc, "/nologo", f"/reference:{cecil}", f"/out:{patcher}", assets / "Unity66Patch.cs"])
    patched = work / "UniverseLib.Mono.dll"
    run([patcher, original, bridge, patched, managed])
    launcher = work / "Altiveil-Launch.exe"
    run(
        [
            csc,
            "/nologo",
            "/target:winexe",
            "/reference:System.Windows.Forms.dll",
            f"/out:{launcher}",
            assets / "Unity66Launcher.cs",
        ]
    )
    target = work / "launch-target.txt"
    target.write_text(name + "\n", encoding="utf-8")
    report = work / "unity66-report.json"
    report.write_text(
        json.dumps(
            {
                "adapter": "unity66-mono-v1",
                "original_sha256": expected,
                "patched_sha256": sha(patched),
                "reference_hashes": guards,
                "runtime_verified": False,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    files.update(
        {
            "UserLibs/UniverseLib.Mono.dll": patched,
            "UserLibs/Unity66SceneBridge.dll": bridge,
            "Altiveil-Launch.exe": launcher,
            ".ue-installer/launch-target.txt": target,
            ".ue-installer/unity66-report.json": report,
            ".ue-installer/unity66-il-diff.txt": Path(str(patched) + ".diff.txt"),
        }
    )
    for source in ("Unity66SceneBridge.cs", "Unity66Patch.cs", "Unity66Launcher.cs"):
        files[".ue-installer/compat-source/" + source] = assets / source
    log(
        "Unity 6.6: 64ビットシーンID互換処理を準備しました。起動はAltiveil-Launch.exeを使用してください。"
    )
    return guards


def apply_scene_compat(game, files, stage, log):
    if os.name != "nt":
        raise InstallerError("Unity 6.3互換パッチのビルドはWindowsで実行してください。")
    work = stage / "compat-build"
    work.mkdir()
    source = resources() / "assets/Unity63SceneCompat.cs"
    csc = find_csc(prefer_64bit=True)
    cecil = files.get(
        "BepInEx/core/Mono.Cecil.dll", Path(game.root) / "BepInEx/core/Mono.Cecil.dll"
    )
    if csc is None or not cecil.is_file():
        raise InstallerError(
            "互換修正には.NET Framework 4のcsc.exeとBepInEx同梱Mono.Cecilが必要です。"
        )
    candidates = [p for p in files.values() if p.name == "UnityExplorer.BIE5.Mono.dll"]
    if len(candidates) != 1:
        raise InstallerError("互換パッチ対象のBepInEx 5 Mono DLLが一意ではありません。")
    shutil.copy2(cecil, work / "Mono.Cecil.dll")

    def run(command):
        result = subprocess.run(
            [str(x) for x in command], capture_output=True, timeout=60, creationflags=0x08000000
        )
        if result.returncode:
            raise InstallerError(
                "互換パッチの準備失敗:\n"
                + (result.stdout + result.stderr).decode("utf-8", "replace")[-4000:]
            )

    exe = work / "PrepareSceneFix.exe"
    run([csc, "/nologo", "/target:exe", f"/reference:{cecil}", f"/out:{exe}", source])
    report = work / "scene-fix.json"
    run([exe, Path(game.data) / "Managed/UnityEngine.CoreModule.dll", candidates[0], report])
    result = json.loads(report.read_text())
    if result["getterReferences"]:
        dll = work / "Unity63SceneCompat.dll"
        run([csc, "/nologo", "/target:library", f"/reference:{cecil}", f"/out:{dll}", source])
        files["BepInEx/patchers/Unity63SceneCompat.dll"] = dll
        files["BepInEx/patchers/Unity63SceneCompat.cs"] = source
    if result["getterReferences"] or result["fieldWrites"]:
        files["BepInEx/patchers/Unity63SceneCompat.report.json"] = report
        files["BepInEx/patchers/Unity63SceneCompat.il-diff.txt"] = Path(str(report) + ".diff.txt")
    log(
        f"Unity 6.3: 旧getter参照 {result['getterReferences']} / フィールド修正 {result['fieldWrites']}"
    )
