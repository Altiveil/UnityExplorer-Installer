from __future__ import annotations

import contextlib
import ctypes
import hashlib
import html
import io
import json
import os
import re
import shutil
import stat
import struct
import sys
import tempfile
import time
import urllib.parse
import urllib.request
import uuid
import zipfile
from dataclasses import asdict, dataclass, field
from pathlib import Path, PurePosixPath

from . import __version__


class InstallerError(Exception):
    pass


def resources():
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))


def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_json(path, value):
    path = Path(path)
    tmp = path.with_name(path.name + ".tmp")
    try:
        with tmp.open("w", encoding="utf-8") as f:
            json.dump(value, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def pe_arch(path):
    try:
        with Path(path).open("rb") as f:
            if f.read(2) != b"MZ":
                raise ValueError()
            f.seek(60)
            f.seek(struct.unpack("<I", f.read(4))[0])
            if f.read(4) != b"PE\0\0":
                raise ValueError()
            machine = struct.unpack("<H", f.read(2))[0]
        return {0x14C: "x86", 0x8664: "x64", 0xAA64: "arm64"}.get(machine, "unknown")
    except (OSError, ValueError, struct.error) as e:
        raise InstallerError(f"Windows PEファイルではありません: {path}") from e


def file_version(path):
    if os.name != "nt" or not Path(path).is_file():
        return "unknown"
    version = ctypes.windll.version
    size = version.GetFileVersionInfoSizeW(str(path), None)
    if not size:
        return "unknown"
    data = ctypes.create_string_buffer(size)
    if not version.GetFileVersionInfoW(str(path), 0, size, data):
        return "unknown"
    ptr, length = ctypes.c_void_p(), ctypes.c_uint()
    if not version.VerQueryValueW(data, "\\", ctypes.byref(ptr), ctypes.byref(length)):
        return "unknown"
    values = ctypes.cast(ptr, ctypes.POINTER(ctypes.c_uint32))
    return ".".join(
        map(str, (values[2] >> 16, values[2] & 65535, values[3] >> 16, values[3] & 65535))
    )


def numbers(version):
    return tuple(int(x) for x in re.findall(r"\d+", version)[:3])


def unity_version(root, data, exe):
    for path in (root / "UnityPlayer.dll", exe):
        value = file_version(path)
        if value != "unknown":
            return value
    for name in ("globalgamemanagers", "data.unity3d", "mainData"):
        p = data / name
        if p.is_file():
            with p.open("rb") as f:
                hit = re.search(rb"(?:6000|20\d{2}|[345])\.\d+\.\d+[abfp]\d+", f.read(1024 * 1024))
            if hit:
                return hit[0].decode("ascii")
    return "unknown"


def safe_path(root, relative):
    """Reject Windows aliases, traversal, symlinks and junctions even on POSIX test hosts."""
    text = str(relative).replace("\\", "/")
    parts = text.split("/")
    reserved = {
        "CON",
        "PRN",
        "AUX",
        "NUL",
        *(f"COM{i}" for i in range(10)),
        *(f"LPT{i}" for i in range(10)),
    }
    if not text or any(
        not p
        or p in (".", "..")
        or p.endswith((".", " "))
        or re.search(r'[<>:"|?*\x00-\x1f]', p)
        or p.split(".")[0].upper() in reserved
        for p in parts
    ):
        raise InstallerError(f"不正な相対パス: {relative}")
    root = Path(root).absolute()
    current = root
    # Include all ancestors of root: a user-selected junction is not silently followed.
    for parent in [*reversed(root.parents), root]:
        if parent.exists() and (
            parent.is_symlink() or getattr(parent, "is_junction", lambda: False)()
        ):
            raise InstallerError(f"リンク先への書き込みはできません: {parent}")
    for part in parts:
        current /= part
        if current.is_symlink() or getattr(current, "is_junction", lambda: False)():
            raise InstallerError(f"リンクを含むパス: {current}")
    return current


@dataclass
class Game:
    root: str
    exe: str
    data: str
    backend: str
    arch: str
    unity: str
    profile: str | None
    loader_version: str = "none"
    warnings: list[str] = field(default_factory=list)


def detect(path):
    path = Path(path).absolute()
    if path.is_dir():
        candidates = [p for p in path.glob("*.exe") if (path / (p.stem + "_Data")).is_dir()]
        if len(candidates) != 1:
            raise InstallerError(
                "対応するゲームEXEを直接選択してください。候補: "
                + ", ".join(p.name for p in candidates)
            )
        exe = candidates[0]
    elif path.is_file() and path.suffix.lower() == ".exe":
        exe = path
    else:
        raise InstallerError("ゲームのEXEまたはフォルダーを指定してください。")
    root, data = exe.parent, exe.parent / (exe.stem + "_Data")
    safe_path(root, exe.name)
    if not data.is_dir():
        raise InstallerError(
            "EXEに対応する_Dataフォルダーがありません。ランチャーではなくゲーム本体を選んでください。"
        )
    mono = (data / "Managed/Assembly-CSharp.dll").exists() or (
        (data / "Managed").is_dir()
        and (
            (root / "MonoBleedingEdge").exists()
            or (data / "Mono").exists()
            or (root / "Mono").exists()
        )
    )
    il2cpp = (root / "GameAssembly.dll").exists() and (
        data / "il2cpp_data/Metadata/global-metadata.dat"
    ).exists()
    if mono == il2cpp:
        raise InstallerError(
            "Mono / IL2CPPを一意に判定できません。混在・暗号化・特殊配置は自動導入対象外です。"
        )
    backend = "mono" if mono else "il2cpp"
    arch = pe_arch(exe)
    if arch not in ("x86", "x64"):
        raise InstallerError(f"Windows {arch}の対応配布物は未登録です。")
    bep, melon = root / "BepInEx/core", root / "MelonLoader"
    if (root / "BepInEx").exists() and melon.exists():
        raise InstallerError(
            "BepInExとMelonLoaderが混在しています。既存環境を整理してから再試行してください。"
        )
    profile, version = None, "none"
    if bep.exists() and any(bep.glob("*.dll")):
        if (bep / "BepInEx.Unity.Mono.dll").exists():
            profile, version = "bep6-mono", file_version(bep / "BepInEx.Core.dll")
        elif (bep / "BepInEx.Unity.IL2CPP.dll").exists():
            profile, version = "bep6-il2cpp", file_version(bep / "BepInEx.Core.dll")
        elif (bep / "BepInEx.dll").exists():
            version = file_version(bep / "BepInEx.dll")
            if version.startswith("5."):
                profile = "bep5-mono"
            elif version.startswith("6."):
                profile = (
                    "bep6-legacy-mono"
                    if mono
                    else (
                        "bep6-legacy-interop"
                        if (bep / "Il2CppInterop.Runtime.dll").exists()
                        else "bep6-legacy-unhollower"
                    )
                )
        if not profile:
            raise InstallerError(
                "BepInExの世代を識別できません。未完成の導入や特殊ビルドを確認してください。"
            )
    elif (root / "BepInEx").exists() and any((root / "BepInEx").rglob("*.dll")):
        raise InstallerError(
            "BepInExフォルダーがありますがcoreがありません。自動上書きは行いません。"
        )
    elif melon.exists():
        files = [
            p
            for p in (
                melon / "net35/MelonLoader.dll",
                melon / "net6/MelonLoader.dll",
                melon / "MelonLoader.dll",
            )
            if p.is_file()
        ]
        if not files:
            raise InstallerError("MelonLoaderのバージョンを識別できません。")
        version = file_version(files[0])
        if version.startswith("0.5."):
            profile = f"melon-legacy-{backend}"
        elif numbers(version) >= (0, 6):
            profile = f"melon-modern-{backend}"
        else:
            raise InstallerError(f"未対応MelonLoader世代: {version}")
    if profile and load_catalog()["profiles"][profile]["backend"] != backend:
        raise InstallerError("既存ローダーとゲームのMono/IL2CPPが一致しません。")
    if not profile and any(
        (root / p).exists()
        for p in ("winhttp.dll", "version.dll", "doorstop_config.ini", "dobby.dll")
    ):
        raise InstallerError(
            "既存のプロキシDLL/ローダー設定があります。用途を確認してから導入してください。"
        )
    warnings = []
    unity = unity_version(root, data, exe)
    if unity == "unknown":
        warnings.append("Unityバージョン不明。実ゲームでの動作検証が必要です。")
    if il2cpp:
        warnings.append(
            "IL2CPP初回起動ではアセンブリ生成と追加ダウンロードが発生する場合があります。"
        )
    return Game(str(root), str(exe), str(data), backend, arch, unity, profile, version, warnings)


def validate_catalog(value):
    if not isinstance(value, dict) or type(value.get("schema")) is not int or value["schema"] != 1:
        raise InstallerError("未対応カタログ形式です。")
    profiles = value.get("profiles")
    if not isinstance(profiles, dict) or not profiles:
        raise InstallerError("カタログのprofiles定義が不正です。")
    for name, recipe in profiles.items():
        if not isinstance(name, str) or not isinstance(recipe, dict):
            raise InstallerError(f"カタログのプロファイル定義が不正です: {name}")
        if recipe.get("backend") not in ("mono", "il2cpp"):
            raise InstallerError(f"カタログのbackendが不正です: {name}")
        for key in ("loader", "asset", "dll", "dependency", "prefix"):
            if not isinstance(recipe.get(key), str):
                raise InstallerError(f"カタログの必須項目({key})が不正です: {name}")
        provision = recipe.get("provision")
        if provision is not None and not isinstance(provision, str):
            raise InstallerError(f"カタログのprovisionが不正です: {name}")
    sources = value.get("explorer_sources")
    if sources is None:
        if not isinstance(value.get("explorer_repo"), str) or not value["explorer_repo"]:
            raise InstallerError("カタログのexplorer_repo定義が不正です。")
        return value
    if not isinstance(sources, dict) or not sources:
        raise InstallerError("カタログのexplorer_sources定義が不正です。")
    for source_id, source in sources.items():
        if not isinstance(source_id, str) or not isinstance(source, dict):
            raise InstallerError(f"カタログの配布元定義が不正です: {source_id}")
        if not isinstance(source.get("repo"), str) or not re.fullmatch(
            r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", source["repo"]
        ):
            raise InstallerError(f"カタログの配布元repo形式が不正です: {source_id}")
        if not isinstance(source.get("tag"), str) or not source["tag"]:
            raise InstallerError(f"カタログの配布元項目(tag)が不正です: {source_id}")
        for bound in ("unity_from", "unity_before"):
            limit = source.get(bound)
            if limit is not None and (
                not isinstance(limit, list)
                or not limit
                or any(type(part) is not int or part < 0 for part in limit)
            ):
                raise InstallerError(f"カタログのUnity範囲({bound})が不正です: {source_id}")
        if (
            source.get("unity_from") is not None
            and source.get("unity_before") is not None
            and tuple(source["unity_from"]) >= tuple(source["unity_before"])
        ):
            raise InstallerError(f"カタログのUnity範囲が逆転しています: {source_id}")
        source_profiles = source.get("profiles")
        if not isinstance(source_profiles, dict) or not source_profiles:
            raise InstallerError(f"カタログの配布元profilesが不正です: {source_id}")
        for profile_name, entry in source_profiles.items():
            if profile_name not in profiles:
                raise InstallerError(
                    f"カタログの未定義プロファイル参照: {source_id}/{profile_name}"
                )
            if (
                not isinstance(entry, dict)
                or not isinstance(entry.get("sha256"), str)
                or not re.fullmatch(r"[0-9a-f]{64}", entry["sha256"])
            ):
                raise InstallerError(
                    f"カタログの配布元SHA-256が不正です: {source_id}/{profile_name}"
                )
            for override_key in ("asset", "dll", "dependency"):
                if override_key in entry and (
                    not isinstance(entry[override_key], str) or not entry[override_key]
                ):
                    raise InstallerError(
                        f"カタログの上書き項目({override_key})が不正です: {source_id}/{profile_name}"
                    )
            if "extra_dependencies" in entry and (
                not isinstance(entry["extra_dependencies"], list)
                or any(
                    not isinstance(item, str) or not item for item in entry["extra_dependencies"]
                )
            ):
                raise InstallerError(
                    f"カタログのextra_dependenciesが不正です: {source_id}/{profile_name}"
                )
    return value


def load_catalog(path=None):
    try:
        value = json.loads(Path(path or resources() / "catalog.json").read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise InstallerError("カタログJSONを読み込めません。") from error
    return validate_catalog(value)


def choose_profile(game, requested, catalog):
    selected = game.profile if requested == "auto" else requested
    selected = selected or (
        "melon-modern-mono"
        if game.backend == "mono" and numbers(game.unity)[:2] == (6000, 6)
        else "bep5-mono"
        if game.backend == "mono"
        else "bep6-il2cpp"
    )
    if selected not in catalog["profiles"]:
        raise InstallerError(f"未登録プロファイル: {selected}")
    recipe = catalog["profiles"][selected]
    if recipe["backend"] != game.backend:
        raise InstallerError("プロファイルとゲームのMono/IL2CPPが一致しません。")
    if game.profile and selected != game.profile:
        raise InstallerError(
            "既存ローダーを別世代へ置換しません。対応プロファイルを選択してください。"
        )
    if not game.profile and not recipe.get("provision"):
        raise InstallerError("この旧世代プロファイルは既存ローダーへの追加専用です。")
    return selected, recipe


def choose_explorer(game, profile, recipe, catalog, source_id, tag):
    sources = catalog.get("explorer_sources", {})
    if not sources:
        if source_id != "default":
            raise InstallerError("このカタログには配布元の選択機能がありません。")
        return dict(recipe), {"repo": catalog["explorer_repo"], "tag": tag}, None
    selected = catalog.get("default_explorer_source") if source_id == "default" else source_id
    if (
        source_id == "default"
        and profile == "melon-modern-mono"
        and numbers(game.unity)[:2] == (6000, 6)
        and "jettcodey-unity66" in sources
    ):
        selected = "jettcodey-unity66"
    if selected not in sources:
        raise InstallerError(f"未登録のUnityExplorer配布元: {source_id}")
    source = sources[selected]
    minimum = source.get("unity_from")
    if minimum and (game.unity == "unknown" or numbers(game.unity) < tuple(minimum)):
        raise InstallerError("この互換構成は対象Unityバージョンには使用できません。")
    if source.get("architectures") and game.arch not in source["architectures"]:
        raise InstallerError("この互換構成は対象アーキテクチャでは未検証です。")
    if tag not in ("latest", source["tag"]):
        raise InstallerError("この配布元は静的検証済みの固定バージョンのみ選択できます。")
    if profile not in source["profiles"]:
        raise InstallerError("この配布元とローダー構成の組み合わせは未検証です。")
    maximum = source.get("unity_before")
    if maximum and (game.unity == "unknown" or numbers(game.unity) >= tuple(maximum)):
        raise InstallerError(
            "この配布元は対象Unityバージョンでは採用していません。"
            + source.get("compatibility_limit_note", "")
        )
    entry = source["profiles"][profile]
    if not re.fullmatch(r"[0-9a-f]{64}", entry["sha256"]):
        raise InstallerError("配布元の検証済みSHA-256が不正です。")
    merged = dict(recipe)
    for key in ("asset", "dll", "dependency", "extra_dependencies"):
        if key in entry:
            merged[key] = entry[key]
    return merged, dict(source, id=selected), entry["sha256"]


TRANSFER_CHUNK = 64 * 1024
MAX_EXPANDED = 1536 * 1024 * 1024
MAX_ENTRY = 512 * 1024 * 1024


def _set_remaining_timeout(source, remaining, cap=45.0):
    sock = getattr(getattr(getattr(source, "fp", None), "raw", None), "_sock", None)
    if sock is not None and hasattr(sock, "settimeout"):
        sock.settimeout(min(cap, max(0.1, remaining)))


def copy_bounded(source, target, limit, deadline=None):
    """Enforce the actual byte budget and wall-clock deadline before writing each chunk."""
    if limit < 0:
        raise InstallerError("転送・展開容量の上限を超えました。")
    reader = getattr(source, "read1", source.read)
    total, digest = 0, hashlib.sha256()
    while True:
        if deadline is not None:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise InstallerError("転送が制限時間を超えました。")
            _set_remaining_timeout(source, remaining)
        chunk = reader(min(TRANSFER_CHUNK, limit - total + 1))
        if not chunk:
            return total, digest.hexdigest()
        if deadline is not None and time.monotonic() > deadline:
            raise InstallerError("転送が制限時間を超えました。")
        if len(chunk) > limit - total:
            raise InstallerError("転送・展開容量の上限を超えました。")
        target.write(chunk)
        digest.update(chunk)
        total += len(chunk)


def validate_download_url(url):
    parsed = urllib.parse.urlsplit(url)
    hosts = {
        "api.github.com",
        "github.com",
        "objects.githubusercontent.com",
        "release-assets.githubusercontent.com",
        "builds.bepinex.dev",
    }
    if (
        parsed.scheme != "https"
        or parsed.hostname not in hosts
        or parsed.username is not None
        or parsed.password is not None
        or parsed.port not in (None, 443)
    ):
        raise InstallerError("許可された配布元のHTTPS URLではありません。")


class SecureRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        validate_download_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class Downloads:
    MAX_CACHE_BYTES = 2 * 1024 * 1024 * 1024
    STALE_PART_SECONDS = 24 * 60 * 60
    LRU_GRACE_SECONDS = 10 * 60

    def __init__(self, cache=None, log=print, deadline=None):
        self.cache = Path(
            cache
            or Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir()))
            / "UnityExplorerInstaller/cache"
        )
        self.cache.mkdir(parents=True, exist_ok=True)
        self.log = log
        self.deadline = deadline
        self.prune_cache()

    def prune_cache(self, protect=None):
        now = time.time()
        for part in self.cache.glob("*.part"):
            with contextlib.suppress(OSError):
                if part.is_file() and now - part.stat().st_mtime > self.STALE_PART_SECONDS:
                    part.unlink(missing_ok=True)
        archives = []
        total = 0
        for item in self.cache.glob("*.zip"):
            with contextlib.suppress(OSError):
                if not item.is_file():
                    continue
                st = item.stat()
                total += st.st_size
                archives.append((st.st_mtime_ns, st.st_mtime, st.st_size, item))
        if total <= self.MAX_CACHE_BYTES:
            return
        for _, mtime, size, item in sorted(archives):
            if total <= self.MAX_CACHE_BYTES:
                break
            if protect is not None and item == protect:
                continue
            if now - mtime < self.LRU_GRACE_SECONDS:
                continue
            with contextlib.suppress(OSError):
                item.unlink(missing_ok=True)
                total -= size

    def transfer(self, url, target, limit, max_seconds=240, deadline=None):
        validate_download_url(url)
        headers = {"User-Agent": f"Altiveil-UnityExplorer/{__version__}"}
        if urllib.parse.urlparse(url).hostname == "api.github.com":
            headers["Accept"] = "application/vnd.github+json"
        req = urllib.request.Request(url, headers=headers)
        shared_deadline = self.deadline if deadline is None else deadline
        effective_deadline = time.monotonic() + max_seconds
        if shared_deadline is not None:
            effective_deadline = min(effective_deadline, shared_deadline)
        remaining = effective_deadline - time.monotonic()
        if remaining <= 0:
            raise InstallerError("転送が制限時間を超えました。")
        with urllib.request.build_opener(SecureRedirect()).open(
            req, timeout=min(45.0, max(0.1, remaining))
        ) as response:
            validate_download_url(response.url)
            return copy_bounded(response, target, limit, deadline=effective_deadline)

    def fetch(self, url, limit=16 * 1024 * 1024, deadline=None):
        target = io.BytesIO()
        self.transfer(url, target, limit, max_seconds=30, deadline=deadline)
        return target.getvalue()

    def release(self, repo, tag="latest"):
        if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
            raise InstallerError("不正なリポジトリ名です。")
        suffix = "latest" if tag == "latest" else "tags/" + urllib.parse.quote(tag, safe="")
        return json.loads(self.fetch(f"https://api.github.com/repos/{repo}/releases/{suffix}"))

    def asset(self, release, name=None, pattern=None):
        matches = [
            a
            for a in release["assets"]
            if (a["name"] == name if name else re.fullmatch(pattern, a["name"]))
        ]
        if len(matches) != 1:
            raise InstallerError(
                f"対応配布物を一意に選べません: {name or pattern} / {release.get('tag_name')}"
            )
        asset = matches[0]
        return self.download(asset["browser_download_url"], asset.get("digest")), {
            "release": release["tag_name"],
            "asset": asset["name"],
            "url": asset["browser_download_url"],
            "publisher_digest": asset.get("digest"),
        }

    def download(self, url, digest=None):
        key = hashlib.sha256(url.encode()).hexdigest()
        path = self.cache / (key + ".zip")
        expected = (
            digest.split(":", 1)[1].lower() if digest and digest.startswith("sha256:") else None
        )
        if not path.exists() or not expected or sha(path) != expected:
            self.log("取得中: " + url.rsplit("/", 1)[-1])
            temp = path.with_suffix("." + uuid.uuid4().hex + ".part")
            try:
                with temp.open("xb") as target:
                    _, actual = self.transfer(url, target, 512 * 1024 * 1024)
                    if expected and actual != expected:
                        raise InstallerError("配布元SHA-256と一致しません。")
                    target.flush()
                    os.fsync(target.fileno())
                os.replace(temp, path)
            finally:
                temp.unlink(missing_ok=True)
            self.prune_cache(protect=path)
        else:
            with contextlib.suppress(OSError):
                os.utime(path, None)
        return path

    def loader(self, recipe, game, tag):
        kind = recipe["provision"]
        if kind == "bep5":
            release = self.release("BepInEx/BepInEx", tag)
            return self.asset(release, pattern=rf"BepInEx_win_{game.arch}_5\.[\d.]+\.zip")
        if kind in ("melon", "melon-legacy"):
            release = self.release(
                "LavaGang/MelonLoader",
                "v0.5.7" if kind == "melon-legacy" and tag == "latest" else tag,
            )
            if kind == "melon" and numbers(release["tag_name"]) < (0, 6):
                raise InstallerError("このプロファイルはMelonLoader 0.6以降が必要です。")
            if kind == "melon-legacy" and numbers(release["tag_name"])[:2] != (0, 5):
                raise InstallerError("旧MelonLoaderプロファイルは0.5系専用です。")
            return self.asset(release, name=f"MelonLoader.{game.arch}.zip")
        if kind == "be":
            url = "https://builds.bepinex.dev/projects/bepinex_be"
            page = self.fetch(url).decode("utf-8")
            runtime = "Mono" if game.backend == "mono" else "IL2CPP"
            choices = []
            for href in re.findall(r"href=[\"\']([^\"\']+)[\"\']", page):
                full = urllib.parse.urljoin(url, html.unescape(href))
                name = urllib.parse.unquote(full.rsplit("/", 1)[-1])
                match = re.fullmatch(
                    rf"BepInEx-Unity\.{runtime}-win-{game.arch}-6\.[\w.+-]+-be\.(\d+)\+[^/]+\.zip",
                    name,
                )
                if (
                    match
                    and urllib.parse.urlparse(full).hostname == "builds.bepinex.dev"
                    and (tag == "latest" or tag == match[1])
                ):
                    choices.append((int(match[1]), full, name))
            if not choices:
                raise InstallerError(
                    "対応するBepInEx 6 BEを取得できません。ビルド番号または手動ZIPを指定してください。"
                )
            build, full, name = max(choices)
            return self.download(full), {
                "release": f"be.{build}",
                "url": full,
                "asset": name,
                "publisher_digest": None,
            }
        raise InstallerError("ローダーの自動取得に対応していません。")


