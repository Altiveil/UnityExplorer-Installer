"""Manual opt-in audit of all pinned catalog.json loaders, explorers, digests, and payloads."""

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ueinstaller.core import Downloads, Game, load_catalog, sha, unpack


def main():
    catalog = load_catalog()
    failures = []
    with tempfile.TemporaryDirectory(prefix="altiveil-catalog-audit-") as tmp:
        stage = Path(tmp)
        client = Downloads(cache=stage / "cache", log=lambda msg: print(msg, file=sys.stderr))
        for source_id, source in catalog.get("explorer_sources", {}).items():
            try:
                release = client.release(source["repo"], source["tag"])
            except Exception as error:
                failures.append(f"{source_id}: release fetch failed: {error}")
                continue
            for profile_id, entry in source["profiles"].items():
                recipe = dict(catalog["profiles"][profile_id])
                for key in ("asset", "dll", "dependency", "extra_dependencies"):
                    if key in entry:
                        recipe[key] = entry[key]
                try:
                    archive, info = client.asset(release, name=recipe["asset"])
                    actual = sha(archive)
                    if actual != entry["sha256"]:
                        raise ValueError(f"sha256 mismatch: {actual} != {entry['sha256']}")
                    if info.get("publisher_digest") and info["publisher_digest"] != actual:
                        raise ValueError(
                            f"publisher_digest mismatch: {info['publisher_digest']} != {actual}"
                        )
                    unpack(archive, stage / "ex" / source_id / profile_id, "explorer", recipe)
                    print(f"OK explorer {source_id}/{profile_id} ({info['asset']})")
                except Exception as error:
                    failures.append(f"explorer {source_id}/{profile_id}: {error}")
        checked_loaders = set()
        for _profile_id, recipe in catalog["profiles"].items():
            provision = recipe.get("provision")
            if not provision:
                continue
            for arch in ("x64", "x86"):
                key = (provision, recipe["loader"], arch)
                if key in checked_loaders:
                    continue
                checked_loaders.add(key)
                dummy = Game(
                    str(stage),
                    "Game.exe",
                    "Game_Data",
                    recipe["backend"],
                    arch,
                    "2021.3.25f1",
                    None,
                )
                try:
                    archive, info = client.loader(recipe, dummy, "latest")
                    actual = sha(archive)
                    if info.get("publisher_digest") and info["publisher_digest"] != actual:
                        raise ValueError(
                            f"loader publisher_digest mismatch: {info['publisher_digest']} != {actual}"
                        )
                    unpack(
                        archive,
                        stage / "ld" / f"{provision}-{recipe['loader']}-{arch}",
                        "loader",
                        recipe,
                    )
                    print(f"OK loader {provision}/{recipe['loader']}/{arch} ({info.get('asset')})")
                except Exception as error:
                    failures.append(f"loader {provision}/{recipe['loader']}/{arch}: {error}")
    if failures:
        print(json.dumps({"failures": failures}, ensure_ascii=False, indent=2), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
