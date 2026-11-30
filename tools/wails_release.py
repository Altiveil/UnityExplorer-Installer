"""Collect local dependency notices and package only the Wails release sources."""

import hashlib
import importlib.metadata
import json
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ueinstaller import __version__


def notices():
    output = ROOT / "licenses-wails"
    output.mkdir(exist_ok=True)
    text = subprocess.check_output(
        ["go", "list", "-deps", "-json", "./..."], cwd=ROOT / "desktop", text=True, encoding="utf-8"
    )
    decoder, module_map = json.JSONDecoder(), {}
    while text.strip():
        package, end = decoder.raw_decode(text.lstrip())
        text = text.lstrip()[end:]
        module = package.get("Module")
        if module and not module.get("Main"):
            module_map[module["Path"]] = module
    files = []
    for module in module_map.values():
        directory = Path(module["Dir"])
        matches = [
            p
            for p in directory.rglob("*")
            if p.is_file()
            and p.name.lower().startswith(("license", "copying", "notice", "copyright", "patents"))
            and p.suffix not in (".go", ".js", ".ts", ".py")
        ]
        if not matches:
            raise RuntimeError(f"No license found for {module['Path']}")
        for path in matches:
            files.append(
                (
                    module["Path"]
                    + "@"
                    + module["Version"]
                    + "/"
                    + path.relative_to(directory).as_posix(),
                    path,
                )
            )
    goroot = Path(
        subprocess.check_output(["go", "env", "GOROOT"], text=True, encoding="utf-8").strip()
    )
    files += [
        ("Go/LICENSE", goroot / "LICENSE"),
        ("Python/LICENSE.txt", Path(sys.base_prefix) / "LICENSE.txt"),
    ]
    for package in ("pyinstaller",):
        dist = importlib.metadata.distribution(package)
        for entry in dist.files or []:
            if ".dist-info/" in str(entry) and "license" in str(entry).lower():
                path = Path(dist.locate_file(entry))
                if path.is_file():
                    files.append((package + "/" + str(entry).replace("\\", "/"), path))
    manifest, sections = (
        [],
        [
            (ROOT / name).read_text(encoding="utf-8")
            for name in ("LICENSE", "NOTICE", "THIRD_PARTY_NOTICES.md")
        ],
    )
    for name, path in sorted(files):
        data = path.read_bytes()
        destination = output / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(data)
        manifest.append({"path": name, "sha256": hashlib.sha256(data).hexdigest()})
        sections.append("\n===== " + name + " =====\n" + data.decode("utf-8", errors="replace"))
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    (ROOT / "desktop/frontend/notices.txt").write_text("\n".join(sections), encoding="utf-8")
    print(f"Collected {len(manifest)} dependency notices")


def package():
    files = [
        ROOT / name
        for name in (
            "README.md",
            "LICENSE",
            "NOTICE",
            "THIRD_PARTY_NOTICES.md",
            "CHANGELOG.md",
            "CONTRIBUTING.md",
            ".gitignore",
            ".gitattributes",
            ".editorconfig",
            "pyproject.toml",
            "package.json",
            "package-lock.json",
            "build.ps1",
            "requirements.txt",
            "requirements-build.txt",
            "catalog.json",
            "launcher.py",
            "worker_launcher.py",
            "assets/Unity63SceneCompat.cs",
            "assets/Unity66SceneBridge.cs",
            "assets/Unity66Patch.cs",
            "assets/Unity66Launcher.cs",
            "tests/test_core.py",
            "tests/test_properties.py",
            "tests/Unity66SceneBridgeTests.cs",
            "tests/test_worker.py",
            "tools/wails_release.py",
            "tools/test_packaged_engine.py",
            "tools/test_packaged_cli.py",
            "tools/audit_catalog.py",
        )
    ]
    files += [
        ROOT / "ueinstaller" / name
        for name in ("__init__.py", "core.py", "compat.py", "cli.py", "worker.py")
    ]
    source_types = {
        "desktop": {".go", ".mod", ".sum", ".mjs", ".html", ".css", ".txt"},
        "docs": {".md", ".png"},
        ".github": {".yml", ".yaml"},
    }
    for directory, extensions in source_types.items():
        files += [
            p
            for p in (ROOT / directory).rglob("*")
            if p.is_file()
            and not set(p.parts) & {"payload", "__pycache__", "node_modules"}
            and p.suffix in extensions
            and p.name != "main.png"
        ]
    license_root = ROOT / "licenses-wails"
    license_manifest = license_root / "manifest.json"
    files.append(license_manifest)
    for entry in json.loads(license_manifest.read_text(encoding="utf-8")):
        path = (license_root / entry["path"]).resolve()
        if (
            not path.is_relative_to(license_root.resolve())
            or hashlib.sha256(path.read_bytes()).hexdigest() != entry["sha256"]
        ):
            raise ValueError("License manifest path or hash mismatch")
        files.append(path)
    # Personal engineering notes must never enter a release, even under docs/.
    files = [path for path in files if path.name.casefold() != "shiyou.md"]
    source = ROOT / "dist" / f"Altiveil-UnityExplorer-{__version__}-source.zip"
    with zipfile.ZipFile(source, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in sorted(set(files), key=lambda p: p.relative_to(ROOT).as_posix()):
            if path.is_symlink() or not path.resolve().is_relative_to(ROOT.resolve()):
                raise ValueError(f"Unexpected source path: {path}")
            arcname = "Altiveil-UnityExplorer/" + path.relative_to(ROOT).as_posix()
            info = zipfile.ZipInfo(arcname, date_time=(2026, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, path.read_bytes())
    artifacts = [ROOT / "dist/Altiveil-UnityExplorer.exe", ROOT / "dist/ueinstall.exe", source]
    checksums = [
        hashlib.sha256(path.read_bytes()).hexdigest() + "  " + path.name for path in artifacts
    ]
    (ROOT / "dist/SHA256SUMS.txt").write_text("\n".join(checksums) + "\n", encoding="utf-8")
    manifest = {
        "brand": "Altiveil",
        "version": __version__,
        "gui": "Wails 3.0.0",
        "engine": "bundled Python 3.12",
        "platform": "Windows x64",
        "requires": "Microsoft Edge WebView2 Runtime",
        "signed": False,
        "files": [{"name": p.name, "bytes": p.stat().st_size} for p in artifacts],
    }
    (ROOT / "dist/release-manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )
    print("\n".join(checksums))


if __name__ == "__main__":
    {"notices": notices, "package": package}[sys.argv[1]]()