def allowed_payload(relative, role, recipe):
    parts = PurePosixPath(relative).parts
    top = parts[0].lower()
    if role == "explorer":
        if recipe["prefix"]:
            return top == "bepinex" and len(parts) > 2 and parts[1].lower() == "plugins"
        return top in ("mods", "userlibs") and len(parts) > 1
    if role != "loader":
        return False
    if len(parts) > 1:
        if recipe["loader"].startswith("bep"):
            return top in ("bepinex", "dotnet")
        if recipe["loader"].startswith("melon"):
            return top == "melonloader"
        return False
    return top in (
        "winhttp.dll",
        "version.dll",
        "dobby.dll",
        "doorstop_config.ini",
        ".doorstop_version",
        "changelog.txt",
        "license",
        "license.txt",
        "license.md",
        "notice.txt",
    )


def unpack(archive, stage, role, recipe, deadline=None):
    output, seen, seen_dirs = {}, set(), set()
    expanded = 0
    with zipfile.ZipFile(archive) as z:
        entries = z.infolist()
        if len(entries) > 20000 or sum(e.file_size for e in entries) > MAX_EXPANDED:
            raise InstallerError("ZIP展開サイズ/ファイル数が上限を超えています。")
        for entry in entries:
            if stat.S_ISLNK(entry.external_attr >> 16):
                raise InstallerError("ZIP内のシンボリックリンクは許可しません。")
            name = (
                entry.filename.replace("\\", "/").rstrip("/")
                if entry.is_dir()
                else entry.filename.replace("\\", "/")
            )
            if not name:
                continue
            safe_path(stage, name)
            if entry.is_dir():
                dir_rel = (
                    (recipe["prefix"] + "/" if role == "explorer" and recipe["prefix"] else "")
                    + name
                ).casefold()
                if dir_rel in seen:
                    raise InstallerError(
                        f"ZIP内でファイルとフォルダーのパスが衝突しています: {name}"
                    )
                seen_dirs.add(dir_rel)
                continue
            # UE ZIP root documentation is not a plugin payload.
            if (
                role == "explorer"
                and "/" not in name
                and Path(name).suffix.lower() in (".md", ".txt")
            ):
                continue
            relative = (
                recipe["prefix"] + "/" if role == "explorer" and recipe["prefix"] else ""
            ) + name
            if not allowed_payload(relative, role, recipe):
                raise InstallerError(f"想定外の配布物パス: {relative}")
            key = relative.casefold()
            if key in seen:
                raise InstallerError(f"ZIP内の重複パス: {relative}")
            parents = [
                p.as_posix().casefold()
                for p in PurePosixPath(relative).parents
                if p.as_posix() != "."
            ]
            if key in seen_dirs or any(parent in seen for parent in parents):
                raise InstallerError(
                    f"ZIP内でファイルとフォルダーのパスが衝突しています: {relative}"
                )
            seen.add(key)
            seen_dirs.update(parents)
            dest = safe_path(stage, relative)
            dest.parent.mkdir(parents=True, exist_ok=True)
            with z.open(entry) as src, dest.open("xb") as target:
                count, _ = copy_bounded(
                    src, target, min(MAX_ENTRY, MAX_EXPANDED - expanded), deadline=deadline
                )
                if count != entry.file_size:
                    raise InstallerError("ZIPの申告サイズと実展開サイズが一致しません。")
                expanded += count
            output[relative] = dest
    if role == "explorer":
        names = [p.name.casefold() for p in output.values()]
        for key in ("dll", "dependency"):
            if names.count(recipe[key].casefold()) != 1:
                raise InstallerError(
                    f"選択プロファイルに必要なDLLが一意に存在しません: {recipe[key]}"
                )
        for dependency in recipe.get("extra_dependencies", []):
            if names.count(dependency.casefold()) != 1:
                raise InstallerError(f"配布元の追加依存DLLが一意に存在しません: {dependency}")
        other = [
            name
            for name in names
            if name.startswith("unityexplorer")
            and name.endswith(".dll")
            and name != recipe["dll"].casefold()
        ]
        if other:
            raise InstallerError("別世代のUnityExplorer DLLが含まれています。")
    if role == "loader":
        expected = "winhttp.dll" if recipe["loader"].startswith("bep") else "version.dll"
        if expected not in output or pe_arch(output[expected]) not in ("x86", "x64"):
            raise InstallerError("対応するローダープロキシDLLがありません。")
    return output


