"""Exercise the shipped CLI executable against disposable, synthetic game fixtures."""

import hashlib
import json
import os
import struct
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path


def pe():
    data = bytearray(256)
    data[:2] = b"MZ"
    struct.pack_into("<I", data, 60, 128)
    data[128:132] = b"PE\0\0"
    struct.pack_into("<H", data, 132, 0x8664)
    return data


def run_cli(executable, *args):
    proc = subprocess.run(
        [executable, *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        creationflags=0x08000000 if os.name == "nt" else 0,
        timeout=60,
    )
    if proc.returncode != 0:
        raise AssertionError(f"CLI failed ({args}): {proc.stderr}")
    return json.loads(proc.stdout)


def main():
    executable = str(Path(sys.argv[1]).resolve())
    with tempfile.TemporaryDirectory(prefix="altiveil-cli-contract-") as directory:
        root = Path(directory)
        game = root / "game"
        managed = game / "Sample_Data/Managed"
        managed.mkdir(parents=True)
        (game / "Sample.exe").write_bytes(pe())
        (managed / "Assembly-CSharp.dll").write_bytes(b"original-game")
        (game / "Sample_Data/globalgamemanagers").write_bytes(b"2021.3.25f1\0")
        (game / "BepInEx/core").mkdir(parents=True)
        (game / "BepInEx/core/BepInEx.Unity.Mono.dll").write_bytes(b"existing-loader")
        (game / "BepInEx/core/BepInEx.Core.dll").write_bytes(b"existing-core")
        (game / "BepInEx/plugins/UnityExplorer").mkdir(parents=True)
        (game / "BepInEx/plugins/UnityExplorer/UnityExplorer.BIE6.Unity.Mono.dll").write_bytes(
            b"previous-ue"
        )
        (game / "BepInEx/plugins/UnityExplorer/UniverseLib.Mono.dll").write_bytes(b"previous-ul")
        original = {
            p.relative_to(game): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in game.rglob("*")
            if p.is_file()
        }
        explorer = root / "explorer.zip"
        with zipfile.ZipFile(explorer, "w") as z:
            z.writestr("plugins/UnityExplorer/UnityExplorer.BIE6.Unity.Mono.dll", b"new-ue")
            z.writestr("plugins/UnityExplorer/UniverseLib.Mono.dll", b"new-ul")

        assert run_cli(executable, "inspect", str(game))["profile"] == "bep6-mono"
        plan = run_cli(
            executable,
            "plan",
            str(game),
            "--profile",
            "bep6-mono",
            "--explorer-zip",
            str(explorer),
        )
        assert any(row["action"] == "replace" for row in plan["files"])
        rejected = subprocess.run(
            [
                executable,
                "install",
                str(game),
                "--profile",
                "bep6-mono",
                "--explorer-zip",
                str(explorer),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            creationflags=0x08000000 if os.name == "nt" else 0,
            timeout=60,
        )
        assert rejected.returncode == 1
        installed = run_cli(
            executable,
            "install",
            str(game),
            "--profile",
            "bep6-mono",
            "--explorer-zip",
            str(explorer),
            "--replace",
        )
        assert installed["status"] == "installed"
        assert len(run_cli(executable, "history", str(game))["histories"]) == 1
        assert run_cli(executable, "diagnose", str(game))["logs"] == []
        assert run_cli(executable, "rollback", str(game))["status"] == "rolled-back"
        actual_files = {
            p.relative_to(game): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in game.rglob("*")
            if p.is_file() and ".ue-installer" not in p.relative_to(game).parts
        }
        assert actual_files == original
    print(
        "Packaged CLI: inspect / plan / replace-guard / install / history / diagnose / rollback PASS"
    )


if __name__ == "__main__":
    main()
