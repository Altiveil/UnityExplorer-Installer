import io
import json
import unittest
from unittest.mock import Mock, patch

from ueinstaller.core import InstallerError
from ueinstaller.worker import MAX_REQUEST, Session, serve


class WorkerTests(unittest.TestCase):
    def test_multibyte_request_budget_is_bytes(self):
        request = (
            json.dumps({"id": 1, "method": "hello", "padding": "日" * 22000}, ensure_ascii=False)
            + "\n"
        )
        for source in (io.StringIO(request), io.BytesIO(request.encode("utf-8"))):
            target = io.StringIO()
            serve(source, target)
            self.assertEqual(json.loads(target.getvalue())["kind"], "error")

    def test_response_over_budget_revokes_prepared_plan(self):
        self.plan.public.return_value = {"files": ["日" * 1000]}
        source = io.BytesIO(b'{"id":1,"method":"prepare","args":{"path":"game"}}\n')
        target = io.StringIO()
        with (
            patch("ueinstaller.worker.MAX_RESPONSE", 512),
            patch("ueinstaller.worker.prepare", return_value=self.plan),
        ):
            serve(source, target)
        self.assertEqual(json.loads(target.getvalue())["kind"], "error")
        self.plan.cleanup.assert_called_once()
        self.assertLessEqual(len(target.getvalue().encode("utf-8")), 512)

    def setUp(self):
        self.session = Session(lambda message: None)
        self.addCleanup(self.session.discard)
        self.plan = Mock()
        self.plan.public.return_value = {"files": []}

    def preview(self):
        with patch("ueinstaller.worker.prepare", return_value=self.plan):
            return self.session.dispatch("prepare", {"path": "game.exe"})

    def test_capability_is_single_use(self):
        token = self.preview()["token"]
        with patch("ueinstaller.worker.install", return_value={"status": "installed"}) as install:
            self.session.dispatch("install", {"token": token, "confirmed": True})
            with self.assertRaises(InstallerError):
                self.session.dispatch("install", {"token": token, "confirmed": True})
            install.assert_called_once()
        self.plan.cleanup.assert_called_once()

    def test_unconfirmed_or_wrong_token_cannot_write(self):
        token = self.preview()["token"]
        with patch("ueinstaller.worker.install") as install:
            for args in (
                {"token": "bad", "confirmed": True},
                {"token": token},
                {"token": token, "confirmed": 1},
            ):
                with self.assertRaises(InstallerError):
                    self.session.dispatch("install", args)
            install.assert_not_called()

    def test_new_preview_revokes_old_token(self):
        old = self.preview()["token"]
        new = self.preview()["token"]
        self.assertNotEqual(old, new)
        with self.assertRaises(InstallerError):
            self.session.dispatch("install", {"token": old, "confirmed": True})

    def test_failed_install_consumes_token_and_cleans_stage(self):
        token = self.preview()["token"]
        with (
            patch("ueinstaller.worker.install", side_effect=InstallerError("failure")),
            self.assertRaises(InstallerError),
        ):
            self.session.dispatch("install", {"token": token, "confirmed": True})
        self.assertIsNone(self.session.plan)
        self.plan.cleanup.assert_called_once()

    def test_inspection_error_still_revokes_preview(self):
        self.preview()
        with (
            patch("ueinstaller.worker.detect", side_effect=InstallerError("missing")),
            self.assertRaises(InstallerError),
        ):
            self.session.dispatch("inspect", {"path": "missing"})
        self.assertIsNone(self.session.token)
        self.plan.cleanup.assert_called_once()

    def test_options_and_methods_are_allowlisted(self):
        for options in ({"shell": "command"}, {"compat": "true"}, {"profile": []}):
            with self.assertRaises(InstallerError):
                self.session.dispatch("prepare", {"path": "game", "options": options})
        with self.assertRaises(InstallerError):
            self.session.dispatch("exec", {})

    def test_rollback_requires_literal_confirmation(self):
        with patch("ueinstaller.worker.rollback") as rollback:
            with self.assertRaises(InstallerError):
                self.session.dispatch("rollback", {"path": "game", "confirmed": "yes"})
            rollback.assert_not_called()

    def test_protocol_recovers_from_bad_request_and_keeps_ids(self):
        source = io.StringIO('not json\n{"id":7,"method":"hello"}\n')
        target = io.StringIO()
        serve(source, target)
        frames = [json.loads(line) for line in target.getvalue().splitlines()]
        self.assertEqual([frame["kind"] for frame in frames], ["error", "result"])
        self.assertEqual(frames[1]["id"], 7)
        self.assertEqual(frames[1]["result"]["protocol"], 1)

    def test_oversized_request_terminates_session(self):
        target = io.StringIO()
        serve(io.StringIO("x" * (MAX_REQUEST + 1)), target)
        self.assertEqual(json.loads(target.getvalue())["kind"], "error")

    def test_eof_cleans_pending_plan_and_never_leaks_source(self):
        target = io.StringIO()
        with patch("ueinstaller.worker.prepare", return_value=self.plan):
            serve(io.StringIO('{"id":1,"method":"prepare","args":{"path":"game"}}\n'), target)
        self.plan.cleanup.assert_called_once()
        self.assertNotIn("stage", json.loads(target.getvalue())["result"]["plan"])


if __name__ == "__main__":
    unittest.main()