@dataclass
class Plan:
    game: Game
    profile: str
    sources: list
    files: list
    warnings: list
    stage: str
    exe_hash: str
    guards: dict[str, str] = field(default_factory=dict)

    def public(self):
        result = asdict(self)
        result.pop("stage")
        for row in result["files"]:
            row.pop("source")
        return result

    def cleanup(self):
        shutil.rmtree(self.stage, ignore_errors=True)


def prepare(
    path,
    profile="auto",
    loader_zip=None,
    explorer_zip=None,
    loader_tag="latest",
    explorer_tag="latest",
    catalog=None,
    log=print,
    compat=True,
    explorer_source="default",
):
    game = detect(path)
    catalog = load_catalog(catalog)
    profile, recipe = choose_profile(game, profile, catalog)
    recipe, explorer, audited_hash = choose_explorer(
        game, profile, recipe, catalog, explorer_source, explorer_tag
    )
    unity66 = explorer.get("compat") == "unity66-mono"
    if unity66:
        if not compat or (explorer_zip and explorer_source == "default"):
            raise InstallerError(
                "Unity 6.6構成には検証済みZIPと互換処理が必須です。手動ZIPは配布元IDも明示してください。"
            )
        if loader_tag not in ("latest", explorer["loader_tag"]):
            raise InstallerError("Unity 6.6構成はMelonLoader 0.7.3で検証しています。")
        if game.profile and numbers(game.loader_version) != (0, 7, 3):
            raise InstallerError(
                "既存MelonLoaderは検証対象の0.7.3ではありません。自動置換しません。"
            )
        loader_tag = explorer["loader_tag"]
    stage = Path(tempfile.mkdtemp(prefix="ueinstaller-plan-"))
    sources, files, warnings = [], {}, list(game.warnings)
    guards = {}
    warnings.append("配布物の静的検査とゲーム内の動作確認は別です。実行時の互換性は未保証です。")
    try:
        deadline = time.monotonic() + 330
        client = Downloads(log=log, deadline=deadline)
        roles = ["explorer"] if game.profile else ["loader", "explorer"]
        if game.profile and loader_zip:
            raise InstallerError("既存ローダーがあるためloader-zipは指定できません。")
        for role in roles:
            manual = loader_zip if role == "loader" else explorer_zip
            if manual:
                archive, info = (
                    Path(manual),
                    {"role": role, "local": str(Path(manual).absolute()), "release": "manual"},
                )
                warnings.append(
                    f"手動{role} ZIPは利用者指定です。選択プロファイルとの対応を確認してください。"
                )
            elif role == "loader":
                archive, info = client.loader(recipe, game, loader_tag)
            else:
                release = client.release(explorer["repo"], explorer["tag"])
                archive, info = client.asset(release, name=recipe["asset"])
            info.update(role=role, sha256=sha(archive))
            if role == "loader" and unity66 and info["sha256"] != explorer["loader_sha256"]:
                raise InstallerError("検証済みMelonLoader ZIPのSHA-256と一致しません。")
            if role == "explorer":
                verified = bool(audited_hash and (not manual or explorer_source != "default"))
                if verified and info["sha256"] != audited_hash:
                    raise InstallerError("静的検証済み配布物のSHA-256と一致しません。")
                info.update(
                    repository=explorer["repo"],
                    static_verified=verified,
                    runtime_verified=False,
                )
                if explorer.get("note"):
                    warnings.append(explorer["note"])
            sources.append(info)
            extracted = unpack(archive, stage / role, role, recipe, deadline=deadline)
            if role == "loader":
                proxy = extracted.get("winhttp.dll") or extracted.get("version.dll")
                if pe_arch(proxy) != game.arch:
                    raise InstallerError("ローダーZIPの32/64bitがゲームと一致しません。")
                if recipe["loader"].startswith("bep"):
                    expected = (
                        "BepInEx/core/BepInEx.dll"
                        if recipe["loader"] == "bep5"
                        else "BepInEx/core/BepInEx.Unity."
                        + ("Mono" if game.backend == "mono" else "IL2CPP")
                        + ".dll"
                    )
                    if expected not in extracted:
                        raise InstallerError(
                            f"ローダーZIPの世代/実行形態が異なります。必要: {expected}"
                        )
                    if recipe["loader"] == "bep5" and not file_version(
                        extracted[expected]
                    ).startswith("5."):
                        raise InstallerError("BepInEx 5のバージョンを確認できません。")
            if set(k.casefold() for k in files) & set(k.casefold() for k in extracted):
                raise InstallerError("配布物同士のパスが重複しています。")
            files.update(extracted)
        # Existing copies in a different plugin directory would load twice.
        planned = {k.casefold() for k in files}
        for base in (
            Path(game.root) / "BepInEx/plugins",
            Path(game.root) / "Mods",
            Path(game.root) / "UserLibs",
        ):
            if base.exists():
                for p in base.rglob("*.dll"):
                    if (
                        "unityexplorer" in p.name.lower()
                        and p.relative_to(game.root).as_posix().casefold() not in planned
                    ):
                        raise InstallerError(
                            f"別の場所にUnityExplorerがあります。重複導入を避けるため先に整理してください: {p}"
                        )
        if needs_mono_path_launcher(game, profile) and compat:
            from .compat import apply_mono_path_launcher

            apply_mono_path_launcher(game, files, stage, log)
            warnings.append(
                "Unity 2019.2 Monoの非ASCIIパス対策を追加します。Altiveil-Launch.exeから"
                "起動してください。"
            )
        native_scene_support = explorer.get("native_scene_support", False) and verified
        if unity66:
            from .compat import apply_unity66_compat

            guards = apply_unity66_compat(game, files, stage, log)
        if (
            numbers(game.unity)[:2] == (6000, 3)
            and profile == "bep5-mono"
            and compat
            and not native_scene_support
        ):
            from .compat import apply_scene_compat

            apply_scene_compat(game, files, stage, log)
            warnings.append(
                "Unity 6.3互換修正: 該当する旧API参照のみ修正。実ゲームで起動検証が必要です。"
            )
        elif numbers(game.unity) >= (6000, 3) and not native_scene_support:
            warnings.append(
                "この組み合わせのUnity 6.3以降の自動互換修正は未検証です。ログ診断を行ってください。"
            )
        rows = []
        for rel, source in sorted(files.items()):
            dest = safe_path(game.root, rel)
            old = sha(dest) if dest.is_file() else None
            if dest.exists() and not dest.is_file():
                raise InstallerError(f"配置先がファイルではありません: {dest}")
            new = sha(source)
            rows.append(
                {
                    "path": rel,
                    "source": str(source),
                    "before": old,
                    "after": new,
                    "action": "unchanged" if old == new else "replace" if old else "add",
                    "size": source.stat().st_size,
                }
            )
        return Plan(game, profile, sources, rows, warnings, str(stage), sha(game.exe), guards)
    except BaseException:
        shutil.rmtree(stage, ignore_errors=True)
        raise


