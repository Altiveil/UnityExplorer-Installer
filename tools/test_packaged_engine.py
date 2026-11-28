"""Exercise the shipped worker against disposable, synthetic game fixtures."""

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


def main():
    executable = str(Path(sys.argv[1]).resolve())
    with tempfile.TemporaryDirectory(prefix="altiveil-contract-") as directory:
        root = Path(directory)
        game = root / "game"
        managed = game / "Sample_Data/Managed"
        managed.mkdir(parents=True)
        (game / "Sample.exe").write_bytes(pe())
        (managed / "Assembly-CSharp.dll").write_bytes(b"original-game")
        (game / "Sample_Data/globalgamemanagers").write_bytes(b"2021.3.25f1\0")
        original = {
            p.relative_to(game): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in game.rglob("*")
            if p.is_file()
        }
        loader, explorer = root / "loader.zip", root / "explorer.zip"
        with zipfile.ZipFile(loader, "w") as z:
            z.writestr("winhttp.dll", pe())
            z.writestr("BepInEx/core/BepInEx.Unity.Mono.dll", b"fixture")
            z.writestr("BepInEx/core/BepInEx.Core.dll", b"fixture")
        with zipfile.ZipFile(explorer, "w") as z:
            z.writestr("plugins/UnityExplorer/UnityExplorer.BIE6.Unity.Mono.dll", b"fixture")
            z.writestr("plugins/UnityExplorer/UniverseLib.Mono.dll", b"fixture")
        process = subprocess.Popen(
            [executable],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            creationflags=0x08000000 if os.name == "nt" else 0,
        )
        ident = 0

        def call(method, args, expect_error=False):
            nonlocal ident
            ident += 1
            process.stdin.write(json.dumps({"id": ident, "method": method, "args": args}) + "\n")
            process.stdin.flush()
            while True:
                line = process.stdout.readline()
                if not line:
                    raise AssertionError("Worker exited: " + process.stderr.read())
                frame = json.loads(line)
                assert frame["id"] == ident
                if frame["kind"] == "log":
                    continue
                if expect_error:
                    assert frame["kind"] == "error", frame
                    return
                assert frame["kind"] == "result", frame
                return frame["result"]

        try:
            assert call("hello", {})["protocol"] == 1
            assert call("inspect", {"path": str(game)})["backend"] == "mono"
            prepared = call(
                "prepare",
                {
                    "path": str(game),
                    "options": {
                        "profile": "bep6-mono",
                        "loader_zip": str(loader),
                        "explorer_zip": str(explorer),
                    },
                },
            )
            assert prepared["plan"]["files"]
            assert not (game / "winhttp.dll").exists(), "Preview wrote to game"
            call("install", {"token": "wrong", "confirmed": True}, expect_error=True)
            result = call("install", {"token": prepared["token"], "confirmed": True})
            assert result["status"] == "installed"
            call("install", {"token": prepared["token"], "confirmed": True}, expect_error=True)
            assert (
                call("rollback", {"path": str(game), "confirmed": True})["status"] == "rolled-back"
            )
            assert not (game / "winhttp.dll").exists()
            for path, digest in original.items():
                assert hashlib.sha256((game / path).read_bytes()).hexdigest() == digest
        finally:
            process.stdin.close()
            assert process.wait(timeout=30) == 0
    print(
        "Packaged worker: inspect / preview / install / replay rejection / rollback / original hashes PASS"
    )


if __name__ == "__main__":
    main()
