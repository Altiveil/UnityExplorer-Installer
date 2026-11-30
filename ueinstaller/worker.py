"""Private, sequential JSON-lines protocol for the Altiveil desktop host.

Plans never cross the process boundary: only their public representation and an
unguessable, single-use capability do. EOF cleans staged files. stdout is reserved
for protocol frames; every operation and log belongs to a request ID.
"""

from __future__ import annotations

import contextlib
import json
import secrets
import sys
from pathlib import Path

from . import __version__
from .core import (
    InstallerError,
    asdict,
    detect,
    diagnose,
    inspect_histories,
    install,
    load_catalog,
    prepare,
    rollback,
)

PROTOCOL = 1
MAX_REQUEST = 64 * 1024
MAX_RESPONSE = 24 * 1024 * 1024


class Session:
    def __init__(self, log):
        self.log = log
        self.plan = None
        self.token = None

    def discard(self):
        if self.plan:
            self.plan.cleanup()
        self.plan = self.token = None

    def dispatch(self, method, args):
        if not isinstance(args, dict):
            raise InstallerError("引数はオブジェクトで指定してください。")
        if method == "hello":
            return {
                "protocol": PROTOCOL,
                "brand": "Altiveil",
                "version": __version__,
                "profiles": load_catalog()["profiles"],
                "explorer_sources": load_catalog().get("explorer_sources", {}),
            }
        if method == "discard":
            self.discard()
            return {"discarded": True}
        if method in ("inspect", "prepare"):
            self.discard()
            path = args.get("path")
            if not isinstance(path, str) or not path.strip():
                raise InstallerError("ゲームを選択してください。")
            if method == "inspect":
                return asdict(detect(path))
            options = args.get("options", {})
            allowed = {
                "profile",
                "explorer_source",
                "loader_zip",
                "explorer_zip",
                "loader_tag",
                "explorer_tag",
                "catalog",
                "compat",
            }
            if not isinstance(options, dict) or set(options) - allowed:
                raise InstallerError("未対応の設定です。")
            for key, value in options.items():
                if key == "compat":
                    if type(value) is not bool:
                        raise InstallerError("compatは真偽値で指定してください。")
                elif not isinstance(value, str):
                    raise InstallerError(f"{key}は文字列で指定してください。")
            self.plan = prepare(path, **options, log=self.log)
            self.token = secrets.token_hex(32)
            return {"token": self.token, "plan": self.plan.public()}
        if method == "install":
            token = args.get("token")
            if (
                not self.plan
                or not isinstance(token, str)
                or not secrets.compare_digest(token, self.token)
            ):
                raise InstallerError("プレビューが失効しています。再取得してください。")
            if args.get("confirmed") is not True or type(args.get("replace", False)) is not bool:
                raise InstallerError("インストールの確認が必要です。")
            plan, self.plan, self.token = self.plan, None, None
            try:
                return install(plan, replace=args.get("replace", False), log=self.log)
            finally:
                plan.cleanup()
        if method in ("diagnose", "history", "rollback"):
            path = args.get("path")
            if not isinstance(path, str) or not path.strip():
                raise InstallerError("ゲームを選択してください。")
            root = Path(path).absolute()
            if root.is_file():
                root = root.parent
            if method == "diagnose":
                return diagnose(root)
            if method == "history":
                return inspect_histories(root)
            if args.get("confirmed") is not True:
                raise InstallerError("復元の確認が必要です。")
            self.discard()
            return rollback(root)
        raise InstallerError("未対応の操作です。")


def serve(source, target):
    request_id = None

    def send(kind, **payload):
        chunks, size = [], 1
        for chunk in json.JSONEncoder(ensure_ascii=False).iterencode(
            {"id": request_id, "kind": kind, **payload}
        ):
            size += len(chunk.encode("utf-8"))
            if size > MAX_RESPONSE:
                raise InstallerError(
                    "応答サイズが上限を超えています。対象ファイル数を減らしてください。"
                )
            chunks.append(chunk)
        target.write("".join(chunks) + "\n")
        target.flush()

    session = Session(lambda message: send("log", message=str(message)))
    try:
        while True:
            line = source.readline(MAX_REQUEST + 1)
            if not line:
                break
            request_id = None
            request = None
            if len(line if isinstance(line, bytes) else line.encode("utf-8")) > MAX_REQUEST:
                send("error", message="要求サイズが上限を超えています。")
                break
            try:
                request = json.loads(line)
                if not isinstance(request, dict) or type(request.get("id")) is not int:
                    raise InstallerError("不正な要求です。")
                request_id = request["id"]
                with contextlib.redirect_stdout(sys.stderr):
                    result = session.dispatch(request.get("method"), request.get("args", {}))
                send("result", result=result)
            except Exception as error:
                if isinstance(request, dict) and request.get("method") == "prepare":
                    session.discard()
                send("error", message=str(error)[:1000])
    finally:
        session.discard()


def main():
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    serve(sys.stdin.buffer, sys.stdout)


if __name__ == "__main__":
    main()