def running_game(exe):
    if os.name != "nt":
        return False
    import ctypes.wintypes as wintypes

    class PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.c_size_t),
            ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", wintypes.LONG),
            ("dwFlags", wintypes.DWORD),
            ("szExeFile", wintypes.WCHAR * 260),
        ]

    target = Path(exe).name.casefold()
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    kernel32.Process32FirstW.restype = wintypes.BOOL
    kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    kernel32.Process32NextW.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL

    invalid_handle = ctypes.c_void_p(-1).value
    snap = invalid_handle
    for _ in range(5):
        snap = kernel32.CreateToolhelp32Snapshot(0x00000002, 0)
        if snap is not None and snap != invalid_handle:
            break
        if ctypes.get_last_error() != 24:
            break
    if snap is None or snap == invalid_handle:
        raise InstallerError("ゲーム起動状態を確認できません（プロセス一覧取得に失敗しました）。")
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        if not kernel32.Process32FirstW(snap, ctypes.byref(entry)):
            err = ctypes.get_last_error()
            if err == 18:
                return False
            raise InstallerError(f"ゲーム起動状態を確認できません（Win32 error: {err}）。")
        while True:
            # Include DOS aliases by conservatively matching the executable name.
            if entry.szExeFile.casefold() == target:
                return True
            if not kernel32.Process32NextW(snap, ctypes.byref(entry)):
                err = ctypes.get_last_error()
                if err == 18:
                    return False
                raise InstallerError(f"ゲーム起動状態を確認できません（Win32 error: {err}）。")
    finally:
        kernel32.CloseHandle(snap)


