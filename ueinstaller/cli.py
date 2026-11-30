import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .core import (
    asdict,
    detect,
    diagnose,
    inspect_histories,
    install,
    prepare,
    resources,
    rollback,
)


def parser():
    p = argparse.ArgumentParser(description="UnityExplorer Installer — Windows GUI + CLI")
    p.add_argument("--version", action="version", version=__version__)
    subs = p.add_subparsers(dest="command")
    subs.add_parser("gui", help="GUIを開く")
    subs.add_parser("licenses", help="同梱ライセンス全文をJSONで表示")
    for name in ("inspect", "plan", "install", "diagnose", "history", "rollback"):
        sub = subs.add_parser(name)
        sub.add_argument("path", help="ゲームEXEまたはゲームフォルダー")
        if name in ("plan", "install"):
            sub.add_argument("--profile", default="auto")
            sub.add_argument("--explorer-source", default="default", help="検証済み配布元ID")
            sub.add_argument(
                "--loader-tag", default="latest", help="GitHubタグ / BepInEx 6 BEビルド番号"
            )
            sub.add_argument("--explorer-tag", default="latest")
            sub.add_argument("--loader-zip", help="手動ローダーZIP")
            sub.add_argument("--explorer-zip", help="手動UnityExplorer ZIP")
            sub.add_argument("--catalog", help="拡張カタログJSON")
            sub.add_argument(
                "--no-compat",
                action="store_true",
                help="互換修正を無効化（6.6専用構成では使用不可）",
            )
        if name == "install":
            sub.add_argument(
                "--replace",
                action="store_true",
                help="プレビューに示された既存ファイルをバックアップして置換",
            )
    return p


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if stream and hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = parser().parse_args(argv)
    if args.command in (None, "gui"):
        print(
            "GUIはAltiveil-UnityExplorer.exeを起動してください。CLIコマンドは --help で確認できます。",
            file=sys.stderr,
        )
        return 2
    plan = None
    try:
        if args.command == "licenses":
            path = resources() / "notices.txt"
            if not getattr(sys, "frozen", False):
                path = resources() / "desktop/frontend/notices.txt"
            result = {"licenses": path.read_text(encoding="utf-8")}
        elif args.command == "inspect":
            result = asdict(detect(args.path))
        elif args.command in ("plan", "install"):
            options = {
                name: getattr(args, name)
                for name in (
                    "profile",
                    "explorer_source",
                    "loader_zip",
                    "explorer_zip",
                    "loader_tag",
                    "explorer_tag",
                    "catalog",
                )
            }
            plan = prepare(
                args.path,
                **options,
                compat=not args.no_compat,
                log=lambda s: print(s, file=sys.stderr),
            )
            result = (
                plan.public()
                if args.command == "plan"
                else install(plan, replace=args.replace, log=lambda s: print(s, file=sys.stderr))
            )
        else:
            root = Path(args.path).absolute()
            if root.is_file():
                root = root.parent
            if args.command == "diagnose":
                result = diagnose(root)
            elif args.command == "history":
                result = inspect_histories(root)
            else:
                result = rollback(root)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except Exception as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False), file=sys.stderr)
        return 1
    finally:
        if plan:
            plan.cleanup()


if __name__ == "__main__":
    sys.exit(main())