class Lock:
    def __init__(self, root):
        self.path = safe_path(root, ".ue-installer/operation.lock")

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            self.fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o600)
            os.lseek(self.fd, 0, 0)
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(self.fd, msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as e:
            if hasattr(self, "fd"):
                os.close(self.fd)
            raise InstallerError("別のインストーラーが操作中です。") from e
        return self

    def __exit__(self, *args):
        os.close(self.fd)


def histories(root):
    base = safe_path(root, ".ue-installer/history")
    if not base.exists():
        return []
    result = []
    for p in sorted(base.glob("*/manifest.json")):
        safe_path(root, p.relative_to(root).as_posix())
        try:
            value = json.loads(p.read_text(encoding="utf-8"))
            validate_manifest(root, p, value)
        except (ValueError, TypeError, KeyError) as error:
            raise InstallerError(f"導入履歴が不正です。自動変更を停止: {p}") from error
        result.append((p, value))
    return sorted(result, key=lambda item: (item[1].get("created", 0), item[1].get("id", "")))


def validate_manifest(root, path, manifest):
    """Reject ambiguous or corrupted journals before deriving any write action."""
    if not isinstance(manifest, dict):
        raise ValueError("Manifest must be an object")
    if manifest.get("status") not in {
        "installing",
        "installed",
        "rolling-back",
        "rolled-back",
        "recovery-required",
    }:
        raise ValueError("Unknown transaction status")
    if manifest.get("id") != path.parent.name:
        raise ValueError("Transaction ID does not match its directory")
    created = manifest.get("created")
    if type(created) not in (int, float) or not 0 <= created < float("inf"):
        raise ValueError("Invalid transaction timestamp")
    game = manifest.get("game")
    if not isinstance(game, dict) or not isinstance(game.get("exe"), str):
        raise ValueError("Missing game executable")
    exe = Path(game["exe"])
    if exe.parent != Path(root) or exe.suffix.lower() != ".exe":
        raise ValueError("Game executable does not belong to this directory")
    rows = manifest.get("files")
    if not isinstance(rows, list) or len(rows) > 40000:
        raise ValueError("Invalid file list")
    seen = set()
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("path"), str):
            raise ValueError("Invalid file record")
        safe_path(root, row["path"])
        key = row["path"].replace("\\", "/").casefold()
        if key in seen:
            raise ValueError("Duplicate file record")
        seen.add(key)
        before, after = row.get("before"), row.get("after")
        if not isinstance(after, str) or not re.fullmatch(r"[0-9a-f]{64}", after):
            raise ValueError("Invalid destination hash")
        if before is not None and (
            not isinstance(before, str) or not re.fullmatch(r"[0-9a-f]{64}", before)
        ):
            raise ValueError("Invalid backup hash")
        expected = "unchanged" if before == after else "add" if before is None else "replace"
        if row.get("action") != expected:
            raise ValueError("File action contradicts its hashes")
        if "before_readonly" in row and type(row["before_readonly"]) is not bool:
            raise ValueError("Invalid readonly metadata")


def current_hash(path):
    """Missing is distinct from a directory or another non-regular object."""
    if not path.exists():
        return None
    if not path.is_file():
        raise InstallerError(f"対象パスが通常ファイルではありません: {path}")
    return sha(path)


def rollback_manifest(root, path, manifest):
    # Verify ALL paths and backups before making any changes, including untrusted journals.
    operations = []
    for row in manifest["files"]:
        if row["action"] == "unchanged":
            continue
        dest = safe_path(root, row["path"])
        current = current_hash(dest)
        if current == row["before"]:
            continue
        if current != row["after"]:
            raise InstallerError(f"導入後に変更されています。取り消しを中止: {row['path']}")
        backup = safe_path(path.parent, "backup/" + row["path"]) if row["before"] else None
        if backup and (not backup.is_file() or sha(backup) != row["before"]):
            raise InstallerError(f"バックアップが不正です: {row['path']}")
        if backup:
            operations.append((dest, backup, row["before"], bool(row.get("before_readonly"))))
        else:
            operations.append((dest, None, None, False))
    manifest["status"] = "rolling-back"
    write_json(path, manifest)
    for dest, backup, expected_hash, was_readonly in reversed(operations):
        if backup:
            temp = dest.with_name(dest.name + ".ue-restore-" + uuid.uuid4().hex)
            try:
                shutil.copy2(backup, temp)
                ensure_writable(temp)
                flush_file(temp)
                if sha(temp) != expected_hash:
                    raise InstallerError(f"復元コピーの検証に失敗しました: {dest}")
                ensure_writable(dest)
                replace_with_retry(temp, dest)
                restore_readonly(dest, was_readonly)
            finally:
                ensure_writable(temp)
                temp.unlink(missing_ok=True)
        else:
            ensure_writable(dest)
            dest.unlink()
    manifest["status"] = "rolled-back"
    write_json(path, manifest)


def install(plan, replace=False, log=print):
    root = Path(plan.game.root)
    if any(r["action"] == "replace" for r in plan.files) and not replace:
        raise InstallerError(
            "既存ファイルの置換があります。プレビューを確認し、置換を許可してください（CLI: --replace）。"
        )
    with Lock(root):
        if running_game(plan.game.exe):
            raise InstallerError("ゲームを終了してから導入してください。")
        if any(
            v["status"] in ("installing", "rolling-back", "recovery-required")
            for _, v in histories(root)
        ):
            raise InstallerError("未完了の操作があります。先にrollbackを実行してください。")
        if sha(plan.game.exe) != plan.exe_hash or detect(plan.game.exe) != plan.game:
            raise InstallerError("プレビュー後にゲーム環境が変わりました。再解析してください。")
        for relative, expected in plan.guards.items():
            if current_hash(safe_path(root, relative)) != expected:
                raise InstallerError(
                    "互換処理の参照DLLがプレビュー後に変更されました。再取得してください。"
                )
        for row in plan.files:
            dest = safe_path(root, row["path"])
            current = current_hash(dest)
            if current != row["before"] or sha(row["source"]) != row["after"]:
                raise InstallerError(f"プレビュー後に変更されました: {row['path']}")
        if all(r["action"] == "unchanged" for r in plan.files):
            return {"status": "unchanged", "message": "全ファイルが導入済みです。"}
        ident = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:8]
        history = safe_path(root, ".ue-installer/history/" + ident)
        history.mkdir(parents=True)
        path = history / "manifest.json"
        # Complete backups and record original read-only flags before deep-copying plan.public().
        for row in plan.files:
            if row["action"] == "replace":
                src_dest = safe_path(root, row["path"])
                row["before_readonly"] = is_readonly_file(src_dest)
                backup = safe_path(history, "backup/" + row["path"])
                backup.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src_dest, backup)
                ensure_writable(backup)
                flush_file(backup)
                if sha(backup) != row["before"]:
                    raise InstallerError("バックアップ検証に失敗しました。")
        manifest = plan.public() | {"id": ident, "status": "installing", "created": time.time()}
        write_json(path, manifest)
        try:
            for row in plan.files:
                if row["action"] == "unchanged":
                    continue
                dest = safe_path(root, row["path"])
                dest.parent.mkdir(parents=True, exist_ok=True)
                temp = dest.with_name(dest.name + ".ue-install-" + ident)
                try:
                    shutil.copy2(row["source"], temp)
                    ensure_writable(temp)
                    flush_file(temp)
                    if sha(temp) != row["after"]:
                        raise InstallerError("コピー後のSHA-256が一致しません。")
                    ensure_writable(dest)
                    replace_with_retry(temp, dest)
                finally:
                    ensure_writable(temp)
                    temp.unlink(missing_ok=True)
                log(f"{row['action']}: {row['path']}")
            manifest["status"] = "installed"
            write_json(path, manifest)
        except BaseException:
            try:
                rollback_manifest(root, path, manifest)
            except BaseException:
                manifest["status"] = "recovery-required"
                write_json(path, manifest)
            raise
    return {
        "status": "installed",
        "manifest": str(path),
        "files": len(plan.files),
        "runtime_verified": False,
        "launcher": str(root / "Altiveil-Launch.exe")
        if any(r["path"] == "Altiveil-Launch.exe" for r in plan.files)
        else None,
    }


def probe_lock_active(root):
    try:
        with Lock(root):
            return False
    except InstallerError:
        return True


def inspect_histories(root):
    """Read-only generation-chain inspection of installation journals and backups."""
    root = Path(root).absolute()
    base = safe_path(root, ".ue-installer/history")
    if not base.exists():
        return {"lock_active": probe_lock_active(root), "histories": []}
    lock_active = probe_lock_active(root)
    parsed, records = [], []
    for path in sorted(base.glob("*/manifest.json")):
        try:
            safe_path(root, path.relative_to(root).as_posix())
            manifest = json.loads(path.read_text(encoding="utf-8"))
            validate_manifest(root, path, manifest)
            parsed.append((path, manifest))
        except (OSError, ValueError, TypeError, KeyError, InstallerError) as error:
            records.append(
                {
                    "id": path.parent.name,
                    "manifest": str(path),
                    "status": "invalid-manifest",
                    "created": 0,
                    "issues": [
                        {"path": path.name, "kind": "invalid-manifest", "detail": str(error)}
                    ],
                }
            )
    parsed.sort(key=lambda item: (item[1]["created"], item[1]["id"]))
    active = [item for item in parsed if item[1]["status"] != "rolled-back"]
    next_before = {}
    for idx, (_, manifest) in enumerate(active):
        for row in manifest["files"]:
            if row["action"] == "unchanged":
                continue
            key = row["path"].casefold()
            for later_idx in range(idx + 1, len(active)):
                match = next(
                    (
                        r
                        for r in active[later_idx][1]["files"]
                        if r["action"] != "unchanged" and r["path"].casefold() == key
                    ),
                    None,
                )
                if match is not None:
                    next_before[(manifest["id"], key)] = match["before"]
                    break
    for path, manifest in parsed:
        issues = []
        is_active = manifest["status"] != "rolled-back"
        for row in manifest["files"]:
            if row["action"] == "unchanged":
                continue
            key = row["path"].casefold()
            if is_active:
                if (manifest["id"], key) in next_before:
                    expected_next = next_before[(manifest["id"], key)]
                    if expected_next != row["after"]:
                        issues.append(
                            {
                                "path": row["path"],
                                "kind": "chain-mismatch",
                                "detail": "superseded generation before-hash mismatch",
                            }
                        )
                else:
                    try:
                        dest = safe_path(root, row["path"])
                        current = current_hash(dest)
                        if current not in (row["before"], row["after"]):
                            issues.append(
                                {
                                    "path": row["path"],
                                    "kind": "drifted",
                                    "detail": "destination modified externally",
                                }
                            )
                    except (OSError, InstallerError) as error:
                        issues.append(
                            {
                                "path": row["path"],
                                "kind": "non-regular-file",
                                "detail": str(error),
                            }
                        )
            if row["before"] is not None:
                try:
                    backup = safe_path(path.parent, "backup/" + row["path"])
                    if not backup.is_file():
                        issues.append(
                            {
                                "path": row["path"],
                                "kind": "missing-backup",
                                "detail": "backup missing",
                            }
                        )
                    elif sha(backup) != row["before"]:
                        issues.append(
                            {
                                "path": row["path"],
                                "kind": "backup-hash-mismatch",
                                "detail": "backup hash mismatch",
                            }
                        )
                except (OSError, InstallerError) as error:
                    issues.append(
                        {"path": row["path"], "kind": "non-regular-file", "detail": str(error)}
                    )
        records.append(
            {
                "id": manifest["id"],
                "manifest": str(path),
                "status": manifest["status"],
                "created": manifest["created"],
                "issues": issues,
            }
        )
    return {
        "lock_active": lock_active,
        "histories": sorted(records, key=lambda item: (item.get("created", 0), item.get("id", ""))),
    }


def rollback(root):
    root = Path(root).absolute()
    with Lock(root):
        active = [(p, v) for p, v in histories(root) if v["status"] != "rolled-back"]
        if not active:
            raise InstallerError("取り消せる導入履歴がありません。")
        path, manifest = active[-1]
        exe = safe_path(root, Path(manifest["game"]["exe"]).name)
        if running_game(exe):
            raise InstallerError("ゲームを終了してから取り消してください。")
        rollback_manifest(root, path, manifest)
    return {
        "status": "rolled-back",
        "manifest": str(path),
        "note": "起動後にゲームやローダーが生成した設定・ログは保持します。",
    }


def is_readonly_file(path):
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return False
    return stat.S_ISREG(st.st_mode) and not bool(st.st_mode & stat.S_IWRITE)


def ensure_writable(path):
    """Clear read-only bit on regular non-symlink files so they can be replaced or removed."""
    target = Path(path)
    try:
        st = os.lstat(target)
    except FileNotFoundError:
        return
    if not stat.S_ISREG(st.st_mode):
        return
    if not (st.st_mode & stat.S_IWRITE):
        os.chmod(target, st.st_mode | stat.S_IWRITE)


def restore_readonly(path, readonly):
    if not readonly:
        return
    target = Path(path)
    try:
        st = os.lstat(target)
    except FileNotFoundError:
        return
    if stat.S_ISREG(st.st_mode) and (st.st_mode & stat.S_IWRITE):
        os.chmod(target, st.st_mode & ~stat.S_IWRITE)


def replace_with_retry(src, dst):
    """Retry transient Windows AV sharing/access locks during atomic file replacement."""
    delays = (0.05, 0.1, 0.2, 0.4, 0.8) if os.name == "nt" else ()
    for delay in delays:
        try:
            os.replace(src, dst)
            return
        except PermissionError as error:
            if getattr(error, "winerror", None) not in (5, 32):
                raise
            time.sleep(delay)
    os.replace(src, dst)


def flush_file(path):
    """Flush copied content before publishing; not a power-loss durability proof."""
    with Path(path).open("r+b") as stream:
        os.fsync(stream.fileno())


def needs_mono_path_launcher(game, profile):
    """Keep automatic application within the observed engine/loader/path combination."""
    return (
        profile == "bep5-mono"
        and game.backend == "mono"
        and game.arch == "x64"
        and numbers(game.unity)[:2] == (2019, 2)
        and not str(game.root).isascii()
    )


def log_findings(text):
    """Classify observed log signatures, without claiming a proven repair."""
    findings = []

    def add(code, stage, hint):
        findings.append({"code": code, "stage": stage, "hint": hint})

    if all(
        signature in text
        for signature in (
            "StackTraceFixes.OnILChainRefresh",
            "NullReferenceException",
            "HarmonyInteropFix.Apply",
        )
    ):
        add(
            "harmony-stacktrace-preloader",
            "loader-preloader",
            "UnityExplorerより前のHarmony初期化で停止しています。Unity 2019.2 Monoの"
            "日本語パスで確認した症状です。該当環境では再計画・導入後、Altiveil-Launch.exe"
            "から起動してください。同じ例外でも別原因の可能性があり、ログだけでは断定できません。",
        )
    if "StartCoroutineManaged2" in text and "UnityEngine.Application:.cctor" in text:
        add(
            "early-entrypoint-coroutine",
            "plugin-initialization",
            "Application初期化中のコルーチン開始が記録されています。ネイティブクラッシュを"
            "伴う場合はBepInExの初期化が早すぎる可能性があります。公式の"
            "Preloader.Entrypoint Type=MonoBehaviourを個別検証してください。",
        )
    if "String conversion error: Illegal byte sequence" in text and "get_code_base" in text:
        add(
            "mono-codebase-encoding",
            "assembly-loading",
            "MonoのアセンブリCodeBase文字列変換に失敗しています。日本語などを含むパスとの"
            "関係を確認してください。文字列変換の解消だけではUnityExplorerの動作成功を意味しません。",
        )
    if "UnityHelpers.ToSceneHandle" in text and "NullReferenceException" in text:
        add(
            "scene-handle-layout-incompatible",
            "explorer-ui",
            "UniverseLibのシーンハンドル変換に失敗しています。Unity 6.6の64ビットEntityIdは"
            "既存の32ビット前提の実装と互換性がありません。フィールド名の置換や整数の切り詰めでは"
            "修復できません。Unity 6000.6 Mono x64なら専用のjettcodey-unity66構成を確認してください。",
        )
    if re.search(r"EntryPointNotFoundException:[^\r\n]*imageOpen[^\r\n]*MonoAssemblyHelper", text):
        add(
            "bepinex-mono-image-open",
            "loader-preloader",
            "BepInEx Monoプリローダーのネイティブ関数解決に失敗しています。"
            "UnityExplorerのUI生成より前の問題です。ローダー・Doorstop・ゲーム内Monoの"
            "組合せと読み込み先を確認してください。ログだけでは原因や修正方法を断定できません。",
        )
    if re.search(r"\b0 plugins? to load\b", text, re.I):
        add(
            "no-plugins-discovered",
            "plugin-discovery",
            "プラグイン検出数が0です。UnityExplorerの修復成功を意味しません。"
            "配置、ローダー世代、Mono/IL2CPP、依存DLLを確認してください。",
        )
    if re.search(r"Game Type:\s*Mono(?:BleedingEdge)?\b", text) and re.search(
        r"Melon Assembly loaded:[^\r\n]*UnityExplorer\.ML\.IL2CPP[^\r\n]*\.dll", text
    ):
        add(
            "explorer-backend-mismatch",
            "plugin-load",
            "MonoゲームでIL2CPP用UnityExplorerを読み込んだ記録があります。"
            "ゲーム方式とローダー世代に一致する配布物を選んでください。"
            ".NETの追加インストールだけで解消すると判断しないでください。",
        )
    if "MelonLoader.Bootstrap" in text and re.search(
        r"Mono MelonLoader assembly not found at:", text
    ):
        add(
            "melon-bootstrap-missing-assembly",
            "loader-bootstrap",
            "MelonLoaderの起動処理が本体DLLを見つけられていません。"
            "削除残りや不完全な配置を確認してください。version.dll等は名前だけで"
            "所有元を断定せず、由来を確認してからバックアップ・復旧してください。",
        )
    if "Unable to start Unity log writer" in text:
        add(
            "unity-log-writer-unavailable",
            "logging",
            "Unityログ転送の開始に失敗しています。この行だけではローダー全体の停止を"
            "意味しません。後続のPreloader・Chainloader・UnityExplorerの記録も確認してください。",
        )
    if "MelonLoader.BootstrapInterop::" in text and "cant resolve internal call" in text:
        add(
            "melon-bootstrap-interop",
            "loader-bootstrap",
            "MelonLoaderのBootstrapInterop内部呼び出しを解決できていません。"
            "ローダーとゲーム内Monoの組合せを確認してください。"
            "これだけでゲームのMonoが破損しているとは断定できません。",
        )
    if "Alias cleanup failed:" in text:
        add(
            "launcher-alias-cleanup-failed",
            "launcher",
            "Altiveil-Launch.exeによる一時ドライブ割り当ての解除に失敗した記録があります。"
            "不要なドライブ割り当てが残っている場合はOS再起動または手動確認を行ってください。",
        )
    return findings


def player_log_path(root):
    """Locate one game's standard Player.log; never interpret app.info as a path."""
    local = os.environ.get("LOCALAPPDATA")
    if not local:
        return None
    candidates = [
        p for p in root.glob("*_Data/app.info") if (root / (p.parent.name[:-5] + ".exe")).is_file()
    ]
    if len(candidates) != 1:
        return None
    try:
        info = safe_path(root, candidates[0].relative_to(root).as_posix())
        with info.open("rb") as stream:
            data = stream.read(8193)
        if len(data) > 8192:
            return None
        names = data.decode("utf-8-sig").splitlines()
        if len(names) != 2 or any(not n or "/" in n or "\\" in n for n in names):
            return None
        return safe_path(Path(local).parent / "LocalLow", "/".join([*names, "Player.log"]))
    except (OSError, UnicodeError, InstallerError):
        return None


SESSION_BANNER_RE = re.compile(
    r"(?m)^\ufeff?(?:\[Message:\s*BepInEx\]\s*BepInEx\s+\d|\[[\d:.]+\]\s*(?:\[MelonLoader\]\s*)?MelonLoader\s+v|MelonLoader\s+v\d)"
)


def read_latest_session(path, window=512 * 1024, scan_limit=4 * 1024 * 1024):
    """Read backward from EOF to isolate the newest loader session, or keep head+tail when no banner exists."""
    with path.open("rb") as f:
        info = os.fstat(f.fileno())
        size = info.st_size
        start = max(0, size - min(size, scan_limit))
        f.seek(start)
        raw = f.read(size - start)
        text = raw.decode("utf-8", "replace").lstrip("\ufeff")
        markers = list(SESSION_BANNER_RE.finditer(text))
        if markers:
            latest = text[markers[-1].start() :]
            isolated = len(markers) > 1 or markers[-1].start() > 0
            latest_bytes = latest.encode("utf-8")
            if len(latest_bytes) > window:
                latest = latest_bytes[-window:].decode("utf-8", "replace")
                used_bytes = window
            else:
                used_bytes = len(latest_bytes)
            return info, latest, isolated, max(0, size - used_bytes)
        f.seek(0)
        head = f.read(256 * 1024)
        f.seek(max(len(head), size - 256 * 1024))
        tail = f.read(256 * 1024) if size > len(head) else b""
    combined = (head + b"\n" + tail).decode("utf-8", "replace")
    return info, combined, False, max(0, size - len(head) - len(tail))


def read_latest_launcher_log(path):
    with path.open("rb") as f:
        info = os.fstat(f.fileno())
        f.seek(max(0, info.st_size - 64 * 1024))
        text = f.read(64 * 1024).decode("utf-8", "replace").lstrip("\ufeff")
    markers = list(re.finditer(r"(?m)^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}", text))
    latest = text[markers[-1].start() :] if markers else text
    errors = [
        line[:700]
        for line in latest.splitlines()
        if "Alias cleanup failed:" in line or "Launcher failed:" in line
    ]
    return {
        "path": str(path),
        "modified": info.st_mtime,
        "findings": log_findings(latest),
        "error_lines": list(dict.fromkeys(errors))[:20],
        "status": "launcher-warning" if errors else "launcher-ok",
    }


def diagnose(root):
    root = Path(root).absolute()
    results = []
    launchers = []
    active = [v for _, v in histories(root) if v["status"] == "installed"]
    installed = active[-1]["created"] if active else 0
    paths = [
        safe_path(root, relative)
        for relative in (
            "BepInEx/LogOutput.log",
            "BepInEx/LogOutput.txt",
            "MelonLoader/Latest.log",
        )
    ]
    # Early Harmony failures happen before LogOutput.log exists. Only the newest
    # preloader report is relevant; old reports remain available on disk.
    preloaders = [p for p in root.glob("preloader_*.log") if p.is_file()]
    if preloaders:
        newest = max(preloaders, key=lambda p: (p.stat().st_mtime_ns, p.name))
        paths.append(safe_path(root, newest.name))
    player = player_log_path(root)
    if player is not None:
        paths.append(player)
    for path in paths:
        if not path.is_file():
            continue
        info, text, session_isolated, omitted = read_latest_session(path)
        errors = [
            line[:700]
            for line in text.splitlines()
            if re.search(r"Exception|\[Error|\[Fatal", line, re.I)
        ]
        initialized = bool(
            re.search(
                r"\bUnityExplorer(?:Plus)?\s+\d[\w.\-+]*(?:\s+\([^\r\n)]*\))?\s+initialized\.",
                text,
            )
        )
        findings = log_findings(text)
        hints = [finding["hint"] for finding in findings]
        if "Scene.get_handle" in text or "Scene::get_handle" in text or "Scene.m_Handle" in text:
            hints.append(
                "Scene API互換問題。Unity 6.3用パッチを6.6へ流用せず、対応範囲を確認してください。"
            )
        if "GetNameInternal" in text and "GetAllScenes" in text:
            hints.append(
                "シーン検出のフォールバック警告。UI初期化と実際のシーン一覧を確認してください。"
            )
        stale = (info.st_mtime + 2.0) < installed
        results.append(
            {
                "path": str(path),
                "modified": info.st_mtime,
                "omitted_bytes": omitted,
                "session_isolated": session_isolated,
                "stale": stale,
                "ui_initialized": initialized,
                "error_lines": list(dict.fromkeys(errors))[:20],
                "hints": hints,
                "findings": findings,
                "status": "stale-log"
                if stale
                else "initialized-with-warnings"
                if initialized and (errors or findings)
                else "initialized"
                if initialized
                else "not-confirmed",
            }
        )
    launch_log = safe_path(root, ".ue-installer/launch.log")
    if launch_log.is_file():
        launchers.append(read_latest_launcher_log(launch_log))
    return {
        "logs": results,
        "launchers": launchers,
        "note": "画面操作は未検証です。ログがない/古い場合はゲームを手動起動してから再診断してください。",
    }
